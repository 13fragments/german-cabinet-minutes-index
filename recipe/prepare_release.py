# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Prepare a private local release from the pinned TEI delivery. Never upload."""

import argparse
import base64
import csv
import gzip
import io
import json
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
from pyarrow import parquet

from build_corpus import ROOT, read_approvals, revision, sha256, write_checksums
from evaluate import baseline, tasks
from src.dataset import DOCUMENTS, MINUTES, document, fields, verify_rows
from src.screening import DELIVERY, select

ADMINISTRATION = "cabinet chancellor electoral_term committee_main"
SCHEMAS = {
    "minutes": pa.schema([*MINUTES, *fields(ADMINISTRATION)]),
    "documents": DOCUMENTS,
    "items": pa.schema(
        [
            *fields("item_id unit_id"),
            ("position", pa.int32()),
            *fields("date record_type title text"),
            ("heading_withheld", pa.bool_()),
            ("text_withheld", pa.bool_()),
            ("text_redacted", pa.bool_()),
            ("authorized_markers", pa.bool_()),
            *fields("source_url archival_ref " + ADMINISTRATION + " component_split"),
        ]
    ),
    "notes": pa.schema(
        [
            *fields("unit_id item_id"),
            ("position", pa.int32()),
            *fields("id type target text"),
            ("text_withheld", pa.bool_()),
            ("text_redacted", pa.bool_()),
        ]
    ),
    "attendance": pa.schema(fields("unit_id role person_id name")),
    "references": pa.schema(
        [
            *fields("source_id target_id"),
            ("occurrences", pa.int32()),
            ("note_occurrences", pa.int32()),
            ("note_ids", pa.list_(pa.string())),
        ]
    ),
    "queries": pa.schema(
        [*fields("query_id query before split"), ("generic", pa.bool_())]
    ),
    "qrels": pa.schema([*fields("query_id item_id"), ("relevance", pa.int32())]),
}


