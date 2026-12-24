"""Build the standalone Space from the v1.2.0 index and its topic matches."""

import base64
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "dataset"
SPACE = HERE.parent / "space"
INDEX = "1830ed4260df2005f7a724630c7ebcfd4c3e5603f8c55ad60b1ab4e0a0091c6a"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return path.read_text(encoding="utf-8")


def archive():
    manifest = DATA / "SHA256SUMS"
    if digest(manifest) != INDEX:
        raise ValueError("Expected the v1.2.0 dataset manifest")
    checks = dict(line.split("  ")[::-1] for line in read(manifest).splitlines())

    def checked(name):
        path = DATA / name
        if digest(path) != checks[name]:
            raise ValueError(f"Dataset checksum mismatch for {name}")
        return path

    def project(name, keys):
        records = map(json.loads, read(checked(name + "/train.jsonl")).splitlines())
        return [[row[key] for key in keys] for row in records]

    data = {
        "items": project(
            "items", ("item_id", "date", "record_type", "position", "topics")
        ),
        "links": project("references", ("source_id", "target_id", "occurrences")),
        "topics": list(json.loads(read(checked("topics.json")))),
    }
    catalog = {row[0]: row for row in data["items"]}
    for row in data["items"]:
        row.append([])
    with gzip.open(
        checked("matches/train.csv.gz"), "rt", encoding="utf-8", newline=""
    ) as stream:
        for match in csv.DictReader(stream):
            item = catalog[match["item_id"]]
            tag = match["topic"]
            if tag not in data["topics"] or (tag in item[4]) != (
                match["matched_in"] in {"heading", "both"}
            ):
                raise ValueError("Topic provenance mismatch")
            if match["matched_in"] in {"body", "both"}:
                item[5].append(tag)
    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode="wb", compresslevel=6, mtime=0) as f:
        f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    return base64.b64encode(compressed.getvalue()).decode()


def build():
    template = read(HERE / "index.html")
    css = read(HERE / "style.css")
    fonts = HERE / "fonts"
    for path in sorted(fonts.glob("*.woff2")):
        css = css.replace(
            path.name,
            "data:font/woff2;base64," + base64.b64encode(path.read_bytes()).decode(),
        )
    replacements = {
        "DATA": archive(),
        "CSS": css,
        "LICENSES": "\n".join(read(p) for p in sorted(fonts.glob("*-OFL.txt"))),
        "JS": "\n".join(read(HERE / f) for f in ("charts.js", "record.js", "index.js")),
    }
    for key, value in replacements.items():
        template = template.replace("{{" + key + "}}", value)
    (SPACE / "index.html").write_text(template, encoding="utf-8", newline="\n")
    sums = "".join(f"{digest(SPACE / f)}  {f}\n" for f in ("README.md", "index.html"))
    (SPACE / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build()
