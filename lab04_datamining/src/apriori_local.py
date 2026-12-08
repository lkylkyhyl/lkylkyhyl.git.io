#!/usr/bin/env python3
"""Single-machine non-parallel Apriori frequent itemset and association rule miner."""

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


def load_transactions(path: Path) -> list[tuple[str, ...]]:
    """Load basket transactions as sorted deduplicated tuples."""
    transactions: list[tuple[str, ...]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            raw = line.strip()
            if not raw:
                continue
            items = tuple(sorted({part.strip() for part in raw.split(",") if part.strip()}))
            if items:
                transactions.append(items)
    return transactions


def apriori_frequent_itemsets(
    transactions: list[tuple[str, ...]],
    min_support_count: int,
) -> tuple[dict[tuple[str, ...], int], dict[int, int]]:
    """Run classic level-wise Apriori on a single machine and return exact counts."""
    item_counts: Counter[str] = Counter()
    for tx in transactions:
        item_counts.update(tx)

    l1 = {
        (item,): cnt
        for item, cnt in item_counts.items()
        if cnt >= min_support_count
    }
    all_frequent: dict[tuple[str, ...], int] = dict(l1)
    candidate_stats: dict[int, int] = {1: len(item_counts)}

    lk_sorted = sorted(l1.keys())
    k = 2
    while lk_sorted:
        prev_set = set(lk_sorted)
        # Join step: join pairs sharing the first k-2 items
        by_prefix: dict[tuple[str, ...], list[str]] = defaultdict(list)
        for itemset in lk_sorted:
            by_prefix[itemset[:-1]].append(itemset[-1])

        ck: list[tuple[str, ...]] = []
        for prefix, tails in by_prefix.items():
            if len(tails) < 2:
                continue
            for i in range(len(tails)):
                for j in range(i + 1, len(tails)):
                    cand = prefix + (tails[i], tails[j])
                    # Prune step: all (k-1)-subsets must be frequent
                    if all(sub in prev_set for sub in combinations(cand, k - 1)):
                        ck.append(cand)

        candidate_stats[k] = len(ck)
        if not ck:
            break

        # Index candidates by first item for fast deterministic counting
        active_items = {item for cand in ck for item in cand}
        by_first: dict[str, list[tuple[tuple[str, ...], frozenset[str]]]] = defaultdict(list)
        for cand in ck:
            by_first[cand[0]].append((cand, frozenset(cand[1:])))

        ck_counts: Counter[tuple[str, ...]] = Counter()
        for tx in transactions:
            if len(tx) < k:
                continue
            filtered = [item for item in tx if item in active_items]
            if len(filtered) < k:
                continue
            tail_set = frozenset(filtered)
            for idx in range(len(filtered) - k + 1):
                first = filtered[idx]
                cands = by_first.get(first)
                if not cands:
                    continue
                for cand, rest in cands:
                    if rest.issubset(tail_set):
                        ck_counts[cand] += 1

        next_lk = {
            cand: cnt
            for cand, cnt in ck_counts.items()
            if cnt >= min_support_count
        }
        if not next_lk:
            break

        all_frequent.update(next_lk)
        lk_sorted = sorted(next_lk.keys())
        k += 1

    return all_frequent, candidate_stats


def generate_association_rules(
    frequent_itemsets: dict[tuple[str, ...], int],
    num_transactions: int,
    min_confidence: float,
) -> list[dict]:
    """Generate sorted association rules from frequent itemsets."""
    rules: list[dict] = []
    for itemset, sup_cnt in frequent_itemsets.items():
        if len(itemset) < 2:
            continue
        sup_ratio = sup_cnt / num_transactions
        for r in range(1, len(itemset)):
            for ant in combinations(itemset, r):
                ant_tuple = tuple(ant)
                cons_tuple = tuple(x for x in itemset if x not in ant_tuple)
                ant_cnt = frequent_itemsets[ant_tuple]
                cons_cnt = frequent_itemsets[cons_tuple]
                conf = sup_cnt / ant_cnt
                if conf + 1e-12 >= min_confidence:
                    lift = (sup_cnt * num_transactions) / (ant_cnt * cons_cnt)
                    rules.append(
                        {
                            "antecedent": ",".join(ant_tuple),
                            "consequent": ",".join(cons_tuple),
                            "support_count": sup_cnt,
                            "support": sup_ratio,
                            "confidence": conf,
                            "lift": lift,
                        }
                    )

    rules.sort(
        key=lambda r: (
            -round(r["confidence"], 10),
            -round(r["lift"], 10),
            -r["support_count"],
            r["antecedent"],
            r["consequent"],
        )
    )
    return rules


def write_outputs(
    output_dir: Path,
    frequent_itemsets: dict[tuple[str, ...], int],
    rules: list[dict],
    num_transactions: int,
    metrics: dict,
) -> None:
    """Persist frequent itemsets, rules, and execution metrics deterministically."""
    output_dir.mkdir(parents=True, exist_ok=True)

    sorted_items = sorted(
        frequent_itemsets.items(),
        key=lambda kv: (len(kv[0]), -kv[1], ",".join(kv[0])),
    )
    freq_lines = ["k\titemset\tcount\tsupport"]
    for itemset, cnt in sorted_items:
        freq_lines.append(
            f"{len(itemset)}\t{','.join(itemset)}\t{cnt}\t{cnt / num_transactions:.10f}"
        )
    (output_dir / "frequent_itemsets.tsv").write_text(
        "\n".join(freq_lines) + "\n", encoding="utf-8"
    )

    rule_lines = ["antecedent\tconsequent\tsupport_count\tsupport\tconfidence\tlift"]
    for r in rules:
        rule_lines.append(
            f"{r['antecedent']}\t{r['consequent']}\t{r['support_count']}\t"
            f"{r['support']:.10f}\t{r['confidence']:.10f}\t{r['lift']:.10f}"
        )
    (output_dir / "association_rules.tsv").write_text(
        "\n".join(rule_lines) + "\n", encoding="utf-8"
    )

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Local sequential Apriori miner")
    parser.add_argument("--input", required=True, help="Path to transactions CSV file")
    parser.add_argument("--output-dir", required=True, help="Directory for output files")
    parser.add_argument("--min-support", type=float, default=0.005, help="Minimum support ratio")
    parser.add_argument("--min-confidence", type=float, default=0.30, help="Minimum confidence")
    args = parser.parse_args()

    t0 = time.perf_counter()
    transactions = load_transactions(Path(args.input))
    num_transactions = len(transactions)
    unique_items = len({item for tx in transactions for item in tx})
    min_support_count = max(1, math.ceil(args.min_support * num_transactions - 1e-12))

    frequent_itemsets, candidate_stats = apriori_frequent_itemsets(
        transactions, min_support_count
    )
    rules = generate_association_rules(
        frequent_itemsets, num_transactions, args.min_confidence
    )
    elapsed = time.perf_counter() - t0

    level_counts: dict[str, int] = {}
    for itemset in frequent_itemsets:
        k = str(len(itemset))
        level_counts[k] = level_counts.get(k, 0) + 1

    metrics = {
        "mode": "local_sequential_apriori",
        "num_transactions": num_transactions,
        "unique_items": unique_items,
        "min_support_ratio": args.min_support,
        "min_support_count": min_support_count,
        "min_confidence": args.min_confidence,
        "candidate_counts_by_k": {str(k): v for k, v in sorted(candidate_stats.items())},
        "frequent_counts_by_k": dict(sorted(level_counts.items())),
        "total_frequent_itemsets": len(frequent_itemsets),
        "total_association_rules": len(rules),
        "elapsed_seconds": round(elapsed, 4),
    }

    write_outputs(
        Path(args.output_dir), frequent_itemsets, rules, num_transactions, metrics
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