def save_table(folder, rows, schema, exclusions):
    folder.mkdir()
    with (folder / "train.jsonl").open("x", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
    parquet.write_table(
        pa.Table.from_pylist(rows, schema=schema),
        folder / "train.parquet",
        compression="zstd",
    )
    verify_rows(folder, rows, schema, exclusions)


def make_explorer(hub, tables):
    people, annotations = defaultdict(list), defaultdict(list)
    for row in tables["attendance"]:
        people[row["unit_id"]].append([row["name"], row["role"]])
    for row in tables["notes"]:
        if row["item_id"]:
            annotations[row["item_id"]].append([row["type"], row["text"], row["id"]])
    meetings = {
        row["unit_id"]: [
            row["date_start"],
            row["title"],
            row["record_type"],
            row["cabinet"],
            row["archival_ref"],
            row["committee_main"],
            people[row["unit_id"]],
        ]
        for row in tables["minutes"]
    }
    items = [
        [
            row["item_id"],
            row["title"],
            row["text"],
            row["position"],
            row["text_withheld"],
            row["heading_withheld"],
            annotations[row["item_id"]],
        ]
        for row in tables["items"]
    ]
    links = [
        [row["source_id"], row["target_id"], row["occurrences"], row["note_ids"]]
        for row in tables["references"]
    ]
    write_explorer(hub / "explorer.html", [meetings, items, links])


def write_explorer(path, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    # GzipFile writes the same OS byte on Python 3.12 and 3.13.
    compressed = io.BytesIO()
    with gzip.GzipFile(
        fileobj=compressed, mode="wb", compresslevel=6, mtime=0
    ) as stream:
        stream.write(raw)
    payload = base64.b64encode(compressed.getvalue()).decode("ascii")
    source = ROOT / "explorer"
    html = (source / "index.html").read_text(encoding="utf-8")
    for key, value in [
        ("CSS", (source / "style.css").read_text(encoding="utf-8")),
        ("JS", (source / "explorer.js").read_text(encoding="utf-8")),
        ("DATA", payload),
    ]:
        html = html.replace("{{" + key + "}}", value)
    path.write_text(html, encoding="utf-8", newline="\n")


def write_evaluation(hub, tables, report):
    # Keep the shipped program identical to the pinned source.
    queries = sorted(tables["queries"], key=lambda q: (q["before"], q["query_id"]))[:3]
    keys = {row["query_id"] for row in queries}
    qrels = [row for row in tables["qrels"] if row["query_id"] in keys]
    # Keep every eligible candidate for these queries, independent of judgments.
    before = max((q["before"] for q in queries), default="")
    titles = sorted(
        (row for row in tables["items"] if row.get("title") or row.get("eligible")),
        key=lambda row: row["date"],
    )
    example = [
        {
            k: row[k]
            for k in ("item_id", "date", "title", "topics", "eligible")
            if k in row
        }
        for row in titles
        if row["date"] < before or row["item_id"] in keys
    ]
    (hub / "example.json").write_text(
        json.dumps([example, queries, qrels], ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    shutil.copyfile(ROOT / "evaluate.py", hub / "evaluate.py")
    report["evaluator_sha256"] = sha256(hub / "evaluate.py")
    with (hub / "baseline.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "split",
                "group",
                "method",
                "queries",
                "recall_at_10",
                "mrr_at_10",
            ],
        )
        writer.writeheader()
        writer.writerows(report["baseline"])
    shutil.copyfile(ROOT / "docs/retrieval.md", hub / "retrieval.md")
    (hub / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def coverage(tables):
    queries = tables["queries"]
    dates = [r["before"] for r in queries]
    return {
        "protocol": 2,
        "first_query": min(dates, default=None),
        "last_query": max(dates, default=None),
        "last_development_date": max(
            (q["before"] for q in queries if q["split"] == "development"), default=None
        ),
        "generic_queries": sum(r["generic"] for r in queries),
        "items_after_1976": sum(r["date"] >= "1977" for r in tables["items"]),
    }


def omission_counts(items):
    return {
        "items": len(items),
        "withheld_titles": sum(row["heading_withheld"] for row in items),
        "withheld_bodies": sum(row["text_withheld"] for row in items),
        "redacted_bodies": sum(row["text_redacted"] for row in items),
        "empty_headings": sum(
            not r["title"] and not r["heading_withheld"] for r in items
        ),
        "empty_bodies": sum(not r["text"] and not r["text_withheld"] for r in items),
        "anchored_items": sum(r["authorized_markers"] for r in items),
    }


def write_card(hub, tables, report, template_name="release-card.md"):
    config = []
    for view in tables:
        config.append(f"  - config_name: {view}")
        if view == "items":
            config.append("    default: true")
        config.extend(
            [
                "    data_files:",
                "      - split: train",
                f"        path: {view}/train.parquet",
            ]
        )
    scores = [
        f"| {r['split']} | {r['group']} | {r['method']} | {r['queries']:,} | {r['recall_at_10']:.4f} | {r['mrr_at_10']:.4f} |"
        for r in report["baseline"]
    ]
    values = {k: f"{len(v):,}" for k, v in tables.items()}
    values.update(
        configs="\n".join(config),
        scores="\n".join(scores),
        date_min=report["first_date"],
        date_max=report["last_date"],
        digest=DELIVERY,
        revision=report["build"]["git_head"] or "uncommitted",
        query_range=(
            f"{report['first_query']} through {report['last_query']}"
            if report["first_query"]
            else "no eligible dates"
        ),
        selection=report["selection"],
        late=report["links_from_1977_on"],
        removed=report["excluded_meetings"],
    )
    for k, v in report.items():
        if isinstance(v, int):
            values.setdefault(k, f"{v:,}")
    values["cutoff"] = report["last_development_date"] or "no eligible dates"
    template = (ROOT / "docs" / template_name).read_text(encoding="utf-8")
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    if "{{" in template:
        raise ValueError("unfilled dataset card")
    (hub / "README.md").write_text(template, encoding="utf-8", newline="\n")


def preview_revision():
    code = revision()
    for file in (
        "prepare_release.py",
        "evaluate.py",
        "docs/release-card.md",
        "docs/retrieval.md",
        "explorer/index.html",
        "explorer/style.css",
        "explorer/explorer.js",
    ):
        code["scripts"][file] = sha256(ROOT / file)
    return code


def build(archive, work, approvals):
    if sha256(archive) != DELIVERY:
        raise ValueError("Expected the original December 23, 2026 delivery")
    decisions = read_approvals(approvals) if approvals else None
    tables, exclusions, counts, omissions = select(
        archive, work / "review.csv", decisions
    )
    print("Selected meetings and resolved both ends of each reference.", flush=True)
    tables["documents"] = [document(row) for row in tables["minutes"]]
    tables["queries"], tables["qrels"] = tasks(tables["items"], tables["references"])
    dates = {i["item_id"]: i["date"] for i in tables["items"]}
    source_dates = [dates[r["source_id"]] for r in tables["references"]]
    report = {
        "build": preview_revision(),
        "archive_sha256": DELIVERY,
        "approval_sha256": sha256(approvals) if approvals else None,
        "selection": "Reviewed subset" if approvals else "Machine-screened preview",
        "publication_status": "private",
        "source": counts,
        "omissions": omissions,
        "excluded_meetings": len(exclusions.ids),
        "first_date": min(dates.values()),
        "last_date": max(dates.values()),
        "rows": {name: len(rows) for name, rows in tables.items()},
        **coverage(tables),
        **omission_counts(tables["items"]),
        "withheld_notes": sum(r["text_withheld"] for r in tables["notes"]),
        "redacted_notes": sum(r["text_redacted"] for r in tables["notes"]),
        "yearly": {
            year: omission_counts(
                [r for r in tables["items"] if r["date"].startswith(year)]
            )
            for year in sorted({d[:4] for d in dates.values()})
        },
        "links_from_1977_on": sum(stamp >= "1977" for stamp in source_dates),
        "links_by_source_year": dict(
            sorted(Counter(d[:4] for d in source_dates).items())
        ),
        "baseline": baseline(tables["items"], tables["queries"], tables["qrels"]),
    }
    hub = work / "hub"
    hub.mkdir()
    for name, rows in tables.items():
        print(f"Verifying {name} ({len(rows):,})", flush=True)
        save_table(hub / name, rows, SCHEMAS[name], exclusions)
    write_evaluation(hub, tables, report)
    write_card(hub, tables, report)
    make_explorer(hub, tables)
    write_checksums(hub)
    write_checksums(work)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--approvals", type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh output directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        work = Path(tmp) / "candidate"
        work.mkdir(mode=0o700)
        report = build(args.archive, work, args.approvals)
        work.rename(args.out)
    print(json.dumps(report["rows"]))


if __name__ == "__main__":
    main()
