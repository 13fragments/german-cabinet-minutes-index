---
pretty_name: German Cabinet Minutes, 1949–1995
license: cc0-1.0
language:
  - de
tags:
  - history
  - germany
  - digital-humanities
  - government
  - text-retrieval
configs:
  - config_name: minutes
    default: true
    data_files:
      - split: train
        path: minutes/train.parquet
  - config_name: references
    data_files:
      - split: train
        path: references/train.parquet
---

# German cabinet minutes, 1949–1995

[Search the minutes](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?q=Einigungsvertrag) · [Download Parquet](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/minutes/train.parquet) · [Read offline](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v2.0.0/cabinet-minutes.html)

**Source** · The [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/) supplied the December 23, 2026 TEI export. 13fragments prepared this independent text dataset. The Bundesarchiv is preparing its official repository separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

The table covers **23,220 agenda items** from 2,578 cabinet and committee meetings. It includes 22,063 headings and **21,548 bodies** with 3,509,681 words. The German text retains historical spelling, names, and speaker attributions. The Parquet file is 9.9 MB.

Read the [August 31, 1990 cabinet discussion of the Unification Treaty](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?id=d8a3fde2-c6f4-428c-9960-683959989e9f%23Kca6-3ac-42f). A [literal search for *Einigungsvertrag*](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?q=Einigungsvertrag) finds 24 items across all years. Six headings and 20 bodies contain the word. Two items match both fields.

| Task | Start with | Requirements |
|---|---|---|
| Search words and phrases | [Full text](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?q=Einigungsvertrag) | Current browser |
| Read an example | [One item from 1990](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/example.json) | JSON reader |
| Analyze the text | [Minutes](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/minutes/train.parquet) | Parquet reader |
| Follow editorial links | [References](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/references/train.parquet) | Join by item ID |
| Rebuild the tables | [Source and instructions](https://github.com/13fragments/german-cabinet-minutes-index/tree/v2.0.0/edition) | Original ZIP and uv |

## Search locally

Run the example in an empty directory with uv. It downloads one verified record. Python 3.12 or later can also run the script directly.

```sh
uv run https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/search.py --example
```

[Download the compressed JSON Lines table](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/minutes/train.jsonl.gz) and [search.py](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/search.py). This command writes ten records from 1990 to a new file.

```sh
uv run search.py train.jsonl.gz --query Einigungsvertrag --year 1990 --json --out treaty.jsonl
```

Search uses a case-insensitive substring within one field. Spelling, punctuation, and spaces matter. Use `--field heading` or `--field body` to restrict the search. Without a query, the script returns all rows in the selected years, including source links for items without text.

## Interpret the tables

The `minutes` table has one row per agenda item. The `train` label names the only split. It carries no recommendation about training or evaluation.

| Field | Meaning |
|---|---|
| `item_id`, `meeting_id` | Meeting XML ID plus the agenda anchor, and the meeting XML ID alone |
| `date`, `record_type`, `position` | XML date, cabinet (`minute`) or committee, and one-based XML order within the meeting |
| `heading`, `body` | Normalized German text or null. Use the flags to interpret gaps |
| `status`, `flags` | Coverage category and a list of source or exclusion signals |
| `words` | Whitespace tokens with a letter or digit in the body, excluding omission markers |
| `source_url` | Link to the corresponding agenda item at the Bundesarchiv |

| Status | Items | Meaning |
|---|---:|---|
| `retained` | 20,596 | All available normalized heading and body text |
| `partial` | 1,524 | Some text remains after exclusions |
| `source_only` | 1,095 | Link and metadata only after exclusions |
| `empty` | 5 | Neither field contains text in the source rendering |

The `references` table has 29,814 distinct directed item pairs across meetings. Join `source_id` and `target_id` to `minutes.item_id`. The `occurrences` column counts repeated references. The links include editorial pointers from notes. Either endpoint can lack text.

Within-meeting links and unresolved targets fall outside this table. References become sparse after 1976.

The separate [topic index and retrieval benchmark](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index) uses a smaller set of 21,561 items and 24,504 links. Its 42 topic rules include stems and synonyms. Use its original tables to reproduce the benchmark, which covers 1949–1976 only.

## Editorial choices

The text comes from the curated online edition. The original research files fall outside the export. We read all 2,598 meeting records. Twenty have no agenda items.

The renderer separates nested agenda items, flattens inline markup, and normalizes whitespace. It omits attendance lists, indexes, and the text of editorial notes. Treat tables and lists as plain text. Consult the source before quoting.

An omission within text appears as `[…]`. The flags can overlap.

- `case` omits both fields when German terms signal a possible sensitive case. `personnel` omits bodies of selected personnel items. The checks can also match general policy discussions.
- `enclosure` covers attachments, letters, and related markup. `nested_item` marks a separately listed agenda item.
- `quotation` covers longer quotations, possible source quotations, and uncertain boundaries. Short labels can remain. `overlap` marks a line that repeats material from an exclusion.
- `empty_heading` and `empty_body` mark gaps before text screening. `date_conflict` marks one item where the XML and filename disagree. The table uses the XML date.

These automated rules can miss unmarked material. They can also remove relevant text. A flag describes a rule match and makes no claim about a person. Counts describe the available text. They cannot establish how often the cabinet discussed a subject.

## Reproduce the release

From a checkout of [v2.0.0](https://github.com/13fragments/german-cabinet-minutes-index/tree/v2.0.0), run the following commands with the exact source ZIP from the Bundesarchiv and a new output directory.

```sh
uv run edition/build.py /path/to/export.zip --out data/edition
uv run tests/verify_edition.py /path/to/export.zip data/edition
```

The [report](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/resolve/v1.0.0/report.json) records source and code digests, counts, and exclusions. Both tables ship in Parquet and compressed JSON Lines. Verify a downloaded repository with `sha256sum --check SHA256SUMS`.

## Rights and corrections

The Bundesarchiv marks the XML [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Third-party rights and privacy interests can still apply. The text includes statements made in public office. Check the original context before attributing a view to an individual. Report a correction or removal request in a [dataset discussion](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/discussions) with the item ID. Omit personal details and source passages.
