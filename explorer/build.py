"""Build the hosted and offline explorers from the pinned index and minutes."""

import argparse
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
INDEX = "59b0137319e34b6005840308b1f2c1cbbc73f1e674d1fd2f8966eef051287bf6"
MINUTES = "a834835ae2e4f8bb0aecd54b8db7cf5321eed8ee93105c6a3d36ce7a5fd9641f"
LINKS = "696b58b89190923f155f900633bffb5d510828333aeb57ffb80be2bc6df750b0"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return path.read_text(encoding="utf-8")


def archive():
    manifest = DATA / "SHA256SUMS"
    if digest(manifest) != INDEX:
        raise ValueError("Expected the v1.2.1 dataset manifest")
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


def volumes(folder):
    def project(name, expected, fields):
        source = folder / name / "train.jsonl.gz"
        content = gzip.decompress(source.read_bytes())
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"Unexpected {name} data")
        return [
            [row[k] for k in fields] for row in map(json.loads, io.BytesIO(content))
        ]

    items = project(
        "minutes",
        MINUTES,
        (
            "item_id",
            "date",
            "record_type",
            "position",
            "heading",
            "body",
            "status",
            "flags",
        ),
    )
    links = project("references", LINKS, ("source_id", "target_id", "occurrences"))
    result = {}
    for i, start in enumerate(range(0, len(items), 8000)):
        obj = {"items": items[start : start + 8000], "links": links if i == 0 else []}
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=6) as out:
            out.write(data)
        result[f"minutes-{i + 1}.bin"] = buf.getvalue()
    return result


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=Path, required=True)
    parser.add_argument("--offline", type=Path)
    args = parser.parse_args()
    parts = volumes(args.minutes)
    for name, payload in parts.items():
        (SPACE / name).write_bytes(payload)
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
        "CSS": css + "\n" + read(HERE / "text.css"),
        "VOLUMES": json.dumps([[f, digest(SPACE / f)] for f in parts]),
        "LICENSES": "\n".join(read(p) for p in sorted(fonts.glob("*-OFL.txt"))),
        "JS": "\n".join(
            read(HERE / f) for f in ("charts.js", "record.js", "index.js", "text.js")
        ),
    }
    for key, value in replacements.items():
        template = template.replace("{{" + key + "}}", value)
    (SPACE / "index.html").write_text(
        template.replace("{{EMBED}}", ""), encoding="utf-8", newline="\n"
    )
    if args.offline:
        blocks = "".join(
            f'<script id="{name}" type="application/octet-stream">{base64.b64encode(payload).decode()}</script>'
            for name, payload in parts.items()
        )
        args.offline.write_text(
            template.replace("{{EMBED}}", blocks), encoding="utf-8", newline="\n"
        )
    sums = "".join(
        f"{digest(SPACE / f)}  {f}\n" for f in ("README.md", "index.html", *parts)
    )
    (SPACE / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build()
