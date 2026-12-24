# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Inventory a TEI delivery and build the reviewed subset locally."""

import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile

import pyarrow

from src.cabinet_minutes import read_records
from src.dataset import Exclusions, write_dataset

ROOT = Path(__file__).resolve().parent


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_approvals(path):
    permitted = {}
    seen = set()
    if path:
        with path.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                key = row["unit_id"]
                if key in seen:
                    raise ValueError(f"duplicate decision for {key}")
                seen.add(key)
                if row["decision"] in {"blocked", "pending", "exclude"}:
                    continue
                if row["decision"] != "approve":
                    raise ValueError(f"unknown decision for {row['unit_id']}")
                permitted[key] = (row["source_path"], row["source_sha256"])
    return permitted


def revision():
    packaged = ROOT / "recipe-revision.json"
    if packaged.is_file():
        pinned = json.loads(packaged.read_text(encoding="utf-8"))
        if any(sha256(ROOT / f) != digest for f, digest in pinned["scripts"].items()):
            raise ValueError("The packaged recipe has changed")
        head = pinned["git_head"]
    else:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        head = result.stdout.strip() or None
    scripts = [ROOT / "build_corpus.py", *sorted((ROOT / "src").glob("*.py"))]
    return {
        "git_head": head,
        "scripts": {
            path.relative_to(ROOT).as_posix(): sha256(path) for path in scripts
        },
        "pyarrow": pyarrow.__version__,
    }


def write_checksums(directory):
    with (directory / "SHA256SUMS").open("w", encoding="utf-8", newline="\n") as output:
        for path in sorted(
            directory.rglob("*"), key=lambda p: p.relative_to(directory).as_posix()
        ):
            if path.is_file() and path != directory / "SHA256SUMS":
                output.write(
                    f"{sha256(path)}  {path.relative_to(directory).as_posix()}\n"
                )


def build(source, approvals, output):
    permitted = read_approvals(approvals)
    counts, years, reasons = Counter(), Counter(), Counter()
    approved = []
    exclusions = Exclusions()
    writer = None
    with (output / "review.csv").open("w", encoding="utf-8", newline="") as target:
        for record in read_records(source, counts):
            row = record.review()
            if writer is None:
                writer = csv.DictWriter(target, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            years[record.date_start[:4] if record.date_start else "unknown"] += 1
            counts["agenda_items"] += len(record.agenda_items)
            counts["editorial_notes"] += len(record.editorial_notes)
            reasons.update(record.flags)
            decision = permitted.pop(record.unit_id, None)
            if decision:
                if decision != (record.source_path, record.source_sha256):
                    raise ValueError(f"stale approval for {record.unit_id}")
                if record.blocked:
                    raise ValueError(f"blocked record {record.unit_id}: {row['flags']}")
                row["decision"] = "approve"
                approved.append(record)
            else:
                exclusions.add(record)
            counts[row["decision"]] += 1
            writer.writerow(row)

    if permitted:
        raise ValueError(f"stale approval for missing unit {next(iter(permitted))}")
    if approved:
        write_dataset(output / "dataset", approved, exclusions)
    report = {
        "xml_files": counts["xml_files"],
        "source_sha256": sha256(source) if source.is_file() else None,
        "approvals_sha256": sha256(approvals) if approvals else None,
        "units": len(exclusions.ids) + len(approved),
        "agenda_items": counts["agenda_items"],
        "editorial_notes": counts["editorial_notes"],
        "years": dict(years),
        "flags": dict(reasons),
        "approved": len(approved),
        "pending": counts["pending"],
        "blocked": counts["blocked"],
        "round_trips": len(approved),
        "build": revision(),
    }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write_checksums(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Local ZIP, TEI XML file, or directory"
    )
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--approvals", type=Path, help="Reviewed copy of review.csv")
    parser.add_argument("--json", action="store_true", help="Print the full report")
    args = parser.parse_args()
    if args.out.exists():
        parser.error(f"{args.out} already exists. Select a new output directory.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
            output = Path(work) / "build"
            output.mkdir(mode=0o700)
            report = build(args.source, args.approvals, output)
            output.rename(args.out)
    except (OSError, BadZipFile, ValueError, KeyError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(
            f"{report['units']} records, {report['approved']} approved. See {args.out}/report.json"
        )


if __name__ == "__main__":
    main()
