---
license: cc0-1.0
language:
  - de
tags:
  - history
  - germany
  - digital-humanities
  - citation-graph
  - information-retrieval
configs:
  - config_name: items
    default: true
    data_files:
      - split: train
        path: items/train.parquet
  - config_name: references
    data_files:
      - split: train
        path: references/train.parquet
  - config_name: queries
    data_files:
      - split: train
        path: queries/train.parquet
  - config_name: qrels
    data_files:
      - split: train
        path: qrels/train.parquet
---

# German federal cabinet minutes · Reference index

[Open the explorer](https://huggingface.co/spaces/13fragments/german-cabinet-minutes-index) · [Source and offline downloads](https://github.com/13fragments/german-cabinet-minutes-index)

Follow 24,504 editorial references among 21,561 agenda items. 13fragments prepared this independent index from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its official publication separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

**The index covers 1949–1995. Retrieval queries cover 1949–1976 only.** The index includes 2,409 cabinet and committee meetings dated 1949-09-20 through 1995-12-18. The December 23 export contains 2,598 meeting records and 23,220 agenda items. The underlying research files fall outside the export.

This derivative contains dates, meeting types, agenda positions, identifiers, links, and fixed policy tags. It omits archival headings, meeting text, personal name fields, notes, and participant lists. Use `source_url` to read an item at the Bundesarchiv. We checked link targets against the export offline. Website availability can change.

| Task | File or table | What to use |
|---|---|---|
| Locate an item | `items` | `date`, `record_type`, `position`, `source_url` |
| Filter by policy topic | `items`, [topic rules](topics.json) | `topics` |
| Follow a reference | `references` | `source_id`, `target_id`, `occurrences`, `note_occurrences` |
| Evaluate retrieval | `queries`, `qrels` | `query_id`, `before`, `split`, `generic`, `item_id`, `relevance` |
| Rebuild locally | [Recipe](recipe.zip) | Original ZIP, Python 3.12 or later, and uv |

## Try a citation search

The four tables come in Parquet and JSON Lines. Each train file holds a complete table. For evaluation, use the split column in the queries table.

Run this example in DuckDB from the dataset directory. It finds directly cited items without the same Schuman Plan tag. An item ID combines the meeting ID and agenda fragment.

```sql
WITH items AS (SELECT * FROM read_parquet('items/train.parquet'))
SELECT DISTINCT b.date, b.position, b.source_url
FROM read_parquet('references/train.parquet') AS r
JOIN items AS a ON a.item_id = r.source_id
JOIN items AS b ON b.item_id = r.target_id
WHERE list_contains(a.topics, 'Schuman-Plan')
  AND NOT list_contains(b.topics, 'Schuman-Plan')
ORDER BY 1, 3;
```

The 42 rules match German words and stems in available headings. They assign at least one tag to 8,316 items. Labels come from a fixed vocabulary. An empty list means no match or an unavailable heading.

Check the original before interpreting a tag. Changes in editorial practice and screening affect coverage.

## Retrieval task

**1949–1976 only.** The 7,948 queries run from 1949-09-23 through 1976-12-22. The 11,540 positive judgments identify earlier items cited by the editors. Missing links are unjudged.

An item with `eligible=true` has a visible heading in the local build. Its body can be missing. Search eligible items dated strictly before the query.

The 6,669 items dated 1977–1995 lie outside this task. Only one cross-meeting reference originates after 1976. It points forward in 1978. Earlier items can cite later records. The decline in recorded links cannot establish a decline in policy activity.

Run a small real example from an empty directory with curl and uv.

```sh
base=https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index/resolve/v1.0.0
curl -fsSL "$base/example.json" -o example.json
curl -fsSL "$base/evaluate.py" -o evaluate.py
uv run evaluate.py --example
```

From the complete dataset directory, reproduce the full CPU results offline.

```sh
uv run evaluate.py . --json --out results.json
```

Protocol 2 uses dates through 1951-12-18 for development. Later queries form the test set. The generic group contains 266 variants of the German heading for items outside the agenda. The other group contains all remaining queries.

The topic baseline ranks by the number of shared tags, then by recency. When no tags match, it uses recency alone. The [protocol](retrieval.md) explains the separate local heading benchmark and its limitations.

| Split | Group | Method | Queries | Recall at 10 | MRR at 10 |
|---|---|---|---:|---:|---:|
| development | all | recent | 1,590 | 0.1094 | 0.0482 |
| development | all | topics_then_recent | 1,590 | 0.2828 | 0.1885 |
| development | generic | recent | 112 | 0.2039 | 0.0844 |
| development | generic | topics_then_recent | 112 | 0.2039 | 0.0844 |
| development | other | recent | 1,478 | 0.1022 | 0.0454 |
| development | other | topics_then_recent | 1,478 | 0.2887 | 0.1964 |
| test | all | recent | 6,358 | 0.1805 | 0.0781 |
| test | all | topics_then_recent | 6,358 | 0.3342 | 0.2304 |
| test | generic | recent | 154 | 0.2088 | 0.0878 |
| test | generic | topics_then_recent | 154 | 0.2088 | 0.0878 |
| test | other | recent | 6,204 | 0.1797 | 0.0779 |
| test | other | topics_then_recent | 6,204 | 0.3373 | 0.2339 |

## Local text and provenance

The [Bundesarchiv](https://kabinettsprotokolle.bundesarchiv.de/) supplied the curated online edition under CC0 1.0. Third-party rights can still apply. The selection omits 189 meetings, including records with marked enclosures, incomplete data, or conflicting dates. We retain links only when both endpoints pass the same selection. Automated checks can miss material or omit harmless text.

If you already have the exact December 23 export, extract `recipe.zip` in a new directory. Run the following commands there. The recipe checks the ZIP digest and never contacts the edition. Keep the text, review ledger, and text explorer local.

```sh
uv run prepare_release.py /path/to/export.zip --out private
uv run private/hub/evaluate.py private/hub --json
uv run prepare_index.py private --out index
```

- ZIP SHA-256 `92ff566510c1d5c9ea37532cca0c06106de120d9b14810cd7d5c69b49055e377`
- Builder revision `c78048fd447886a76dca718413f2c40cdcc6dc83`
- [Report](report.json) with table counts and script digests
- [Checksums](SHA256SUMS) for all dataset files

For a correction or removal request, open a dataset discussion with the item ID. Omit personal details and source passages.
