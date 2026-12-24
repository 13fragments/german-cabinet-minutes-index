# Retrieve earlier discussions from cabinet records

Protocol 2, December 24, 2026. The index covers 1949–1995. The benchmark covers 1949–1976. The only post-1976 cross-meeting link in the December 23 export points forward in 1978.

## Queries and judgments

1. Resolve each directed cross-meeting reference against the document ID and agenda fragment. Count each ordered pair once and keep its frequency.
2. Select a query when its visible heading has at least two alphabetic terms and cites a strictly earlier item with a visible heading. A body can be absent or withheld.
3. Use those earlier targets as positives. Other items remain unjudged. Editorial selection limits the task to recovery of recorded citations.
4. Sort queries by date. Take the date at rank `ceil(query_count / 5)`, counting from one. All queries through that date go to development. The rest go to test. No day crosses the boundary.
5. Freeze settings on development. Search eligible items strictly earlier than each query. Exclude reference edges, judgments, notes, and future records from ranker inputs. The same item can serve as an earlier result and a query.

Protocol 1 assigned whole connected components to splits. One component contained 7,261 of 7,853 test queries and development had only 133 queries. Protocol 2 measures transfer from earlier dates to later ones. The first years have denser references. Linked discussions and repeated headings can cross the boundary.

The local items table retains `component_split` for separate graph experiments. The queries table defines the reported split. Screening and query membership also changed. Compare methods within the same build and split.

## Baselines

- Both datasets use the ten most recent eligible items. Sort by date and break ties by descending item ID.
- The index ranks items by the count of distinct shared policy tags. Use recency for ties and to fill any remaining positions. When a query has no tags the two index methods agree.
- The private build runs BM25 on visible headings. Use case-folded alphabetic tokens, k1 of 1.2, and b of 0.75. Compute length and frequency statistics only from strictly earlier headings. Return up to ten matching items.

The generic slice contains headings whose only alphabetic tokens after case folding are the three words in *Außerhalb der Tagesordnung*. This includes punctuation variants. Report the full set, this slice, and the remaining queries separately.

For each query, recall at ten divides the number of retrieved positives by the number of known positives. Reciprocal rank uses the first positive in the top ten, or zero when absent. Average each metric across queries in the group. These scores cannot establish historical accuracy, exhaustive relevance, or causal influence.
