---
title: German Cabinet Minutes
sdk: static
app_file: index.html
datasets:
  - 13fragments/german-cabinet-minutes
  - 13fragments/german-cabinet-minutes-index
colorFrom: blue
colorTo: indigo
---

# German cabinet minutes, 1949–1995

[Search the text](https://13fragments-german-cabinet-minutes-index.static.hf.space/#text?q=Einigungsvertrag) · [Download the minutes](https://huggingface.co/datasets/13fragments/german-cabinet-minutes) · [Use the topic index](https://huggingface.co/datasets/13fragments/german-cabinet-minutes-index) · [Read offline](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v2.0.0/cabinet-minutes.html)

13fragments prepared this independent reader from the [Bundesarchiv online edition](https://kabinettsprotokolle.bundesarchiv.de/). The Bundesarchiv is preparing its own official publication separately.

> Bundesarchiv (Hrsg.): Die Kabinettsprotokolle der Bundesregierung, URL: https://kabinettsprotokolle.bundesarchiv.de/, Stand des Datenexports: 23.12.2026.

## Scope

**Full text** searches within 22,063 headings and 21,548 agenda bodies across 23,220 items. It retains historical spelling, names, and official statements. The reader omits notes, attachments, and selected passages. See the [coverage table](https://huggingface.co/datasets/13fragments/german-cabinet-minutes#interpret-the-tables) for exclusions.

**Index** opens on *Europa*. Its 42 topic rules match 14,628 of 21,561 items in a separate screened version. The [reunification topic in 1989–1991](https://13fragments-german-cabinet-minutes-index.static.hf.space/#find?topic=Wiedervereinigung&from=1989&to=1991) groups several German expressions. Literal searches in Full text can give different results.

| Task | Control | What to expect |
|---|---|---|
| Search a phrase | Full text | Case-insensitive matches in the original spelling |
| Compare fields | Heading or Body | An item can match both |
| Select a period | Year, then End year | Inclusive dates |
| Follow references | Include cited items | One outgoing step |
| Save results | Export CSV | Field labels and source links |
| Cite a record | Cite | Date, position, and source URL |

The text table has 29,814 links between agenda items across meetings. The topic index has 24,504. Editorial links become sparse after 1976. The original retrieval benchmark covers 1949–1976 only.

The hosted reader loads text on demand. The [offline HTML](https://github.com/13fragments/german-cabinet-minutes-index/releases/download/v2.0.0/cabinet-minutes.html) includes both datasets for browsing, both fonts, and their licenses. [Source and verification](https://github.com/13fragments/german-cabinet-minutes-index/tree/v2.0.0)
