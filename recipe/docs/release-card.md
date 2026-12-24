---
language:
  - de
license: cc0-1.0
task_categories:
  - text-retrieval
tags:
  - history
  - political-science
  - digital-humanities
  - germany
configs:
{{configs}}
---

# German federal cabinet minutes and editorial references

**Private research preview · {{selection}}.** 13fragments prepared this independent dataset from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its own official publication separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

**The source spans 1949–1995. The retrieval benchmark covers 1949–1976 only.** This selection has queries dated {{query_range}}. The {{items_after_1976}} later items remain available for study. The only post-1976 source link between meetings points forward in 1978, so it cannot produce an earlier-item query.

This build contains {{minutes}} meetings and {{items}} agenda items dated {{date_min}} through {{date_max}}. It preserves {{references}} directed references between items in different meetings. The original delivery contains 2,598 meeting records and 23,220 agenda items. It covers the curated online edition and excludes the underlying research files.

The conversion uses the German TEI text without OCR or generated summaries. It normalizes spacing and removes inline index entries. It keeps notes separate from the minutes.

The selection omits {{removed}} meetings and withholds {{withheld_bodies}} item bodies, {{withheld_titles}} headings, and {{withheld_notes}} notes. An additional {{redacted_bodies}} bodies and {{redacted_notes}} notes retain surrounding text with `[…]` in place of quoted passages. Check `text_redacted` for partial omissions.

A blank field with `heading_withheld` or `text_withheld` set to true indicates screening. Another {{empty_headings}} headings and {{empty_bodies}} bodies yielded no inline text during extraction. They have no withholding flag. Nested meeting text uses `[…]` for omissions.

| Research task | Table | Key fields |
|---|---|---|
| Cite an agenda item | `items` | `item_id`, `source_url`, `archival_ref` |
| Read meeting text or compare documents | `minutes`, `documents` | `unit_id`, `text`, `body` |
| Check annotations and listed officials | `notes`, `attendance` | `unit_id`, `item_id` for notes, `role` for officials |
| Follow references across meetings | `references` | `source_id`, `target_id`, `occurrences`, `note_ids` |
| Retrieve earlier discussions | `queries`, `qrels` | `query_id`, `before`, `split`, `item_id` |

## Follow the Schuman Plan

Open `explorer.html` in a current desktop or mobile browser. The explorer works offline. Choose a heading, follow an incoming or outgoing link, and select **Cite** for its shelfmark and original link. Select **Include cited items** to expand the matches by one step. Use **Download CSV** for a list of the current results with shelfmarks and links.

Use **Original** to visit the edition. The build checks identifier and fragment resolution against the XML offline. Website availability can change.

Run the following query from this directory in DuckDB. It finds directly cited items whose headings omit the original search term.

```sql
WITH items AS (SELECT * FROM read_parquet('items/train.parquet'))
SELECT DISTINCT b.date, b.title, b.archival_ref, b.source_url
FROM read_parquet('references/train.parquet') AS r
JOIN items AS a ON a.item_id = r.source_id
JOIN items AS b ON b.item_id = r.target_id
WHERE a.title ILIKE '%Schuman%' AND b.title NOT ILIKE '%Schuman%'
  AND b.title <> ''
ORDER BY 1, 4;
```

A cross-reference records an explicit XML link. It may point to a later discussion. Two opposite references count separately.

The source and target IDs combine a meeting ID with the agenda fragment. The note ID list identifies the source annotations where available. A withheld note can retain a structural citation. The number of retained links originating in 1977 or later is {{late}}. Treat this change as a difference in editorial coverage.

## How to read the records

The tables come in Parquet and UTF-8 JSON Lines. The file split `train` contains each complete table. For evaluation, use the `split` column in `queries`.

The two meeting views contain the same meetings. Use `unit_id` to join them. An item position identifies source order. The `attendance` table lists chancellors and ministers recorded in the participant lists. A name in this table does not establish that the person spoke. A missing attendance entry does not establish absence.

The build separates {{notes}} body notes, including commentary and department labels. A null `item_id` denotes a meeting-level note. The `minutes` table also contains the ordered agenda and body notes. The `documents` table provides FOIArchive-style document fields. Unavailable page and classification information stays null.

The `source_sha256` digest identifies the individual XML file.

## Retrieval task

**1949–1976 only.** Given a heading, retrieve earlier items that the editors explicitly linked. The selection contains {{queries}} queries and {{qrels}} positive judgments. Both endpoints require visible headings. A body can be missing at either end.

Missing links are unjudged. The [evaluation protocol](retrieval.md) explains the time filter.

```sh
uv run evaluate.py --example
uv run evaluate.py . --json --out results.json
```

The example uses a small selection of real headings to check the script. Use the second command to reproduce the scores below. Both methods run locally on CPU. BM25 uses title terms only and estimates term frequencies from strictly earlier headings. The recency baseline takes the ten most recent earlier items.

Protocol 2 assigns dates through {{cutoff}} to development and later dates to test. The generic group contains {{generic_queries}} variants of *Außerhalb der Tagesordnung* after tokenization. The other group contains all remaining queries. Repeated headings, shared references across dates, and changes in editorial coverage can affect scores.

| Split | Group | Method | Queries | Recall at 10 | MRR at 10 |
|---|---|---|---:|---:|---:|
{{scores}}

## Provenance and review

The Bundesarchiv marks the XML as CC0 1.0. Its terms exclude third-party rights. The pipeline blocks meetings with marked enclosures, circulation procedures, conflicting dates, or incomplete records. It screens personal information and quotations.

In {{anchored_items}} items the TEI pairs angle marks with matched chancellor authorization anchors. The importer preserves these markers. This editorial convention conveys no publication permission. Screening can miss material or obscure harmless passages. Keep this text build private.

- Source ZIP SHA-256 `{{digest}}`
- Builder revision `{{revision}}`
- [Build report](report.json) with counts, omissions, and code digests
- [Checksums](SHA256SUMS) for the preview files
