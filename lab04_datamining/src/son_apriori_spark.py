#!/usr/bin/env python3
"""Distributed Spark RDD SON (Savasere-Omiecinski-Navathe) + Apriori miner."""

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from itertools import combinations
from operator import add
from pathlib import Path

from pyspark import SparkConf, SparkContext, StorageLevel


def parse_transaction(line: str) -> tuple[str, ...]:
    """Parse a CSV basket line into a sorted deduplicated tuple of items."""
    return tuple(sorted({part.strip() for part in line.strip().split(",") if part.strip()}))


def apriori_on_subset(
    transactions: list[tuple[str, ...]],
    min_support_count: int,
) -> list[tuple[str, ...]]:
    """Run Apriori on a single partition and return locally frequent itemsets."""
    item_counts: Counter[str] = Counter()
    for tx in transactions:
        item_counts.update(tx)

    lk_sorted = sorted((item,) for item, cnt in item_counts.items() if cnt >= min_support_count)
    all_frequent = list(lk_sorted)

    k = 2
    while lk_sorted:
        prev_set = set(lk_sorted)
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
                    if all(sub in prev_set for sub in combinations(cand, k - 1)):
                        ck.append(cand)

        if not ck:
            break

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
                cands = by_first.get(filtered[idx])
                if not cands:
                    continue
                for cand, rest in cands:
                    if rest.issubset(tail_set):
                        ck_counts[cand] += 1

        next_lk = sorted(cand for cand, cnt in ck_counts.items() if cnt >= min_support_count)
        if not next_lk:
            break
        all_frequent.extend(next_lk)
        lk_sorted = next_lk
        k += 1

    return all_frequent


