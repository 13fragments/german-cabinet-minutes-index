# German cabinet reference index

[Open the explorer](https://huggingface.co/spaces/13fragments/german-cabinet-minutes-index) · [Get the dataset](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index) · [Download an offline copy](https://github.com/13fragments/german-cabinet-minutes-index/releases/tag/v1.0.0)

Follow 24,504 editorial references across 21,561 agenda items from 2,409 German federal cabinet and committee meetings. 13fragments prepared this independent index from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its own official publication separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

**The index covers 1949–1995. Retrieval queries cover 1949–1976.** The index includes dates, identifiers, agenda positions, citation links, and policy tags. Read the original text at the Bundesarchiv. The repository excludes archival headings, minutes, editorial notes, and participant lists.

Select *Schuman* in the explorer to find 21 tagged items. Turn on **Include cited items** to expand the list to 44. Follow a link to another meeting, select **Original** to read the record, or save the results as CSV.

| Task | Start here | Requirements |
|---|---|---|
| Browse offline | [Download the explorer](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v1.0.0/cabinet-index.html) and open it locally | A current browser |
| Analyze references | [Dataset card and example query](dataset/README.md) | Parquet or JSON Lines reader |
| Check a topic | [42 matching rules](dataset/topics.json) | German words and stems |
| Reproduce scores | [Evaluation protocol](dataset/retrieval.md) and [results](dataset/baseline.csv) | Python 3.12 or later |
| Rebuild from source | [Recipe](recipe/) | uv and a separate copy of the exact December 23 export |

## Run the benchmark

From the repository root, run a small example and then the full CPU evaluation.

```sh
python3 dataset/evaluate.py --example
python3 dataset/evaluate.py dataset --json --out results.json
```

The benchmark asks whether an item retrieves the earlier items cited by the editors. Other items remain unjudged. The chronological split has 1,590 development and 6,358 test queries. Ranking by shared tags and then recency gives 0.3342 recall at ten on test. Recency alone gives 0.1805.

## Interpret missing data

The rules assign tags to 8,316 of 21,561 items. A missing tag can mean that the heading was unavailable or no rule matched. Only 72 of 1,043 items in 1992–1995 have tags. Use dates and source links to explore the gaps.

The only cross-meeting link originating after 1976 points forward in 1978. Changes in editorial practice and screening limit comparisons across years. Use the [build report](dataset/report.json) for source and script digests.

## Rebuild with your own export

The [dataset card](dataset/README.md#local-text-and-provenance) explains how to reconstruct the private text preview and the index. The recipe checks the original ZIP digest. Keep your local text and review files outside this repository.

The Bundesarchiv identifies the XML as CC0 1.0. Its terms exclude third-party rights. For a correction or removal request, open an issue with the item ID. Omit personal details and source passages.
