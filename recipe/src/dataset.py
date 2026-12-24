"""Write both views from one approved set and re-read every serialized row."""

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
from pyarrow import parquet


def fields(names):
    return [(name, pa.string()) for name in names.split()]


MINUTES = pa.schema(
    [
        *fields(
            "unit_id record_type catalogue_id archival_ref corpus country_or_body date_start date_end date_precision"
        ),
        ("languages", pa.list_(pa.string())),
        *fields(
            "rights_basis rights_uncertainty license source_path source_url source_sha256 title text"
        ),
        ("agenda_items", pa.list_(pa.struct(fields("id title text")))),
        ("editorial_notes", pa.list_(pa.struct(fields("id type target text")))),
    ]
)

DOCUMENTS = pa.schema(
    [
        *fields("doc_id corpus classification authored title body source"),
        ("pg_cnt", pa.int32()),
        ("char_cnt", pa.int64()),
        ("word_cnt", pa.int64()),
        *fields(
            "unit_id originating_body document_type original_classification inferred_classification "
            "text_origin ocr_model ocr_quality_flag segmentation_confidence"
        ),
        (
            "page_spans",
            pa.list_(pa.struct([("page", pa.int32()), ("block", pa.string())])),
        ),
        ("links", pa.list_(pa.struct(fields("type target")))),
    ]
)


def document(row):
    return {
        "doc_id": row["unit_id"],
        "corpus": row["corpus"],
        "classification": None,
        "authored": row["date_start"],
        "title": row["title"],
        "body": row["text"],
        "source": row["source_url"],
        "pg_cnt": None,
        "char_cnt": len(row["text"]),
        "word_cnt": len(row["text"].split()),
        "unit_id": row["unit_id"],
        "originating_body": "Bundesregierung",
        "document_type": "committee_minutes"
        if row["record_type"] == "committee"
        else "minutes",
        "original_classification": None,
        "inferred_classification": None,
        "text_origin": "tei_xml",
        "ocr_model": None,
        "ocr_quality_flag": None,
        "segmentation_confidence": None,
        "page_spans": [],
        "links": [],
    }


def fingerprint(text):
    return hashlib.sha256(" ".join(text.split()).encode()).digest()


def tokens(text):
    # A quote may acquire adjacent punctuation when TEI markup is removed.
    return re.findall(r"\w+|[^\w\s]", text)


def strings(value):
    if isinstance(value, dict):
        for field in value.values():
            yield from strings(field)
    elif isinstance(value, list):
        for entry in value:
            yield from strings(entry)
    elif isinstance(value, str):
        yield value


class Exclusions:
    """Check all views against the same excluded IDs, bodies, and marked spans."""

    def __init__(self):
        self.ids = set()
        self.bodies = set()
        self.spans = defaultdict(set)

    def add(self, record):
        self.ids.add(record.unit_id)
        if record.text:
            self.bodies.add(fingerprint(record.text))
        for span in record.excluded_spans:
            words = tokens(span)
            if words:
                prefix = tuple(words[:4])
                self.spans[words[0]].add(
                    (prefix, len(words), fingerprint(" ".join(words)))
                )

    def check(self, row):
        for field in strings(row):
            if field in self.ids:
                raise ValueError("excluded unit present")
            if fingerprint(field) in self.bodies:
                raise ValueError("excluded body present under another ID")
            if not self.spans:
                continue
            words = tokens(field)
            for index, word in enumerate(words):
                for prefix, size, digest in self.spans.get(word, ()):
                    if (
                        index + size <= len(words)
                        and tuple(words[index : index + len(prefix)]) == prefix
                        and fingerprint(" ".join(words[index : index + size])) == digest
                    ):
                        raise ValueError("excluded span present")


def verify_rows(folder: Path, expected, schema, exclusions):
    table = parquet.read_table(folder / "train.parquet")
    if table.schema != schema:
        raise ValueError(f"{folder.name}: schema mismatch")
    with (folder / "train.jsonl").open(encoding="utf-8") as lines:
        for record, saved, line in zip(expected, table.to_pylist(), lines, strict=True):
            if saved != record or json.loads(line) != record:
                raise ValueError(
                    f"{folder.name}: round trip failed for {record.get('unit_id', 'linked record')}"
                )
            exclusions.check(saved)


def write_dataset(folder, approved, exclusions):
    minutes = [record.minute() for record in approved]
    for view, schema, rows in (
        ("minutes", MINUTES, minutes),
        ("documents", DOCUMENTS, [document(row) for row in minutes]),
    ):
        directory = folder / view
        directory.mkdir(parents=True)
        with (directory / "train.jsonl").open(
            "w", encoding="utf-8", newline="\n"
        ) as output:
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        table = pa.Table.from_pylist(rows, schema=schema)
        parquet.write_table(table, directory / "train.parquet", compression="zstd")
        verify_rows(directory, rows, schema, exclusions)
