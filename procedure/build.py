# /// script
# requires-python = ">=3.12"
# dependencies = ["pyarrow==27.0.0"]
# ///
"""Reproduce the fixed procedure supplement from the v1.0.0 index recipe."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pyarrow as pa
from pyarrow import parquet
from src import cabinet_minutes as tei

INDEX = "c3d78511ca14edbbff9ced5d7228bf3385ba038cef4fe339535d7d540959e666"
PREVIEW = "694976b182d422ef01333effce97565e3ce6e49265a21155f7096662520e1ab1"
ARCHIVE = "92ff566510c1d5c9ea37532cca0c06106de120d9b14810cd7d5c69b49055e377"
RENDERER = "e2078898155456a4748f0dff0df453492196c9e6d1a1dc315e3ffb3833e2b7f1"
VOCABULARY = "37e89d99f022384386dd5795507c25553ca57ba3df2f86dae19f907fa98865d5"
# Pin every published field together, including the legislative headings.
PROJECTION = "6f7258d3e55e9d2bb5cd3f5d1757e29cd80b81f9ac9fbde8bf33bbbac70fab57"

SUBJECTS = {
    "Internationale Lage": "international_affairs",
    "Europafragen": "european_affairs",
    "Bundestag und Bundesrat": "parliament",
    "Deutschlandpolitische Fragen": "german_affairs",
    "Kabinettvorlagen, die ohne Aussprache beschlossen werden – TOP-1-Liste": "consent_agenda",
}
NUMBER = re.compile(r"^(?:\d{1,2}\.|\[[A-Z]\.\]|[A-Z]\.)\s+")
ORDINAL = r"(?:(?:[Ee]rste|[Zz]weite|[Dd]ritte|Vierte|Fünfte|Sechste|Siebente|Achte|Neunte|Zehnte)[nsr] )?"
DRAFTS = {
    "draft_law": re.compile(
        r"Entwurf eines " + ORDINAL + r"[A-Za-zÄÖÜäöüß-]*[Gg]esetzes\b"
    ),
    "draft_regulation": re.compile(
        r"Entwurf einer " + ORDINAL + r"[A-Za-zÄÖÜäöüß-]*[Vv]erordnung\b"
    ),
}
CLOCK = re.compile(r"\((?:[0-9]|[01][0-9]|2[0-3])\.[0-5][0-9] Uhr\)")
META = ("item_id", "date", "record_type", "position", "source_url")
FIELDS = ("status", "subject", "procedure", "heading", "text")
INLINE = {
    ("head", None),
    ("p", None),
    ("dateline", None),
    ("time", None),
    ("anchor", "comment"),
    ("orgName", "ressort"),
    ("orgName", None),
    ("rs", "abbr"),
    ("rs", "law"),
    ("rs", "term"),
    ("bibl", None),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def supported(node):
    if tei.tag(node) in {"note", "index"}:
        return True  # The renderer skips this entire subtree.
    return (tei.tag(node), node.get("type")) in INLINE and all(map(supported, node))


def subject(title):
    label = NUMBER.sub("", title)
    if label in SUBJECTS:
        return SUBJECTS[label]
    for name, rule in DRAFTS.items():
        if rule.match(label):
            return name
    return None


def select(item, node, procedures):
    if any(
        item[key]
        for key in (
            "heading_withheld",
            "text_withheld",
            "text_redacted",
            "authorized_markers",
        )
    ):
        return None
    topic = subject(item["title"])
    lines = item["text"].split("\n")
    action = procedures.get(lines[-1])
    if not topic or not action:
        return None
    if len(node.findall(tei.TEI + "head")) != 1:
        return None
    head = node.find(tei.TEI + "head")
    if not supported(head) or tei.render(head) != item["title"]:
        return None
    body = [
        el
        for el in node
        if tei.tag(el) not in {"head", "note", "index"} and tei.render(el)
    ]
    if not body or tei.tag(body[-1]) != "p" or not supported(body[-1]):
        return None
    if tei.render(body[-1]) != lines[-1] or tei.render(node, skip=head) != item["text"]:
        return None
    full = len(lines) == 1 or (len(lines) == 2 and CLOCK.fullmatch(lines[0]))
    if full and not all(map(supported, body)):
        return None
    return {
        "status": "included" if full else "redacted",
        "subject": topic,
        "procedure": action,
        "heading": item["title"],
        "text": item["text"] if full else "[…]\n" + lines[-1],
    }


def whitelist(archive, preview, procedures):
    selected, seen = {}, set()
    with ZipFile(archive) as source:
        for path in source.namelist():
            if not path.endswith(".xml"):
                continue
            root = ET.fromstring(source.read(path))
            header = root.find(tei.TEI + "teiHeader")
            if {el.get("target") for el in header.iter(tei.TEI + "licence")} != {
                tei.CC0
            }:
                raise ValueError("Unexpected license")
            body = root.find("./{*}text/{*}body")
            if body is None or body.find('.//{*}div[@type="attachment"]') is not None:
                continue
            for node in body.findall('.//{*}div[@type="agenda_item"]'):
                key = root.attrib[tei.XML_ID] + "#" + node.attrib[tei.XML_ID]
                if key not in preview:
                    continue
                if key in seen:
                    raise ValueError("Duplicate XML item")
                seen.add(key)
                if passage := select(preview[key], node, procedures):
                    selected[key] = passage
    if seen != preview.keys():
        raise ValueError("Unresolved index entries")
    return selected


def project(archive, preview, index, rules):
    for path, expected in (
        (archive, ARCHIVE),
        (index, INDEX),
        (preview, PREVIEW),
        (rules, VOCABULARY),
        (Path(tei.__file__), RENDERER),
    ):
        if digest(path) != expected:
            raise ValueError(f"Unexpected input digest for {path.name}")
    with rules.open(encoding="utf-8", newline="") as stream:
        procedures = {r["paragraph"]: r["procedure"] for r in csv.DictReader(stream)}
    with preview.open(encoding="utf-8") as stream:
        private = {r["item_id"]: r for r in map(json.loads, stream)}
    selected = whitelist(archive, private, procedures)
    missing = dict.fromkeys(FIELDS)
    missing["status"] = "source_only"
    rows = []
    with index.open(encoding="utf-8") as stream:
        for item in map(json.loads, stream):
            record = {key: item[key] for key in META}
            record.update(selected.get(item["item_id"], missing))
            rows.append(record)
    if len(rows) != len(private) or {r["item_id"] for r in rows} != private.keys():
        raise ValueError("Index and preview do not match")
    return rows, procedures


def serialized(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode(
        "utf-8"
    )


def publish(rows, procedures, destination):
    if hashlib.sha256(serialized(rows)).hexdigest() != PROJECTION:
        raise ValueError("The fixed public selection changed")
    passages = [row for row in rows if row["status"] != "source_only"]
    used = {r["text"].split("\n")[-1]: r["procedure"] for r in passages}
    if used != procedures:
        raise ValueError("Unexpected procedure vocabulary")
    destination.mkdir(parents=True, exist_ok=False)
    for name, records in (("coverage", rows), ("passages", passages)):
        folder = destination / name
        folder.mkdir()
        (folder / "train.jsonl").write_bytes(serialized(records))
        table = pa.Table.from_pylist(records)
        path = folder / "train.parquet"
        parquet.write_table(table, path, compression="zstd")
        if parquet.read_table(path).to_pylist() != records:
            raise ValueError("Parquet mismatch")
    with (destination / "years.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        categories = ("included", "redacted", "source_only")
        writer.writerow(["year", *categories, "indexed"])
        totals = Counter((r["date"][:4], r["status"]) for r in rows)
        for year in sorted({k[0] for k in totals}):
            counts = [totals[year, k] for k in categories]
            writer.writerow([year, *counts, sum(counts)])
    report = {
        "source_zip_sha256": ARCHIVE,
        "index_revision": "8e62b9a2e6d01558b98866007893cbf6fb75bace",
        "index_items_sha256": INDEX,
        "preview_sha256": PREVIEW,
        "renderer_sha256": RENDERER,
        "formulas_sha256": VOCABULARY,
        "coverage_jsonl_sha256": PROJECTION,
        "builder_sha256": digest(Path(__file__)),
        "pyarrow": pa.__version__,
        "items": len(rows),
        "items_with_text": len(passages),
        "meetings_with_text": len({r["item_id"].split("#")[0] for r in passages}),
        "first_text_date": min(r["date"] for r in passages),
        "last_text_date": max(r["date"] for r in passages),
        "years_with_text": len({r["date"][:4] for r in passages}),
        "unique_closing_paragraphs": len(used),
        "status": Counter(r["status"] for r in rows),
        "procedure": Counter(r["procedure"] for r in passages),
        "subject": Counter(r["subject"] for r in passages),
    }
    (destination / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "preview", "index", "formulas", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    rows, procedures = project(args.archive, args.preview, args.index, args.formulas)
    publish(rows, procedures, args.out)


if __name__ == "__main__":
    main()
