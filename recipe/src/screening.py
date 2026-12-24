"""One private, machine-screened selection for text, metadata and structural links."""

import csv
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from src.cabinet_minutes import PERSONAL, TEI, XML_ID, parse, render, sources
from src.dataset import Exclusions, fingerprint

DELIVERY = "92ff566510c1d5c9ea37532cca0c06106de120d9b14810cd7d5c69b49055e377"
MARKER = "[…]"
QUOTATION = re.compile('[„“”«»"‚‘‹›]')
PAIRED = re.compile(r'„[^„“”«»"‚‘‹›\n]+[“”]')
ANGLE = re.compile("[‹›]")
SENSITIVE = re.compile(
    r"personenbezogen|personalie|persönliche angelegenheit|einbürgerung|"
    r"anerkennung als asylberechtig|erkrank|begnadigung|strafverfolgung|"
    r"patientin|schwangerschaft|sterilisation|suizid|selbstmord|"
    r"gesundheitsdaten|wohnanschrift|privatadresse|familienstand|sexualität",
    re.IGNORECASE,
)


def authorized_markers(node):
    """Require every delimiter to touch its own matched TEI boundary."""
    starts = []
    pairs = 0
    for element in node.iter():
        if element.tag != TEI + "anchor" or element.get("type") != "authorized":
            continue
        if element.get("subtype") == "start":
            if (
                starts
                or element.get("resp") != "chancellor"
                or not element.get(XML_ID)
                or not (element.tail or "").startswith("‹")
            ):
                return False
            starts.append("#" + element.get(XML_ID))
        elif element.get("subtype") == "end":
            if not starts or element.get("prev") != starts.pop():
                return False
            pairs += 1
        else:
            return False
    if not pairs or starts:
        return False

    # Track exact text order, including tails and boundaries across fields.
    def boundaries(e):
        if e.tag == TEI + "anchor" and e.get("type") == "authorized":
            yield "S" if e.get("subtype") == "start" else "E"
        if e.text:
            yield re.sub("[^‹›]+", ".", e.text)
        for child in e:
            yield from boundaries(child)
            if child.tail:
                yield re.sub("[^‹›]+", ".", child.tail)

    sequence = "".join(boundaries(node))
    return bool(re.fullmatch(r"\.*(?:S‹\.*›E\.*)+", sequence))


def risk(value, authorized=False):
    if PERSONAL.search(value) or SENSITIVE.search(value):
        return "privacy"
    if QUOTATION.search(ANGLE.sub("", value) if authorized else value):
        return "quotation"
    return None


class HeadingOverlap:
    """Match substantial prefixes of suppressed headings inside longer fields."""

    def __init__(self):
        self.prefixes = defaultdict(set)

    def add(self, value):
        plain = re.sub(r"^\[?[0-9A-Z]+\.\]?\s*", "", " ".join(value.split()))
        if len(plain) >= 40:
            self.prefixes[plain[:8]].add(plain[:60])

    def contains(self, value):
        if len(value) < 40:
            return False
        plain = " ".join(value.split())
        for match in re.finditer(r"(?<!\w)\S", plain):
            i = match.start()
            for prefix in self.prefixes.get(plain[i : i + 8], ()):
                if plain.startswith(prefix, i):
                    return True
        return False


def officials(root, uid):
    front = f"{TEI}text/{TEI}front/{TEI}div[@type='list_participants']"
    for person in root.findall(f"{front}//{TEI}person"):
        role = person.get("role")
        if role not in {"chancellor", "minister"}:
            continue
        name = render(person.find(TEI + "persName"))
        if name and not risk(name):
            yield {
                "unit_id": uid,
                "role": role,
                "person_id": person.get("corresp"),
                "name": name,
            }


def administration(root):
    creation = root.find(f"{TEI}teiHeader/{TEI}profileDesc/{TEI}creation")
    result = {}
    for kind in ("cabinet", "chancellor", "electoral_term", "committee_main"):
        text = render(creation.find(f"{TEI}idno[@type='{kind}']"))
        result[kind] = text if text and not risk(text) else None
    return result


