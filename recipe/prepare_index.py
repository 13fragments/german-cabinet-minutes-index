# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Build a text-free dataset and a static Space from the pinned local preview."""

import argparse
import json
import re
import shutil
import tempfile
from datetime import date
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pyarrow as pa

from build_corpus import ROOT, sha256, write_checksums
from evaluate import baseline
from prepare_release import (
    coverage,
    preview_revision,
    save_table,
    write_card,
    write_evaluation,
    write_explorer,
)
from src.cabinet_minutes import EDITION
from src.dataset import Exclusions, fields
from src.screening import DELIVERY

KEY = re.compile(
    r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}#(?:K[a-z0-9]{3}(?:-[a-z0-9]{3}){2}|top(?:_[a-z0-9]{3}){3})"
)
TOPICS = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
PATTERNS = {name: re.compile(expr, re.IGNORECASE) for name, expr in TOPICS.items()}
SCHEMAS = {
    "items": pa.schema(
        [
            *fields("item_id date record_type source_url"),
            ("position", pa.int32()),
            ("eligible", pa.bool_()),
            ("topics", pa.list_(pa.string())),
        ]
    ),
    "references": pa.schema(
        [
            *fields("source_id target_id"),
            ("occurrences", pa.int32()),
            ("note_occurrences", pa.int32()),
        ]
    ),
    "queries": pa.schema([*fields("query_id before split"), ("generic", pa.bool_())]),
    "qrels": pa.schema([*fields("query_id item_id"), ("relevance", pa.int32())]),
}
RECIPE = (
    "build_corpus.py",
    "prepare_release.py",
    "prepare_index.py",
    "evaluate.py",
    "src/cabinet_minutes.py",
    "src/screening.py",
    "src/dataset.py",
    "explorer/index.html",
    "explorer/style.css",
    "explorer/explorer.js",
    "docs/release-card.md",
    "docs/index-card.md",
    "docs/retrieval.md",
    "docs/space-card.md",
    "topics.json",
)


def number(n, minimum=1):
    if type(n) is not int or n < minimum:
        raise ValueError("Invalid count")
    return n


def project(hub):
    """Only emit typed fields, reconstructed links and fixed dictionary keys."""

    def rows(name):
        with (hub / name / "train.jsonl").open(encoding="utf-8") as source:
            for line in source:
                yield json.loads(line)

    items = {}
    for r in rows("items"):
        key = r["item_id"]
        stamp = date.fromisoformat(r["date"])
        if (
            not KEY.fullmatch(key)
            or key in items
            or not 1949 <= stamp.year <= 1995
            or r["record_type"] not in ("minute", "committee")
            or r["source_url"] != EDITION + "protokoll/" + key
            or r["heading_withheld"]
            and r["title"]
        ):
            raise ValueError("Unexpected item metadata")
        items[key] = {
            "item_id": key,
            "date": stamp.isoformat(),
            "record_type": r["record_type"],
            "source_url": EDITION + "protokoll/" + key,
            "position": number(r["position"]),
            "eligible": bool(r["title"]),
            "topics": [
                tag for tag, pattern in PATTERNS.items() if pattern.search(r["title"])
            ],
        }
    links = []
    pairs = set()
    for r in rows("references"):
        a, b = r["source_id"], r["target_id"]
        if a not in items or b not in items or (a, b) in pairs:
            raise ValueError("Unexpected reference")
        pairs.add((a, b))
        links.append(
            {
                "source_id": a,
                "target_id": b,
                "occurrences": number(r["occurrences"]),
                "note_occurrences": number(r["note_occurrences"], 0),
            }
        )
    queries = {}
    for r in rows("queries"):
        key = r["query_id"]
        if (
            key in queries
            or not items[key]["eligible"]
            or r["split"] not in ("development", "test")
            or type(r["generic"]) is not bool
            or items[key]["date"] != r["before"]
        ):
            raise ValueError("Unexpected query")
        queries[key] = {
            "query_id": key,
            "before": items[key]["date"],
            "split": r["split"],
            "generic": r["generic"],
        }
    qrels = []
    for r in rows("qrels"):
        a, b = r["query_id"], r["item_id"]
        if (
            (a, b) not in pairs
            or a not in queries
            or not items[b]["eligible"]
            or items[b]["date"] >= items[a]["date"]
            or r["relevance"] != 1
        ):
            raise ValueError("Invalid relevance judgment")
        qrels.append({"query_id": a, "item_id": b, "relevance": 1})
    if {r["query_id"] for r in qrels} != queries.keys():
        raise ValueError("Unjudged query")
    return {
        "items": list(items.values()),
        "references": links,
        "queries": list(queries.values()),
        "qrels": qrels,
    }


