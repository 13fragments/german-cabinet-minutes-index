"""Read the Bundesarchiv TEI edition without fetching external resources."""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
CORPUS = "bundesarchiv-kabinettsprotokolle"
EDITION = "https://kabinettsprotokolle.bundesarchiv.de/"
BLOCKS = {"div", "head", "p", "item", "list", "row", "cell", "lb", "l", "ab"}
EXCLUSIONS = {"figure", "graphic", "media", "cit", "quote", "q", "floatingText"}
PERSONAL = re.compile(
    r"krankheit|diagnose|gesundheitszustand|privatanschrift|geburtsdatum|"
    r"personalangelegenheit|vorstrafe|strafverfahren|adoption|sexual",
    re.IGNORECASE,
)


def sources(path: Path):
    """Yield the original bytes with their exact relative source locator."""
    if path.is_dir():
        for member in sorted(path.rglob("*")):
            if member.is_file() and member.suffix.lower() == ".xml":
                yield member.relative_to(path).as_posix(), member.read_bytes()
    elif path.suffix.lower() == ".xml":
        yield path.name, path.read_bytes()
    else:
        with ZipFile(path) as archive:
            for info in sorted(archive.infolist(), key=lambda entry: entry.filename):
                if info.filename.lower().endswith(".xml"):
                    yield info.filename, archive.read(info)


def tag(element):
    return element.tag.removeprefix(TEI)


def render(element, skip=None):
    """Keep inline spacing and tails. A removed note must not eat the next word."""
    if element is None:
        return ""
    pieces = []

    def walk(node):
        kind = tag(node)
        if node is not element and (node is skip or kind in {"note", "index"}):
            return
        if kind == "g" and node.get("ref") in {"non-breaking-space", "safe-space"}:
            pieces.append(" ")
        if kind in BLOCKS:
            pieces.append("\n")
        pieces.append(re.sub(r"\s+", " ", node.text or ""))
        for child in node:
            walk(child)
            tail = re.sub(r"\s+", " ", child.tail or "")
            # Pretty-printed whitespace between the anchor and removed note
            # otherwise appears as a stray space before the next comma or stop.
            if tag(child) in {"note", "index"} and re.match(r"\s*[.,;:!?)]", tail):
                tail = tail.lstrip()
                while pieces and pieces[-1] in {"", " "}:
                    pieces.pop()
                if pieces:
                    pieces[-1] = pieces[-1].rstrip(" ")
            pieces.append(tail)
        if kind in BLOCKS:
            pieces.append("\n")

    walk(element)
    return "\n".join(
        line
        for part in "".join(pieces).splitlines()
        if (line := " ".join(part.split()))
    )


def meeting_date(root):
    for path in (
        "./teiHeader/profileDesc/creation//date",
        "./teiHeader/fileDesc/sourceDesc//date",
        "./text/body/head//date",
        "./text/front//date",
    ):
        values = {
            node.get("when") or render(node)
            for node in root.findall(path, {"": TEI[1:-1]})
        }
        if len(values) > 1:
            return None
        if values:
            value = values.pop()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                return date.fromisoformat(value).isoformat()
    return None


def source_link(header, identifier, kind):
    for node in header.iter(TEI + "idno"):
        value = render(node)
        if value.startswith(EDITION) and urlsplit(value).path.strip("/"):
            return value
    # The edition uses /protokoll/{xml:id} for its internal meeting references.
    if kind in {"minute", "committee"} and re.fullmatch(
        r"[a-zA-Z0-9]{8}(?:-[a-zA-Z0-9]{4}){3}-[a-zA-Z0-9]{12}", identifier or ""
    ):
        return f"{EDITION}protokoll/{identifier}"
    return None