def collect_links(body, uid, graph, all_items):
    for node in body.iter(TEI + "div"):
        if node.get("type") != "agenda_item":
            continue
        src = uid + "#" + node.attrib[XML_ID]
        if src in all_items:
            raise ValueError(f"duplicate agenda item {src}")
        all_items.add(src)
        notes = {
            ref: note.get(XML_ID)
            for note in node.iter(TEI + "note")
            for ref in note.iter(TEI + "ref")
        }
        for ref in node.iter(TEI + "ref"):
            target = ref.get("target", "")
            if target.startswith("/protokoll/"):
                dest = target.removeprefix("/protokoll/")
                graph[src, dest].append((ref in notes, notes.get(ref)))


def screen_meeting(root, body, record, omissions, withheld, overlap):
    uid = record.unit_id
    metadata = administration(root)
    items, notes = [], []
    owners, private_items = {}, set()
    agenda = body.findall(f".//{TEI}div[@type='agenda_item']")

    # Keep surrounding text only when every remaining delimiter is accounted for.
    def mask(value, field, authorized=False):
        reason = risk(value, authorized)
        if reason:
            withheld.add(fingerprint(value))
            if field == "heading":
                overlap.add(value)
            if reason == "quotation" and field in {"body", "note"}:
                remainder = PAIRED.sub(MARKER, value)
                if (
                    remainder != value
                    and not risk(remainder, authorized)
                    and re.search(r"\w", remainder)
                ):
                    return remainder
            omissions[field + "_" + reason] += 1
            return ""
        return value

    for order, (node, item) in enumerate(
        zip(agenda, record.agenda_items, strict=True), 1
    ):
        key = uid + "#" + item["id"]
        for note in node.iter(TEI + "note"):
            owners[note] = key
        original_title, original_body = item["title"], item["text"]
        authorized = authorized_markers(node)
        title = mask(original_title, "heading", authorized)
        text = mask(original_body, "body", authorized)
        if risk(original_title) == "privacy" or risk(original_body) == "privacy":
            private_items.add(key)
            if text:
                withheld.add(fingerprint(text))
                text = ""
                omissions["body_privacy"] += 1
        item["title"] = title or (MARKER if original_title else "")
        item["text"] = text or (MARKER if original_body else "")
        items.append(
            dict(
                item_id=key,
                unit_id=uid,
                position=order,
                date=record.date_start,
                record_type=record.record_type,
                title=title,
                text=text,
                heading_withheld=bool(original_title and not title),
                text_withheld=bool(original_body and not text),
                text_redacted=bool(text and text != original_body),
                authorized_markers=authorized,
                source_url=record.source_url + "#" + item["id"],
                archival_ref=record.archival_ref,
                **metadata,
            )
        )

    for index, (node, note) in enumerate(
        zip(body.iter(TEI + "note"), record.editorial_notes, strict=True), 1
    ):
        original = note["text"]
        text = mask(original, "note")
        if text and owners.get(node) in private_items:
            omissions["note_context"] += 1
            text = ""
        note["text"] = text or (MARKER if original else "")
        notes.append(
            dict(
                unit_id=uid,
                item_id=owners.get(node),
                position=index,
                **note,
                text_withheld=bool(original and not text),
                text_redacted=bool(text and text != original),
            )
        )

    # Rebuild the reading text from the same fields used in the item table.
    # Preserve introductions and closing passages in their original order.
    entries = dict(zip(agenda, record.agenda_items, strict=True))
    passages = []
    for child in body:
        nested = [entries[n] for n in child.iter(TEI + "div") if n in entries]
        if nested:
            passages.extend(nested)
        elif child.tag not in {TEI + "index", TEI + "note"}:
            value = render(child)
            if value:
                passages.append(mask(value, "other") or MARKER)
    return record.minute() | metadata | {"text": passages}, items, notes


