# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Build agenda-level German cabinet minutes from the exact Bundesarchiv delivery."""

import argparse
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import pyarrow as pa
import pyarrow.parquet as pq
from selection import MARK, select, suppress_repetitions, words

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "recipe"))
from src.cabinet_minutes import (
    CC0,
    EDITION,
    TEI,
    XML_ID,
    meeting_date,
    render,
    sources,
    tag,
)

ZIP = "92ff566510c1d5c9ea37532cca0c06106de120d9b14810cd7d5c69b49055e377"
EXCLUDED = {"attachment", "letter", "enclosure"}
OMIT = {
    "address",
    "addrLine",
    "opener",
    "closer",
    "signed",
    "cit",
    "quote",
    "q",
    "floatingText",
}
ITEM = './/{*}div[@type="agenda_item"]'
PROTOCOL = EDITION + "protokoll/"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def excluded(el):
    return tag(el) in OMIT or tag(el) == "div" and el.get("type") in EXCLUDED


def isolate(node, reasons, removed, edges):
    """Prune enclosures and separately indexed descendants, preserving tails."""
    for child in list(node):
        kind = tag(child)
        if excluded(child) or kind == "div" and child.get("type") == "agenda_item":
            if excluded(child):
                reasons.add("enclosure")
                removed.append(render(child))
            else:
                reasons.add("nested_item")
            tail = child.tail
            child.clear()
            child.text, child.tail = MARK, tail
        else:
            if kind == "ref":
                target = child.get("target", "")
                if target.startswith("/protokoll/"):
                    edges[target.removeprefix("/protokoll/")] += 1
            isolate(child, reasons, removed, edges)


def extract(archive):
    import copy

    rows = []
    removed = []
    meetings = set()
    stats = Counter()
    for path, raw in sources(archive):
        root = ET.fromstring(raw)
        uid = root.attrib[XML_ID]
        date = meeting_date(root)
        header = root.find(TEI + "teiHeader")
        text = root.find(TEI + "text")
        kind = text.get("type")
        body = text.find(TEI + "body")
        if not date or uid in meetings or kind not in {"minute", "committee"}:
            raise ValueError("Unexpected meeting metadata")
        if {el.get("target") for el in header.iter(TEI + "licence")} != {CC0}:
            raise ValueError("Unexpected licence")
        meetings.add(uid)
        agenda = body.findall(ITEM)
        blocked = {
            sub for el in body.iter() if excluded(el) for sub in el.findall(ITEM)
        }
        stats["excluded_divisions"] += sum(
            excluded(x) and tag(x) == "div" for x in body.iter()
        )
        stats["no_agenda"] += not agenda
        for pos, source in enumerate(agenda, 1):
            flags = set()
            key = uid + "#" + source.attrib[XML_ID]
            if not re.fullmatch(r"[a-zA-Z0-9-]+#[A-Za-z0-9_.-]+", key):
                raise ValueError("Invalid source key")
            edges = Counter()
            if source in blocked:
                flags.add("enclosure")
                removed.append(render(source))
                heading = content = ""
            else:
                node = copy.deepcopy(source)
                isolate(node, flags, removed, edges)
                head = node.find(TEI + "head")
                heading = render(head)
                content = render(node, skip=head)
                if not heading:
                    flags.add("empty_heading")
                if not content:
                    flags.add("empty_body")
                heading, content = select(heading, content, flags, removed)
            if (
                re.match(r"\d{4}-\d\d-\d\d", Path(path).name)
                and Path(path).name[:10] != date
            ):
                flags.add("date_conflict")
            rows.append(
                {
                    "item_id": key,
                    "meeting_id": uid,
                    "date": date,
                    "record_type": kind,
                    "position": pos,
                    "heading": heading,
                    "body": content,
                    "flags": flags,
                    "source_url": PROTOCOL + key,
                    "edges": edges,
                }
            )
    if (
        len(meetings) != 2598
        or len(rows) != 23220
        or len({r["item_id"] for r in rows}) != 23220
    ):
        raise ValueError("Incomplete source inventory")
    stats["records"] = len(meetings)
    return (
        sorted(rows, key=lambda r: (r["date"], r["meeting_id"], r["position"])),
        removed,
        stats,
    )


def prepare(rows, removed, stats):
    stats["overlap_lines"] = suppress_repetitions(rows, removed)
    ids = {r["item_id"] for r in rows}
    links = []
    for row in rows:
        key = row["item_id"]
        for target, n in sorted(row.pop("edges").items()):
            if target not in ids or key.split("#")[0] == target.split("#")[0]:
                stats["other_targets"] += n
                continue
            links.append({"source_id": key, "target_id": target, "occurrences": n})
        for field in ("heading", "body"):
            if not words(row[field]):
                row[field] = None
        flags = row["flags"]
        row["flags"] = sorted(flags)
        cut = flags - {"date_conflict", "empty_heading", "empty_body"}
        if not row["heading"] and not row["body"]:
            status = "source_only" if cut else "empty"
        else:
            status = "partial" if cut else "retained"
        row["status"] = status
        row["words"] = words(row["body"] or "")
    stats["agenda_items"] = len(rows)
    stats["meetings_with_items"] = len({r["meeting_id"] for r in rows})
    stats["links"] = len(links)
    stats["statuses"] = dict(Counter(r["status"] for r in rows))
    stats["flags"] = dict(Counter(f for r in rows for f in r["flags"]))
    stats["body_words"] = sum(r["words"] for r in rows)
    stats["items_100_words"] = sum(r["words"] >= 100 for r in rows)
    for field in ("heading", "body"):
        stats["bodies" if field == "body" else "headings"] = sum(
            bool(r[field]) for r in rows
        )
    return links


def dump(path, rows):
    table = pa.Table.from_pylist(rows)
    path.mkdir()
    with (
        (path / "train.jsonl.gz").open("xb") as f,
        gzip.GzipFile(
            filename="", fileobj=f, mode="wb", mtime=0, compresslevel=6
        ) as gz,
    ):
        for record in rows:
            gz.write(
                (
                    json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
                ).encode()
            )
    pq.write_table(table, path / "train.parquet", compression="zstd")
    if pq.read_table(path / "train.parquet").to_pylist() != rows:
        raise ValueError("Parquet mismatch")
    with gzip.open(path / "train.jsonl.gz", "rt", encoding="utf-8") as file:
        if any(json.loads(line) != row for line, row in zip(file, rows, strict=True)):
            raise ValueError("JSON mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if sha(args.archive) != ZIP:
        raise ValueError("Expected the December 23 export")
    rows, removed, stats = extract(args.archive)
    links = prepare(rows, removed, stats)
    print(json.dumps(stats, ensure_ascii=False), flush=True)
    dst = args.out
    dst.mkdir(parents=True, exist_ok=False)
    dump(dst / "minutes", rows)
    dump(dst / "references", links)
    stats["source_sha256"] = ZIP
    stats["code_sha256"] = {
        name: sha(ROOT / name)
        for name in (
            "edition/build.py",
            "edition/selection.py",
            "recipe/src/cabinet_minutes.py",
        )
    }
    (dst / "report.json").write_text(
        json.dumps(dict(stats), indent=2, sort_keys=True) + "\n"
    )
    print("JSONL", sha(dst / "minutes/train.jsonl.gz"))


if __name__ == "__main__":
    os.umask(0o077)
    main()
