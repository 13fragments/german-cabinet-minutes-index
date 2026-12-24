# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Find German cabinet passages in the pinned sample or a local JSON Lines file."""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

EXAMPLE = "https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/passages/train.jsonl"
EXPECTED = "49b2753888d905c3c6ec418dff611db13da51fb6fc45756fe17f17821294318d"


def load(source):
    if source is None:
        with urllib.request.urlopen(EXAMPLE, timeout=60) as response:
            data = response.read(1_000_001)
        if hashlib.sha256(data).hexdigest() != EXPECTED:
            raise ValueError("Unexpected sample checksum")
        return data
    if source.is_dir():
        source = (
            source / "passages/train.jsonl"
            if (source / "passages").is_dir()
            else source / "train.jsonl"
        )
    return source.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, nargs="?", help="a JSONL file or a dataset directory"
    )
    parser.add_argument(
        "--example",
        action="store_true",
        help="fetch the pinned passages and find the Bundesarchivgesetz entry",
    )
    parser.add_argument(
        "--find", help="case-insensitive substring in the heading or body"
    )
    parser.add_argument("--procedure", help="exact procedure label")
    parser.add_argument("--year", type=int)
    parser.add_argument(
        "--complete", action="store_true", help="require a complete normalized body"
    )
    parser.add_argument("--json", action="store_true", help="write a JSON array")
    parser.add_argument("--out", type=Path, help="write a new file")
    args = parser.parse_args()
    if args.example == (args.source is not None):
        parser.error("Choose either --example or a local path")
    query = (
        args.find
        if args.find is not None
        else ("Bundesarchivgesetz" if args.example else "")
    )
    results = []
    for line in load(args.source).splitlines():
        r = json.loads(line)
        if r["status"] not in {"included", "redacted"} or (
            args.complete and r["status"] != "included"
        ):
            continue
        if args.procedure and r["procedure"] != args.procedure:
            continue
        if args.year is not None and int(r["date"][:4]) != args.year:
            continue
        if query.casefold() in (r["heading"] + "\n" + r["text"]).casefold():
            results.append(r)
    if args.json:
        output = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    else:
        output = "".join(
            f"{r['date']} · {r['status']} · {r['procedure']}\n{r['heading']}\n{r['text']}\n{r['source_url']}\n\n"
            for r in results
        )
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(output)
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