def finalize_text(meetings, items, notes, withheld, omissions, overlap):
    """Apply identical-field exclusions even when the flagged copy came later."""
    catalog = {row["item_id"]: row for row in items}
    annotations = {(row["unit_id"], row["position"]): row for row in notes}
    for meeting in meetings:
        uid = meeting["unit_id"]
        for item in meeting["agenda_items"]:
            row = catalog[uid + "#" + item["id"]]
            for field, flag in (
                ("text", "text_withheld"),
                ("title", "heading_withheld"),
            ):
                if not row[field]:
                    continue
                duplicate = fingerprint(row[field]) in withheld
                if duplicate or overlap.contains(row[field]):
                    row[field], row[flag], item[field] = "", True, MARKER
                    if field == "text":
                        row["text_redacted"] = False
                    omissions[("duplicate_" if duplicate else "overlap_") + field] += 1
        for index, note in enumerate(meeting["editorial_notes"], 1):
            duplicate = fingerprint(note["text"]) in withheld
            if duplicate or overlap.contains(note["text"]):
                row = annotations[uid, index]
                row["text"] = note["text"] = MARKER
                row["text_withheld"] = True
                row["text_redacted"] = False
                omissions["duplicate_note" if duplicate else "overlap_note"] += 1
        passages = []
        for part in meeting["text"]:
            if isinstance(part, dict):
                passages.extend((part["title"], part["text"]))
            else:
                hide = fingerprint(part) in withheld or overlap.contains(part)
                passages.append(MARKER if hide else part)
        meeting["text"] = "\n".join(p for p in passages if p)


def cross_references(graph, all_items, visible, counts):
    links = []
    for (src, dest), refs in sorted(graph.items()):
        counts["link_occurrences"] += len(refs)
        if dest not in all_items:
            counts["non_agenda_or_missing_occurrences"] += len(refs)
            continue
        if src.split("#")[0] == dest.split("#")[0]:
            counts["same_meeting_occurrences"] += len(refs)
            continue
        counts["resolved_pairs"] += 1
        if src not in visible or dest not in visible:
            counts["withheld_pairs"] += 1
            continue
        links.append(
            {
                "source_id": src,
                "target_id": dest,
                "occurrences": len(refs),
                "note_occurrences": sum(inside for inside, _ in refs),
                "note_ids": sorted({note for inside, note in refs if inside and note}),
            }
        )
    return links


def select(archive: Path, review: Path, decisions):
    counts, omissions, graph = Counter(), Counter(), defaultdict(list)
    all_items, seen, withheld = set(), set(), set()
    exclusions = Exclusions()
    overlap = HeadingOverlap()
    meetings, items, notes, attendance = [], [], [], []
    with review.open("x", encoding="utf-8", newline="") as output:
        writer = None
        for path, raw in sources(archive):
            root = ET.fromstring(raw)
            record = parse(root, path, hashlib.sha256(raw).hexdigest())
            uid = record.unit_id
            if uid in seen:
                raise ValueError(f"duplicate meeting {uid}")
            seen.add(uid)
            body = root.find(f"{TEI}text/{TEI}body")
            collect_links(body, uid, graph, all_items)
            blocked = record.blocked or bool(
                risk(record.title) or risk(record.archival_ref or "")
            )
            include = not blocked
            if decisions is not None:
                key = decisions.pop(uid, None)
                if key and (blocked or key != (path, record.source_sha256)):
                    raise ValueError(f"blocked or stale approval for {uid}")
                include = bool(key)
            row = record.review() | {"included": "yes" if include else "no"}
            if blocked:
                row["decision"] = "blocked"
            elif include and decisions is not None:
                row["decision"] = "approve"
            if writer is None:
                writer = csv.DictWriter(output, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            if not include:
                exclusions.add(record)
                continue
            meeting, agenda, annotations = screen_meeting(
                root, body, record, omissions, withheld, overlap
            )
            meetings.append(meeting)
            items.extend(agenda)
            notes.extend(annotations)
            attendance.extend(officials(root, uid))
    if decisions:
        raise ValueError("unmatched meeting approvals")
    if not meetings:
        raise ValueError("no eligible meetings")
    visible = {item["item_id"] for item in items}
    links = cross_references(graph, all_items, visible, counts)
    counts.update(input_meetings=len(seen), input_items=len(all_items))
    exclusions.bodies.update(withheld)
    finalize_text(meetings, items, notes, exclusions.bodies, omissions, overlap)
    tables = {
        "minutes": meetings,
        "items": items,
        "notes": notes,
        "attendance": attendance,
        "references": links,
    }
    return tables, exclusions, dict(counts), dict(omissions)
