# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Search a downloaded German cabinet minutes table without external dependencies."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

BASE = (
    "https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/"
)
EXAMPLE = "6d0a9018a9016f19dab80954aec4b577706a3b5760eaf4ad4784c3e6a4a3a00c"


def records(path):
    if path.is_dir():
        if (path / "minutes").is_dir():
            path = path / "minutes"
        path = path / "train.jsonl.gz"
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as file:
        for line in file:
            yield json.loads(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        type=Path,
        nargs="?",
        help="Dataset directory or JSON Lines file, optionally gzipped",
    )
    parser.add_argument(
        "--example", action="store_true", help="Fetch one verified entry from 1990"
    )
    parser.add_argument(
        "--query",
        default="",
        help="Literal case-insensitive substring in a heading or body",
    )
    parser.add_argument("--field", choices=["heading", "body", "any"], default="any")
    parser.add_argument("--year", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--json", action="store_true", help="Write JSON Lines")
    args = parser.parse_args()
    if bool(args.path) == args.example:
        parser.error("Choose either --example or a local file or directory")
    if args.example:
        with urlopen(BASE + "example.json", timeout=60) as response:
            raw = response.read(1_000_000)
        if hashlib.sha256(raw).hexdigest() != EXAMPLE:
            raise ValueError("Unexpected example file")
        rows = [json.loads(raw)]
    else:
        rows = records(args.path)
    fields = ["heading", "body"] if args.field == "any" else [args.field]
    query = args.query.lower()
    out = args.out.open("x", encoding="utf-8") if args.out else None
    try:
        for row in rows:
            if args.year and int(row["date"][:4]) != args.year:
                continue
            if query and not any(query in (row[f] or "").lower() for f in fields):
                continue
            if args.json:
                print(json.dumps(row, ensure_ascii=False), file=out)
            else:
                print(row["date"], row["heading"] or "—", file=out)
                print(row["body"] or "—", row["source_url"], "", sep="\n", file=out)
    finally:
        if out:
            out.close()


if __name__ == "__main__":
    main()
