"""Exclusions for the December 2026 TEI delivery, applied before every view."""

import re
from collections import Counter

MARK = "[…]"
# These rules describe contexts, not identities. Ministers speaking in their
# official capacity and titles such as Bundeskanzler are not exclusion signals.
CASE = re.compile(
    r"wohnhaft|privat(?:wohnung|anschrift|adresse|telefon)|wohnanschrift|"
    r"geboren(?:e[rns]?)?\s+(?:am|in|[0-9])|geburtsdatum|familienstand|"
    r"geb\. ?\d|anschrift\b|fernruf|telefonnummer|ehebruch|ehescheid|"
    r"suizid|selbstmord|sterilisation|homosex|vergewalt|missbrauch.{0,15}kind|"
    r"unheilbar|diagnos|gesundheitszustand|erkrank|krankenlager|"
    r"schwerkrank|dienstunfähig|arbeitsunfähig|krankheitsbedingt|"
    r"\bkrank(?:e[rns]?|heit|heiten)?\b|patient(?:en|in)?\b|schwangerschaft|"
    r"nervenklinik|psychiatr|drogenabhängig|alkoholkran|todesursache|"
    r"asyl(?:antrag|bewerber(?!leistung|zahlen)|suchend)|einbürgerung|adoption|"
    r"begnadig|gnadengesuch|gnadenerweis|strafverfolg|vorstraf|strafverfahrens?\b|"
    r"verurteil|angeklagt|anklage|haftbefehl|untersuchungshaft|"
    r"verhaft|festgenommen|festnahme|strafhaft|\bermittlungsverfahren|"
    r"freigesprochen|freispruch|strafanzeige|strafantr(?:ag|äg)|tatverdächt|beschuldigt|"
    r"untersuchungsgefang|beleidigung (?:der|des|von)|"
    r"disziplinar(?:verfahren|maßnahm|strafe|sache)|dienstvergehen|beschuldigter|auslieferungsgesuch|"
    r"geisel(?:n|nahme)?\b|entführ|erpressung|misshand|mißhand|"
    r"privatangelegenheit|persönliche angelegenheit|einzelschicksal|"
    r"verdacht|verdächt|strafgefang|häftling|haftentlass|verschlepp|"
    r"ermittlungen gegen|strafbefehl|(?<!sani)täter|verurteilung|"
    r"gesundheitlich|krankenbett|gesundung des bundesministers|genesung|geburtstag|"
    r"geburtsort|geboren\b|schlaganfall|herzinfarkt|krankenhausaufenthalt|"
    r"krebsleiden|krebskrank|ehefrau|minderjährig|"
    r"eingabe des|petition des|ausweisung des|asylfall|personalakte|"
    r"pass(?:nr|nummer)|kontonummer|@",
)
PERSONNEL = re.compile(r"personal(?:ien|angelegenheit|sache|fragen?)\b", re.IGNORECASE)
INDIVIDUAL = re.compile(
    r"\b(?:Dr\.|Prof\.|Herrn?\b|Frau\b|geboren|Alter\b|Lebensjahr|"
    r"dessen|deren|seine[rnms]?|Beamte[nr]?\b|gegen ihn|gegen sie|"
    r"Ruhestand|Bedenken gegen|zurückgestellt|abgelehnt|"
    r"Einzelfall|zur Person|Kandidat|zurückgezogen|Bewerber|entlass)",
    re.IGNORECASE,
)
# Omit quoted text of uncertain origin. Short labels and names of proposals
# stay unless there is an explicit indication of a quoted source.
QUOTE = re.compile(r'„[^“”]*[“”]|"[^"]*"|‚[^‘]*‘|«[^»]*»|»[^«]*«')
SOURCE = re.compile(
    r"\b(?:zitiert|wörtlich|wortlaut|verliest|lautet|schreibt|"
    r"schreiben vom|brief vom|zeitungsartikel|überschrift|zeitung|presseartikel)\b",
    re.IGNORECASE,
)
OPEN = re.compile(r'[„“”"‚‘«»]')
UNMARKED = re.compile(
    r"(?:nachstehenden|folgenden|in folgendem|im) wortlaut\s*:|"
    r"(?:schreibt|wörtlich|verliest|heißt es|zitiert)\s*:|"
    r"^(?:sehr geehrte\w*|lieber herr|hochachtungsvoll|mit freundlichen grüßen|anhang:|anlage:)",
    re.IGNORECASE | re.MULTILINE,
)


def select(title, text, reasons, removed):
    """Return one publication decision. Omitted values never enter public metadata."""
    if CASE.search(title.lower()) or CASE.search(text.lower()):
        reasons.add("case")
        removed.extend((title, text))
        return "", ""
    if PERSONNEL.search(title) and (INDIVIDUAL.search(text) or len(text) > 400):
        reasons.add("personnel")
        removed.append(text)
        text = ""

    def protect(value):
        def replace(m):
            span = m[0]
            before = value[max(0, m.start() - 150) : m.start()]
            if (
                len(span.split()) <= 10
                and "\n" not in span
                and not SOURCE.search(before)
            ):
                return span
            removed.append(span[1:-1])
            reasons.add("quotation")
            return MARK

        masked = QUOTE.sub(replace, value)
        # Multiple paragraphs and unpaired quotation marks can signal a
        # continuation. Do not treat a paragraph break as a closing mark.
        if OPEN.search(QUOTE.sub("", masked)) or UNMARKED.search(
            masked.replace(MARK, "")
        ):
            reasons.add("quotation")
            removed.append(value)
            return ""
        return masked

    return protect(title), protect(text)


def words(value):
    return sum(any(c.isalnum() for c in w) for w in value.replace(MARK, " ").split())


def suppress_repetitions(rows, removed):
    """Prevent reprinting a substantial omitted string via another item."""

    def clean(s):
        return " ".join(re.findall(r"\w+", s.lower()))

    size = 24
    excluded = set()
    short = {}
    for value in removed:
        tokens = clean(value).split()
        if 10 <= len(tokens) < size:
            short.setdefault(tuple(tokens[:6]), set()).add(tuple(tokens))
        for i in range(len(tokens) - size + 1):
            excluded.add(" ".join(tokens[i : i + size]))
    counts = Counter()
    for row in rows:
        for key in ("heading", "body"):
            if not row[key]:
                continue
            parts = row[key].splitlines()
            tokens = []
            lines = []
            for j, part in enumerate(parts):
                group = clean(part).split()
                lines.extend([j] * len(group))
                tokens.extend(group)
            omit = set()
            for i in range(len(tokens) - size + 1):
                if " ".join(tokens[i : i + size]) in excluded:
                    omit.update(lines[i : i + size])
            for i in range(len(tokens) - 9):
                for phrase in short.get(tuple(tokens[i : i + 6]), ()):
                    if tuple(tokens[i : i + len(phrase)]) == phrase:
                        omit.update(lines[i : i + len(phrase)])
            if omit:
                row["flags"].add("overlap")
                counts[key] += len(omit)
                for j in omit:
                    parts[j] = MARK
            row[key] = "\n".join(parts)
    return dict(counts)
