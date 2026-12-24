# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Reproduce the v1.2 topic table. No input text is copied into the table."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

import pyarrow as pa
from pyarrow import parquet

INDEX = "c3d78511ca14edbbff9ced5d7228bf3385ba038cef4fe339535d7d540959e666"
PREVIEW = "694976b182d422ef01333effce97565e3ce6e49265a21155f7096662520e1ab1"
DICTIONARY = "098fcc6dc9384a60dca074ad6cfe68a3c3610f008dea1a60f84561a15209c10e"
CSV = "df0c23f2b90f3cd0311c2cd5ec5ada2b86abfdc58341ca374dd2b32ac0b8b9ca"
FIELDS = ["date", "position", "topic", "matched_in", "item_id", "source_url"]


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected digest for {path.name}")
    return data.decode("utf-8")


def matches(dataset, preview):
    rules = {
        tag: re.compile(pattern, re.IGNORECASE)
        for tag, pattern in json.loads(
            checked(dataset / "topics.json", DICTIONARY)
        ).items()
    }
    source = checked(preview, PREVIEW)
    bodies = {r["item_id"]: r["text"] for r in map(json.loads, io.StringIO(source))}
    index = checked(dataset / "items/train.jsonl", INDEX)
    items = sorted(
        map(json.loads, index.splitlines()),
        key=lambda r: (r["date"], r["position"], r["item_id"]),
    )
    for item in items:
        key = item["item_id"]
        body = bodies.pop(key)
        for tag in sorted(rules):
            heading = tag in item["topics"]
            passage = bool(rules[tag].search(body))
            if heading or passage:
                location = (
                    "both" if heading and passage else "heading" if heading else "body"
                )
                yield {
                    "date": item["date"],
                    "position": item["position"],
                    "topic": tag,
                    "matched_in": location,
                    "item_id": key,
                    "source_url": item["source_url"],
                }
    if bodies:
        raise ValueError("Unmatched items")


def write(rows, folder):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = stream.getvalue().encode()
    if hashlib.sha256(data).hexdigest() != CSV:
        raise ValueError("Unexpected topic matches")
    folder.mkdir(exist_ok=False, parents=True)
    with (
        (folder / "train.csv.gz").open("xb") as file,
        gzip.GzipFile(
            filename="", fileobj=file, mode="wb", mtime=0, compresslevel=6
        ) as out,
    ):
        out.write(data)
    path = folder / "train.parquet"
    parquet.write_table(pa.Table.from_pylist(rows), path, compression="zstd")
    if parquet.read_table(path).to_pylist() != rows:
        raise ValueError("Unexpected Parquet rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "preview", type=Path, help="Local hub/items/train.jsonl or hub folder"
    )
    parser.add_argument("--dataset", type=Path, default=Path(__file__).parent)
    parser.add_argument(
        "--out", type=Path, required=True, help="New directory for the two tables"
    )
    parser.add_argument(
        "--json", action="store_true", help="Report aggregate counts as JSON"
    )
    args = parser.parse_args()
    path = args.preview / "items/train.jsonl" if args.preview.is_dir() else args.preview
    rows = list(matches(args.dataset, path))
    write(rows, args.out)
    totals = {"matches": len(rows), "items": len({r["item_id"] for r in rows})}
    print(
        json.dumps(totals)
        if args.json
        else f"{totals['matches']:,} matches in {totals['items']:,} items"
    )


if __name__ == "__main__":
    main()
