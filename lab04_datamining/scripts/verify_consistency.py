#!/usr/bin/env python3
"""Verify 100% consistency between non-parallel Apriori and Spark SON outputs."""

import json
import math
from collections import Counter
from pathlib import Path


def parse_frequent_tsv(path: Path) -> list[tuple[int, str, int, str]]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines[0] == "k\titemset\tcount\tsupport", f"Bad header in {path}: {lines[0]}"
    rows = []
    for line in lines[1:]:
        k_s, itemset, cnt_s, sup_s = line.split("\t")
        rows.append((int(k_s), itemset, int(cnt_s), sup_s))
    return rows


def parse_rules_tsv(path: Path) -> list[tuple[str, str, int, str, str, str]]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines[0] == "antecedent\tconsequent\tsupport_count\tsupport\tconfidence\tlift", (
        f"Bad header in {path}: {lines[0]}"
    )
    rows = []
    for line in lines[1:]:
        ant, cons, cnt_s, sup_s, conf_s, lift_s = line.split("\t")
        rows.append((ant, cons, int(cnt_s), sup_s, conf_s, lift_s))
    return rows


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    data_path = root / "data" / "groceries.csv"
    local_dir = root / "results" / "local"
    spark_dir = root / "results" / "spark"

    local_metrics = json.loads((local_dir / "metrics.json").read_text(encoding="utf-8"))
    spark_metrics = json.loads((spark_dir / "metrics.json").read_text(encoding="utf-8"))

    # 1. Exact byte-for-byte text comparison of TSV outputs
    local_freq_text = (local_dir / "frequent_itemsets.tsv").read_text(encoding="utf-8")
    spark_freq_text = (spark_dir / "frequent_itemsets.tsv").read_text(encoding="utf-8")
    assert local_freq_text == spark_freq_text, "Frequent itemsets differ between local and Spark!"

    local_rules_text = (local_dir / "association_rules.tsv").read_text(encoding="utf-8")
    spark_rules_text = (spark_dir / "association_rules.tsv").read_text(encoding="utf-8")
    assert local_rules_text == spark_rules_text, "Association rules differ between local and Spark!"

    hdfs_freq_identical = None
    hdfs_rules_identical = None
    if (spark_dir / "hdfs_frequent_itemsets.tsv").exists():
        hdfs_freq_text = (spark_dir / "hdfs_frequent_itemsets.tsv").read_text(encoding="utf-8")
        assert hdfs_freq_text == local_freq_text, "HDFS frequent itemsets differ from local!"
        hdfs_freq_identical = True
    if (spark_dir / "hdfs_association_rules.tsv").exists():
        hdfs_rules_text = (spark_dir / "hdfs_association_rules.tsv").read_text(encoding="utf-8")
        assert hdfs_rules_text == local_rules_text, "HDFS association rules differ from local!"
        hdfs_rules_identical = True

    # 2. Independent brute-force oracle verification of every reported frequent itemset
    transactions = []
    with data_path.open("r", encoding="utf-8") as f:
        for line in f:
            raw = line.strip()
            if not raw:
                continue
            tx = frozenset(p.strip() for p in raw.split(",") if p.strip())
            if tx:
                transactions.append(tx)

    N = len(transactions)
    assert N == local_metrics["num_transactions"] == spark_metrics["num_transactions"]
    min_sup_cnt = local_metrics["min_support_count"]
    assert min_sup_cnt == spark_metrics["min_support_count"]

    freq_rows = parse_frequent_tsv(local_dir / "frequent_itemsets.tsv")
    counts_lookup: dict[tuple[str, ...], int] = {}
    for k, itemset_str, cnt, sup_str in freq_rows:
        items = tuple(itemset_str.split(","))
        assert len(items) == k
        assert cnt >= min_sup_cnt
        fs = frozenset(items)
        actual_cnt = sum(1 for tx in transactions if fs.issubset(tx))
        assert actual_cnt == cnt, f"Count mismatch for {items}: {cnt} != {actual_cnt}"
        assert sup_str == f"{cnt / N:.10f}"
        counts_lookup[items] = cnt

    # 3. Verify every association rule mathematically
    rule_rows = parse_rules_tsv(local_dir / "association_rules.tsv")
    min_conf = local_metrics["min_confidence"]
    for ant_s, cons_s, cnt, sup_s, conf_s, lift_s in rule_rows:
        ant = tuple(ant_s.split(","))
        cons = tuple(cons_s.split(","))
        union = tuple(sorted(ant + cons))
        assert counts_lookup[union] == cnt
        ant_cnt = counts_lookup[ant]
        cons_cnt = counts_lookup[cons]
        conf = cnt / ant_cnt
        lift = (cnt * N) / (ant_cnt * cons_cnt)
        assert conf + 1e-12 >= min_conf
        assert sup_s == f"{cnt / N:.10f}"
        assert conf_s == f"{conf:.10f}"
        assert lift_s == f"{lift:.10f}"

    summary = {
        "passed": True,
        "frequent_itemsets_byte_identical": True,
        "association_rules_byte_identical": True,
        "hdfs_frequent_itemsets_identical": hdfs_freq_identical,
        "hdfs_association_rules_identical": hdfs_rules_identical,
        "independent_oracle_verified_itemsets": len(freq_rows),
        "independent_oracle_verified_rules": len(rule_rows),
        "num_transactions": N,
        "min_support_count": min_sup_cnt,
        "min_confidence": min_conf,
        "local_elapsed_seconds": local_metrics["elapsed_seconds"],
        "spark_elapsed_seconds": spark_metrics["elapsed_seconds"],
        "spark_phase1_seconds": spark_metrics["phase1_seconds"],
        "spark_phase2_seconds": spark_metrics["phase2_seconds"],
        "spark_app_id": spark_metrics.get("spark_app_id"),
        "son_global_candidates_total": spark_metrics["son_global_candidates_total"],
        "frequent_counts_by_k": local_metrics["frequent_counts_by_k"],
    }
    (root / "results" / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
