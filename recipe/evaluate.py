# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Retrieve earlier items from local headings or a fixed set of policy tags."""

import argparse
import hashlib
import heapq
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

GENERIC = ["ausserhalb", "der", "tagesordnung"]


def terms(heading):
    return re.findall(r"[^\W\d_]+", heading.casefold())


def assign_splits(items, links):
    """Keep both ends of every cross-reference in one evaluation component."""
    parents = {item["item_id"]: item["item_id"] for item in items}

    def leader(key):
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    for link in links:
        a, b = leader(link["source_id"]), leader(link["target_id"])
        parents[max(a, b)] = min(a, b)
    for item in items:
        digest = hashlib.sha256(leader(item["item_id"]).encode()).hexdigest()
        item["component_split"] = "development" if int(digest, 16) % 5 == 0 else "test"


def tasks(items, links):
    assign_splits(items, links)
    catalog = {item["item_id"]: item for item in items}
    queries, qrels = {}, []
    for edge in links:
        src, dest = edge["source_id"], edge["target_id"]
        row, hit = catalog[src], catalog[dest]
        if (
            len(terms(row["title"])) < 2
            or not hit["title"]
            or hit["date"] >= row["date"]
        ):
            continue
        queries[src] = {
            "query_id": src,
            "query": row["title"],
            "before": row["date"],
            "generic": terms(row["title"]) == GENERIC,
        }
        qrels.append({"query_id": src, "item_id": dest, "relevance": 1})
    # Keep dates intact. Preserve the auxiliary component split on items.
    days = sorted(q["before"] for q in queries.values())
    if days:
        cutoff = days[(len(days) - 1) // 5]
        for q in queries.values():
            q["split"] = "development" if q["before"] <= cutoff else "test"
    return list(queries.values()), qrels


def rankings(items, queries):
    # Insert headings only as they become eligible. IDF and length statistics
    # cannot depend on the query meeting or future records.
    candidates = sorted(
        (item["date"], item["item_id"], item["title"])
        for item in items
        if item["title"]
    )
    length = {}
    postings = defaultdict(list)
    offset = total_words = 0
    for q in sorted(queries, key=lambda row: (row["before"], row["query_id"])):
        while offset < len(candidates) and candidates[offset][0] < q["before"]:
            _, key, title = candidates[offset]
            words = terms(title)
            total_words += len(words)
            length[key] = len(words)
            for word, count in Counter(words).items():
                postings[word].append((key, count))
            offset += 1
        scores = Counter()
        avg = (total_words or 1) / max(offset, 1)
        for word in sorted(set(terms(q["query"]))):
            matches = postings[word]
            weight = math.log(1 + (offset - len(matches) + 0.5) / (len(matches) + 0.5))
            for key, tf in matches:
                scores[key] += (
                    weight * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length[key] / avg))
                )
        recent = [row[1] for row in candidates[max(0, offset - 10) : offset]][::-1]
        yield (
            q,
            {
                "recent": recent,
                "bm25": heapq.nlargest(10, scores, key=scores.get),
            },
        )


def topic_rankings(items, queries):
    """Rank by shared tags, breaking ties by the same chronology as recent."""
    catalog = {row["item_id"]: row for row in items}
    candidates = sorted((i["date"], i["item_id"]) for i in items if i["eligible"])
    postings = defaultdict(list)
    offset = 0
    for q in sorted(queries, key=lambda row: (row["before"], row["query_id"])):
        while offset < len(candidates) and candidates[offset][0] < q["before"]:
            for tag in catalog[candidates[offset][1]]["topics"]:
                postings[tag].append(offset)
            offset += 1
        recent = list(range(offset - 1, max(-1, offset - 11), -1))
        shared = Counter(
            i for tag in catalog[q["query_id"]]["topics"] for i in postings[tag]
        )
        ranked = heapq.nlargest(
            10, shared.keys() | set(recent), key=lambda i: (shared[i], i)
        )
        yield (
            q,
            {
                "recent": [candidates[i][1] for i in recent],
                "topics_then_recent": [candidates[i][1] for i in ranked],
            },
        )


def baseline(items, queries, qrels):
    if not queries:
        return []
    positives = defaultdict(set)
    for rel in qrels:
        positives[rel["query_id"]].add(rel["item_id"])
    totals = defaultdict(Counter)
    rank = topic_rankings if "topics" in items[0] else rankings
    for q, methods in rank(items, queries):
        answers = positives[q["query_id"]]
        for name, ranked in methods.items():
            hits = [i for i, key in enumerate(ranked, 1) if key in answers]
            for group in ("all", "generic" if q["generic"] else "other"):
                total = totals[q["split"], group, name]
                total["queries"] += 1
                total["recall_at_10"] += len(hits) / len(answers)
                total["mrr_at_10"] += 1 / hits[0] if hits else 0
    return [
        {
            "split": split,
            "group": group,
            "method": name,
            "queries": row["queries"],
            **{
                k: round(row[k] / row["queries"], 6)
                for k in ("recall_at_10", "mrr_at_10")
            },
        }
        for (split, group, name), row in sorted(totals.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."))
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.example:
        tables = json.loads(
            Path(__file__).with_name("example.json").read_text(encoding="utf-8")
        )
    else:

        def read(view):
            with (args.folder / view / "train.jsonl").open(encoding="utf-8") as source:
                return [json.loads(line) for line in source]

        tables = [read(name) for name in ("items", "queries", "qrels")]
    results = baseline(*tables)
    if args.out:
        args.out.write_text(
            json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    if args.json:
        print(json.dumps(results))
    else:
        for row in results:
            print(
                row["split"],
                row["group"],
                row["method"],
                row["queries"],
                "queries",
                "Recall@10",
                row["recall_at_10"],
                "MRR@10",
                row["mrr_at_10"],
            )


if __name__ == "__main__":
    main()