def generate_association_rules(
    frequent_itemsets: dict[tuple[str, ...], int],
    num_transactions: int,
    min_confidence: float,
) -> list[dict]:
    """Generate sorted association rules from globally verified frequent itemsets."""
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Spark RDD SON/Apriori miner")
    parser.add_argument("--input", required=True, help="HDFS or local input path")
    parser.add_argument("--hdfs-output", required=True, help="HDFS output root path")
    parser.add_argument("--local-output-dir", required=True, help="Local directory for results & metrics")
    parser.add_argument("--min-support", type=float, default=0.005, help="Minimum support ratio")
    parser.add_argument("--min-confidence", type=float, default=0.30, help="Minimum confidence")
    parser.add_argument("--partitions", type=int, default=4, help="Number of RDD partitions")
    args = parser.parse_args()

    conf = SparkConf().setAppName("lab4-son-apriori-spark")
    sc = SparkContext(conf=conf)
    sc.setLogLevel("WARN")

    t0 = time.perf_counter()

    baskets_rdd = (
        sc.textFile(args.input, minPartitions=args.partitions)
        .filter(lambda line: bool(line.strip()))
        .map(parse_transaction)
        .filter(lambda tx: len(tx) > 0)
        .repartition(args.partitions)
        .persist(StorageLevel.MEMORY_AND_DISK)
    )

    num_transactions = baskets_rdd.count()
    unique_items = baskets_rdd.flatMap(lambda tx: tx).distinct().count()
    min_support_count = max(1, math.ceil(args.min_support * num_transactions - 1e-12))

    # SON Phase 1: Local Apriori in each partition + union of candidate itemsets
    t_phase1 = time.perf_counter()
    min_sup_ratio = args.min_support

    def phase1_partition(iterator):
        local_txs = list(iterator)
        if not local_txs:
            return iter(())
        # Pigeonhole principle: ceil(s*N) >= sum(s*n_i), so floor(s*n_i) guarantees 0 false negatives
        local_min_cnt = max(1, math.floor(min_sup_ratio * len(local_txs)))
        return iter(apriori_on_subset(local_txs, local_min_cnt))

    local_candidates_rdd = baskets_rdd.mapPartitions(phase1_partition)
    global_candidates = local_candidates_rdd.distinct().collect()
    phase1_elapsed = time.perf_counter() - t_phase1

    # Organize global candidates by k and first item for broadcast counting
    cands_by_k: dict[int, dict[str, list[tuple[tuple[str, ...], frozenset[str]]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    active_by_k: dict[int, set[str]] = defaultdict(set)
    cand_counts_by_k: dict[int, int] = Counter()
    for cand in global_candidates:
        k = len(cand)
        cand_counts_by_k[k] += 1
        active_by_k[k].update(cand)
        if k > 1:
            cands_by_k[k][cand[0]].append((cand, frozenset(cand[1:])))

    bc_cands = sc.broadcast((dict(cands_by_k), {k: set(v) for k, v in active_by_k.items()}))

    # SON Phase 2: Exact global support count aggregation
    t_phase2 = time.perf_counter()

    def phase2_partition(iterator):
        cands_map, active_map = bc_cands.value
        counts: Counter[tuple[str, ...]] = Counter()
        k1_active = active_map.get(1, set())
        k_levels = sorted(k for k in cands_map if k > 1)

        for tx in iterator:
            for item in tx:
                if item in k1_active:
                    counts[(item,)] += 1
            tx_len = len(tx)
            for k in k_levels:
                if tx_len < k:
                    break
                active_items = active_map[k]
                filtered = [item for item in tx if item in active_items]
                if len(filtered) < k:
                    continue
                tail_set = frozenset(filtered)
                by_first = cands_map[k]
                for idx in range(len(filtered) - k + 1):
                    cands = by_first.get(filtered[idx])
                    if not cands:
                        continue
                    for cand, rest in cands:
                        if rest.issubset(tail_set):
                            counts[cand] += 1
        return counts.items()

    frequent_rdd = (
        baskets_rdd.mapPartitions(phase2_partition)
        .reduceByKey(add)
        .filter(lambda kv: kv[1] >= min_support_count)
        .cache()
    )

    frequent_list = frequent_rdd.collect()
    phase2_elapsed = time.perf_counter() - t_phase2

    # Save distributed frequent itemsets to HDFS
    (
        frequent_rdd.sortBy(lambda kv: (len(kv[0]), -kv[1], ",".join(kv[0])), numPartitions=1)
        .map(lambda kv: f"{len(kv[0])}\t{','.join(kv[0])}\t{kv[1]}\t{kv[1] / num_transactions:.10f}")
        .saveAsTextFile(f"{args.hdfs_output}/frequent_itemsets")
    )

    frequent_itemsets = {cand: cnt for cand, cnt in frequent_list}
    rules = generate_association_rules(
        frequent_itemsets, num_transactions, args.min_confidence
    )

    # Save distributed association rules to HDFS
    rules_rdd = sc.parallelize(
        [
            f"{r['antecedent']}\t{r['consequent']}\t{r['support_count']}\t"
            f"{r['support']:.10f}\t{r['confidence']:.10f}\t{r['lift']:.10f}"
            for r in rules
        ],
        numSlices=1,
    )
    rules_rdd.saveAsTextFile(f"{args.hdfs_output}/association_rules")

    total_elapsed = time.perf_counter() - t0

    level_counts: dict[str, int] = {}
    for itemset in frequent_itemsets:
        k_str = str(len(itemset))
        level_counts[k_str] = level_counts.get(k_str, 0) + 1

    out_dir = Path(args.local_output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sorted_items = sorted(
        frequent_itemsets.items(),
        key=lambda kv: (len(kv[0]), -kv[1], ",".join(kv[0])),
    )
    freq_lines = ["k\titemset\tcount\tsupport"]
    for itemset, cnt in sorted_items:
        freq_lines.append(
            f"{len(itemset)}\t{','.join(itemset)}\t{cnt}\t{cnt / num_transactions:.10f}"
        )
    (out_dir / "frequent_itemsets.tsv").write_text(
        "\n".join(freq_lines) + "\n", encoding="utf-8"
    )

    rule_lines = ["antecedent\tconsequent\tsupport_count\tsupport\tconfidence\tlift"]
    for r in rules:
        rule_lines.append(
            f"{r['antecedent']}\t{r['consequent']}\t{r['support_count']}\t"
            f"{r['support']:.10f}\t{r['confidence']:.10f}\t{r['lift']:.10f}"
        )
    (out_dir / "association_rules.tsv").write_text(
        "\n".join(rule_lines) + "\n", encoding="utf-8"
    )

    metrics = {
        "mode": "spark_rdd_son_apriori",
        "spark_master": sc.master,
        "spark_app_id": sc.applicationId,
        "rdd_partitions": baskets_rdd.getNumPartitions(),
        "num_transactions": num_transactions,
        "unique_items": unique_items,
        "min_support_ratio": args.min_support,
        "min_support_count": min_support_count,
        "min_confidence": args.min_confidence,
        "son_global_candidates_total": len(global_candidates),
        "son_global_candidates_by_k": {str(k): v for k, v in sorted(cand_counts_by_k.items())},
        "frequent_counts_by_k": dict(sorted(level_counts.items())),
        "total_frequent_itemsets": len(frequent_itemsets),
        "total_association_rules": len(rules),
        "phase1_seconds": round(phase1_elapsed, 4),
        "phase2_seconds": round(phase2_elapsed, 4),
        "elapsed_seconds": round(total_elapsed, 4),
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))

    baskets_rdd.unpersist()
    frequent_rdd.unpersist()
    sc.stop()


if __name__ == "__main__":
    main()