@dataclass
class Record:
    unit_id: str
    record_type: str
    source_path: str
    source_sha256: str
    date_start: str | None
    source_url: str | None
    archival_ref: str | None
    title: str
    text: str
    agenda_items: list[dict]
    editorial_notes: list[dict]
    flags: list[str]
    blocked: bool
    excluded_spans: list[str]

    def review(self):
        return {
            "unit_id": self.unit_id,
            "record_type": self.record_type,
            "source_path": self.source_path,
            "source_sha256": self.source_sha256,
            "date_start": self.date_start,
            "agenda_items": len(self.agenda_items),
            "editorial_notes": len(self.editorial_notes),
            "flags": " ".join(self.flags),
            "decision": "blocked" if self.blocked else "pending",
        }

    def minute(self):
        return {
            "unit_id": self.unit_id,
            "record_type": self.record_type,
            "catalogue_id": self.unit_id,
            "archival_ref": self.archival_ref,
            "corpus": CORPUS,
            "country_or_body": "Bundesrepublik Deutschland",
            "date_start": self.date_start,
            "date_end": self.date_start,
            "date_precision": "day",
            "languages": ["de"],
            "rights_basis": CC0,
            "rights_uncertainty": "See edition terms for third-party material.",
            "license": "cc0-1.0",
            "source_path": self.source_path,
            "source_url": self.source_url,
            "source_sha256": self.source_sha256,
            "title": self.title,
            "text": self.text,
            "agenda_items": self.agenda_items,
            "editorial_notes": self.editorial_notes,
        }


def parse(root, path, digest):
    header = root.find(TEI + "teiHeader")
    body = root.find(f"{TEI}text/{TEI}body")
    if header is None or body is None:
        raise ValueError(f"{path}: missing TEI header or body")
    unit_id = root.get(XML_ID)
    when = meeting_date(root)
    kind = root.find(TEI + "text").get("type", "minute")
    link = source_link(header, unit_id, kind)
    reference = render(header.find(f".//{TEI}sourceDesc//{TEI}idno[@type='shelfmark']"))
    if not reference:
        reference = render(header.find(f".//{TEI}sourceDesc/{TEI}bibl/{TEI}idno"))
    title = render(header.find(f".//{TEI}titleStmt/{TEI}title"))
    licenses = {node.get("target") for node in header.iter(TEI + "licence")}
    items = []
    notes = []
    for node in body.iter():
        if tag(node) == "div" and node.get("type") == "agenda_item":
            items.append(
                {
                    "id": node.get(XML_ID),
                    "title": render(node.find(TEI + "head")),
                    "text": render(node, skip=node.find(TEI + "head")),
                }
            )
        if tag(node) == "note":
            notes.append(
                {
                    "id": node.get(XML_ID),
                    "type": node.get("type"),
                    "target": node.get("target"),
                    "text": render(node),
                }
            )
    text = render(body)
    flags = []
    if licenses != {CC0}:
        flags.append("license")
    if not (unit_id and link and when and title and text and reference):
        flags.append("incomplete")
    if not items:
        flags.append("no_agenda")
    if kind not in {"minute", "committee"}:
        flags.append("unsupported_type")
    path_date = re.match(r"\d{4}-\d{2}-\d{2}", Path(path).name)
    if path_date and path_date.group() != when:
        flags.append("date_conflict")
    excluded = [
        render(node)
        for node in body.iter()
        if tag(node) in EXCLUSIONS
        or (
            tag(node) == "div"
            and node.get("type") in {"attachment", "enclosure", "letter"}
        )
    ]
    if excluded:
        flags.append("third_party")
    if any(tag(node) in {"choice", "app", "del", "gap"} for node in body.iter()):
        flags.append("unsupported_markup")
    if body.find(f".//{TEI}div[@type='circulation_procedure']") is not None:
        flags.append("circulation")
    blocked = bool(flags)
    content = " ".join([title, reference, *body.itertext()])
    if re.search('[„“”«»"]', content):
        flags.append("possible_quotation")
    if (when and int(when[:4]) >= 1970) or PERSONAL.search(content):
        flags.append("privacy")
    return Record(
        unit_id or f"unidentified-{digest}",
        kind,
        path,
        digest,
        when,
        link,
        reference or None,
        title,
        text,
        items,
        notes,
        flags,
        blocked,
        excluded,
    )


def read_records(path: Path, counts: Counter):
    seen = set()
    for name, raw in sources(path):
        counts["xml_files"] += 1
        digest = hashlib.sha256(raw).hexdigest()
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as error:
            raise ValueError(f"{name}: {error}") from error
        if tag(root) == "teiCorpus":
            units = root.findall(TEI + "TEI")
        elif root.tag == TEI + "TEI":
            units = [root]
        else:
            raise ValueError(f"{name}: unexpected root {root.tag}")
        if not units:
            raise ValueError(f"{name}: empty corpus")
        for unit in units:
            record = parse(unit, name, digest)
            if record.unit_id in seen:
                raise ValueError(f"{name}: duplicate unit ID {record.unit_id}")
            seen.add(record.unit_id)
            yield record
    if not seen:
        raise ValueError("no TEI records found")
