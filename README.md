# German cabinet minutes, 1949–1995

[Search the text](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?q=Einigungsvertrag) · [Download the minutes](https://huggingface.co/datasets/13fragments/german-cabinet-minutes) · [Explore topics](https://huggingface.co/spaces/13fragments/german-cabinet-minutes-index) · [Read offline](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v2.0.0/cabinet-minutes.html)

13fragments prepared this independent text edition and reference index from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its own official publication separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

**Full text** covers 23,220 agenda items from 2,578 meetings in 1949–1995. The [text edition](edition/README.md) contains 21,548 agenda bodies with 3,509,681 words and 29,814 cross-meeting links. Read the [August 31, 1990 discussion of the Unification Treaty](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?id=d8a3fde2-c6f4-428c-9960-683959989e9f%23Kca6-3ac-42f). Some items contain only a source link. The edition excludes notes, enclosures, and selected sensitive cases and quotations.

**Index** covers 21,561 items and 24,504 cross-meeting links from 2,409 meetings. The [reference dataset](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index) includes fixed topic matches and a heading benchmark. Retrieval queries cover 1949–1976 only. Join the two datasets on `item_id`.

The explorer opens on *Europa*. Choose a year in the chart or select a range using the year menus. Select a dated row to see which discussions it cites and which cite it. The arcs follow date order, with equal space between items. Select **Bundesarchiv** to read the original minutes.

[Explore German reunification in 1989–1991](https://13fragments-german-cabinet-minutes-index.static.hf.space/#find?topic=Wiedervereinigung&from=1989&to=1991). Compare the 5 matching headings with the 42 matching bodies. Four items match both. Export the 43 results as CSV or follow individual links. To repeat the original Schuman example, search for *Schuman*, select **Heading**, and turn on **Include cited items** to expand the list from 21 to 44.

| Task | Start here | Requirements |
|---|---|---|
| Browse offline | [Download the explorer](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v2.0.0/cabinet-minutes.html) and open it locally | A current browser |
| Search a phrase | [Text table and CLI](edition/README.md) | Python 3.12 or later |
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

The [matches table](dataset/matches/) records 44,400 topic matches across 14,628 items. The rules find 8,316 items in headings alone. An incidental mention can trigger a match. Missing text and vocabulary gaps can hide relevant items. Only 285 of 1,043 items in 1992–1995 have tags in either field.

The only cross-meeting link originating after 1976 points forward in 1978. Changes in editorial practice and screening limit comparisons across years. Use the [build report](dataset/report.json) for source and script digests.

## Selected procedural passages

[German Cabinet Minutes — Selected Procedural Passages](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-selected-passages) covers 663 of the 21,561 indexed items (3.1%). This supplement contains 449 short normalized agenda bodies and 214 marked excerpts. Join its coverage table to the index on `item_id`. It favors routine wording and gives no basis for estimating how often the cabinet adopted proposals.

Run `uv run procedure/explore.py --example` to find the July 1984 discussion of the draft Bundesarchivgesetz. The [supplement guide](procedure/guide.md) explains the selection and how to repeat the build.

## Build the explorer

Download the [text dataset](https://huggingface.co/datasets/13fragments/german-cabinet-minutes/tree/v1.0.0) into `data/edition`, including both compressed JSON Lines files. From the repository root, run the following command with Python 3.12 or later.

```sh
python3 explorer/build.py --minutes data/edition --offline data/cabinet-minutes.html
```

Open `data/cabinet-minutes.html` locally. The builder also writes the hosted files to `space/`. Serve that directory over HTTPS or localhost for on-demand loading. The browser checks each download before displaying the text. The build verifies both input tables and the v1.2.1 index manifest.

The HTML embeds [Archivo and IBM Plex Mono](explorer/fonts/) from Fontsource packages `@fontsource-variable/archivo` 5.3.1 and `@fontsource/ibm-plex-mono` 5.3.2. Both fonts use the SIL Open Font License.

## Rebuild with your own export

The [dataset card](dataset/README.md#local-text-and-provenance) explains how to reconstruct the private text preview and the index. The recipe checks the original ZIP digest. Keep your local text and review files outside this repository.

The Bundesarchiv identifies the XML as CC0 1.0. Its terms exclude third-party rights. For a correction or removal request, open an issue with the item ID. Omit personal details and source passages.