def make_space(space, tables):
    # The entire embedded data object comes from these four projected tables.
    space.mkdir()
    items = [
        [r[k] for k in ("item_id", "date", "record_type", "position", "topics")]
        for r in tables["items"]
    ]
    links = [
        [r["source_id"], r["target_id"], r["occurrences"]] for r in tables["references"]
    ]
    write_explorer(
        space / "index.html", {"items": items, "links": links, "topics": list(TOPICS)}
    )
    shutil.copyfile(ROOT / "docs/space-card.md", space / "README.md")
    write_checksums(space)


def recipe_entry(name):
    entry = ZipInfo(name)
    entry.create_system = 3  # Keep the ZIP host field stable across platforms.
    return entry


def build(preview, work):
    hub = preview / "hub"
    source = json.loads((hub / "report.json").read_text(encoding="utf-8"))
    if (
        source["archive_sha256"] != DELIVERY
        or source.get("protocol") != 2
        or source["approval_sha256"] is not None
        or source["publication_status"] != "private"
    ):
        raise ValueError("Expected the pinned, machine-screened protocol 2 preview")
    code = preview_revision()
    if source["build"]["scripts"] != code["scripts"]:
        raise ValueError("Stale preview. Rebuild with the current importer.")
    manifest = {
        path: digest
        for digest, path in (
            line.split("  ", 1)
            for line in (hub / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        )
    }
    for path in ["report.json", *(f"{name}/train.jsonl" for name in SCHEMAS)]:
        if manifest[path] != sha256(hub / path):
            raise ValueError(f"Stale input {path}")
    tables = project(hub)
    dataset = work / "dataset"
    dataset.mkdir()
    for name, schema in SCHEMAS.items():
        save_table(dataset / name, tables[name], schema, Exclusions())
    code["scripts"] = {f: sha256(ROOT / f) for f in RECIPE}
    items = tables["items"]
    dates = {r["item_id"]: r["date"] for r in items}
    meetings = {k.split("#")[0] for k in dates}
    report = {
        "build": code,
        "archive_sha256": DELIVERY,
        "selection": "Structural index",
        "contains_archival_text": False,
        "meetings": len(meetings),
        "excluded_meetings": 2598 - len(meetings),
        "first_date": min(dates.values()),
        "last_date": max(dates.values()),
        "tagged_items": sum(bool(i["topics"]) for i in items),
        "topic_count": len(TOPICS),
        "links_from_1977_on": sum(
            dates[l["source_id"]] >= "1977" for l in tables["references"]
        ),
        "rows": {k: len(v) for k, v in tables.items()},
        **coverage(tables),
        "baseline": baseline(items, tables["queries"], tables["qrels"]),
    }
    write_evaluation(dataset, tables, report)
    write_card(dataset, tables, report, "index-card.md")
    shutil.copyfile(ROOT / "topics.json", dataset / "topics.json")
    with ZipFile(dataset / "recipe.zip", "x") as archive:
        archive.writestr(
            recipe_entry("recipe-revision.json"),
            json.dumps(code, sort_keys=True) + "\n",
        )
        for path in RECIPE:
            archive.writestr(
                recipe_entry(path),
                (ROOT / path).read_bytes(),
                compress_type=ZIP_DEFLATED,
            )
    make_space(work / "space", tables)
    write_checksums(dataset)
    write_checksums(work)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.resolve().is_relative_to(args.preview.resolve()):
        parser.error("Choose a fresh output directory outside the private preview")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        work = Path(tmp) / "index"
        work.mkdir(mode=0o700)
        report = build(args.preview, work)
        work.rename(args.out)
    print(json.dumps(report["rows"]))


if __name__ == "__main__":
    main()
