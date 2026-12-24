# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Verify the downloadable edition against the delivery and the published index."""

import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import pyarrow.parquet as pq

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "recipe"))
sys.path.insert(0, str(root / "edition"))
from selection import CASE, MARK, OPEN, QUOTE
from src.cabinet_minutes import CC0, TEI, XML_ID, render, sources


def table(folder, name):
    with gzip.open(folder / name / "train.jsonl.gz", "rt", encoding="utf-8") as file:
        rows = list(map(json.loads, file))
    assert pq.read_table(folder / name / "train.parquet").to_pylist() == rows
    return rows


def verify(archive, folder):
    rows = table(folder, "minutes")
    refs = table(folder, "references")
    lookup = {r["item_id"]: r for r in rows}
    assert len(lookup) == len(rows) == 23220
    keys = set()
    stats = Counter()
    expected = Counter()
    for _, data in sources(archive):
        doc = ET.fromstring(data)
        assert doc.find(".//{*}licence").get("target") == CC0
        date = doc.find(".//{*}creation/{*}date").get("when")
        unit = doc.attrib[XML_ID]
        body = doc.find("{*}text/{*}body")
        # Walk upward from the pointers, independently of the builder's
        # downward traversal, to find the nearest owning agenda item.
        parent = {child: el for el in body.iter() for child in el}
        for ref in body.iter(TEI + "ref"):
            target = ref.get("target", "")
            if not target.startswith("/protokoll/"):
                continue
            other = target.removeprefix("/protokoll/")
            if other not in lookup or lookup[other]["meeting_id"] == unit:
                continue
            owner = None
            el = ref
            while el in parent:
                el = parent[el]
                if el.get("type") in {
                    "attachment",
                    "letter",
                    "enclosure",
                } or el.tag.removeprefix(TEI) in {
                    "address",
                    "addrLine",
                    "opener",
                    "closer",
                    "signed",
                    "cit",
                    "quote",
                    "q",
                    "floatingText",
                }:
                    break
                if el.get("type") == "agenda_item" and owner is None:
                    owner = unit + "#" + el.attrib[XML_ID]
            else:
                if owner:
                    expected[owner, other] += 1
        items = './/{*}div[@type="agenda_item"]'
        enclosed = {
            n
            for a in body.findall('.//{*}div[@type="attachment"]')
            for n in a.findall(items)
        }
        for i, node in enumerate(body.findall(items), 1):
            key = unit + "#" + node.attrib[XML_ID]
            row = lookup[key]
            assert key not in keys
            keys.add(key)
            assert (
                row["meeting_id"] == unit
                and row["position"] == i
                and row["date"] == date
            )
            assert (
                row["source_url"]
                == "https://kabinettsprotokolle.bundesarchiv.de/protokoll/" + key
            )
            head = node.find(TEI + "head")
            original = (render(head), render(node, skip=head))
            pub = (row["heading"] or "", row["body"] or "")
            if node in enclosed:
                assert not any(pub) and row["status"] == "source_only"
            if row["status"] in {"empty", "retained"}:
                assert pub == original
                stats["exact_items"] += 1
            if row["status"] == "partial":
                assert any(pub)
            if row["status"] == "source_only":
                assert not any(pub)
            if "case" in row["flags"]:
                assert not any(pub)
            if "personnel" in row["flags"]:
                assert not pub[1]
            for field, value in enumerate(pub):
                if not value:
                    assert row["flags"]
                    continue
                assert not CASE.search(value.lower())
                assert not OPEN.search(QUOTE.sub("", value))
                assert all(len(q[0].split()) <= 10 for q in QUOTE.finditer(value))
                # Every printed fragment must occur in order, even after cutting
                # a nested item or dropping a note between text and punctuation.
                source = " ".join(original[field].split())
                offset = 0
                for chunk in value.split(MARK):
                    fragment = " ".join(chunk.split())
                    if not fragment:
                        continue
                    start = source.find(fragment, offset)
                    if start < 0:
                        raise ValueError(
                            f"Unmatched source segment in {key}, field {field}"
                        )
                    offset = start + len(fragment)
                stats["fields"] += 1
            stats["words"] += sum(
                bool(re.search(r"[^\W_]", x)) for x in pub[1].replace(MARK, " ").split()
            )
    assert keys == lookup.keys()
    edges = set()
    for row in refs:
        a, b = row["source_id"], row["target_id"]
        assert lookup[a]["meeting_id"] != lookup[b]["meeting_id"]
        assert row["occurrences"] > 0 and (a, b) not in edges
        assert row["occurrences"] == expected[a, b]
        edges.add((a, b))
    assert edges == set(expected)
    with (root / "dataset/items/train.jsonl").open(encoding="utf-8") as file:
        for index in map(json.loads, file):
            assert all(
                index[k] == lookup[index["item_id"]][k]
                for k in ("date", "record_type", "position", "source_url")
            )
            stats["index_join"] += 1
    assert stats["index_join"] == 21561
    report = json.loads((folder / "report.json").read_text())
    assert stats["words"] == report["body_words"] and len(edges) == report["links"]
    assert any(
        r["date"] == "1990-08-31"
        and "Einigungsvertrag" in (r["heading"] or "")
        and r["words"] > 100
        for r in rows
    )
    print(json.dumps({**stats, "edges": len(edges), "items": len(keys)}))


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
