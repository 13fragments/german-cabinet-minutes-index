# German cabinet minutes — Selected procedural passages

**663 of 21,561 agenda items (3.1%).** This selection contains 449 short agenda bodies and 214 marked excerpts from 485 meetings. The median passage is four words long. The longest is 23 words.

Use these passages to study how the cabinet recorded agreement, deferred a bill, or closed an item without comment. For broader research, [search the reference index](https://huggingface.co/spaces/13fragments/german-cabinet-minutes-index) and follow its links to the original discussions. The [Parquet file](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/passages/train.parquet) is 56,519 bytes.

13fragments prepared this independent selection from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its official publication separately. The source is the curated online text. The underlying research files remain outside this collection.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

The [reference index](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index) covers 1949–1995. The selected passages span December 13, 1949, to January 22, 1992. It contains no text for 1961 or 1993–1995 and just one item for 1992. See [counts by year](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/years.csv).

| Status | Items | What readers get |
|---|---:|---|
| `included` | 449 | Heading and complete normalized agenda body, including the recorded time when present |
| `redacted` | 214 | Heading and final paragraph only. A leading `[…]` marks all omitted context |
| `source_only` | 20,898 | Index metadata and source link. Heading, text, subject, and procedure are null |

The selection favors short, recurring language. In 285 entries, the closing paragraph records no comments or discussion. This selection cannot tell you the proportion of bills adopted, how contentious an issue was, or how cabinet practice changed over time.

| Task | Start with | Requirements |
|---|---|---|
| Read an example | The command below | uv and an internet connection |
| Search locally | `passages/train.jsonl` | Python 3.11 or later |
| Find missing items | `coverage/train.parquet` | A Parquet reader |
| Follow references | Join the index on `item_id` | Index v1.0.0 |
| Rebuild the tables | `build.py` and the index recipe | uv and the original export |

## Find the draft archives law

Run this from any directory. The script downloads the 318,097-byte passages file, checks its digest, and finds the July 18, 1984, entry for the Bundesarchivgesetz. Follow the printed link for the preceding discussion.

```sh
base=https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0
uv run "$base/explore.py" --example
```

For offline searches, save the script and the JSON Lines file. This example finds deferrals and writes a new JSON file. Add `--complete` to exclude excerpts.

```sh
curl -fsSL "$base/explore.py" -o explore.py
curl -fsSL "$base/passages/train.jsonl" -o passages.jsonl
python3 explore.py passages.jsonl --procedure deferred --json --out deferrals.json
```

## Read the tables

Choose `passages` for text or `coverage` for one row per index item. The 663 passages also appear in coverage. Counting both tables together would count them twice. Each table has one split called `train` and two equivalent formats, Parquet and JSON Lines.

The fields `item_id`, `date`, `record_type`, `position`, and `source_url` come from the reference index. The date uses YYYY-MM-DD. Position counts agenda items from one. The [reference explorer](https://huggingface.co/spaces/13fragments/german-cabinet-minutes-index) shows the original index. Its separate retrieval benchmark has queries from 1949–1976 only.

The `subject` field identifies 288 draft laws, 34 draft regulations, and 341 items under five recurring headings. The `procedure` field classifies the wording of the closing paragraph. For example, `agreement` can concern an amendment or a proposal. A `resolution` can concern a procedural step. Neither label establishes that a law passed. Check the [204 exact paragraphs and labels](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/formulas.csv) and read the complete source before interpreting a decision.

## How we selected text

1. Start with the index and its local text preview. Skip items with withheld fields, previously masked text, or matched authorization markers. Exclude meetings with marked attachments.
2. Require one heading about a draft law, a draft regulation, or a recurring agenda subject. Check the heading and final paragraph against the XML. Exclude unsupported markup, including person references in the text we retain.
3. Match the entire closing paragraph against the fixed list. Keep the whole body only when it contains that paragraph alone or a meeting time followed by that paragraph. Otherwise omit everything before it.
4. Check the digest of the complete selection before writing either table. The digest covers every heading and body, as well as the links, labels, and missing values.

The renderer normalizes whitespace and omits notes and index entries. It retains original spelling and editorial brackets. A complete item covers the normalized body of one agenda item. It excludes other meeting content, attendance lists, and editorial notes.

The labels come from rules. No person reviewed each item. A missing text can reflect the scope, markup, wording, empty source fields, or screening. The status records what this release includes. It makes no claim about the rights or sensitivity of individual source passages.

## Reproduce the selection

For the data and code digests, see the [report](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/report.json) and [checksums](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0/SHA256SUMS). If you have the exact December 23 delivery, follow the [index recipe](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index/blob/v1.0.0/README.md#local-text-and-provenance) in a private directory. After creating `private/hub`, run these commands from the extracted recipe directory.

```sh
base=https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/resolve/v1.0.0
index=https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index/resolve/v1.0.0
curl -fsSL "$base/build.py" -o build.py
curl -fsSL "$base/formulas.csv" -o formulas.csv
curl -fsSL "$index/items/train.jsonl" -o index.jsonl
uv run build.py --archive /path/to/export.zip --preview private/hub/items/train.jsonl \
  --index index.jsonl --formulas formulas.csv --out rebuilt
```

Keep the XML, preview, and review files private. The [public repository](https://github.com/13fragments/german-cabinet-minutes-index/tree/main/procedure) contains the supplement code.

## Reuse and corrections

The Bundesarchiv marks the XML as [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/legalcode.en). Third-party rights can still apply. The selection covers institutional headings and procedural wording. It excludes embedded documents, quotations identified by the screening rules, and named participants.

13fragments maintains the dataset. Our research interest is to make cabinet procedures searchable while limiting exposure of personal information. We omit the surrounding discussion, except where the entire body fits the short format above. Source links lead to the edition, where more context can identify individuals. For a correction or removal request, [open a dataset discussion](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages/discussions) with just the item ID and the request. Please leave out personal details and source passages.
