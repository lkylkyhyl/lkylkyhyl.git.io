#!/usr/bin/env python3
"""Generate analytical visualizations from verified Groceries SON/Apriori outputs."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def configure_fonts() -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def load_tsv(path: Path) -> list[list[str]]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [line.split("\t") for line in lines[1:]]


def main() -> None:
    configure_fonts()
    root = Path(__file__).resolve().parents[1]
    freq_rows = load_tsv(root / "results" / "local" / "frequent_itemsets.tsv")
    rule_rows = load_tsv(root / "results" / "local" / "association_rules.tsv")
    ver = json.loads((root / "results" / "verification.json").read_text(encoding="utf-8"))

    fig_dir = root / "screenshots"
    fig_dir.mkdir(parents=True, exist_ok=True)

    # Figure 1: Frequent Itemsets by k + Top 12 1-itemsets
    by_k = {int(k): int(v) for k, v in ver["frequent_counts_by_k"].items()}
    k_vals = sorted(by_k.keys())
    k_cnts = [by_k[k] for k in k_vals]

    top1 = [r for r in freq_rows if int(r[0]) == 1][:12]
    top1_names = [r[1] for r in top1][::-1]
    top1_cnts = [int(r[2]) for r in top1][::-1]
    top1_sups = [float(r[3]) * 100 for r in top1][::-1]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4), dpi=220)
    colors_k = ["#2b5c8f", "#3b7cb8", "#5b9bd5", "#89bce8"][: len(k_vals)]
    bars1 = ax1.bar([f"{k}-项集" for k in k_vals], k_cnts, color=colors_k, width=0.55, edgecolor="#1f4166")
    for bar, val in zip(bars1, k_cnts):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + max(k_cnts) * 0.02, str(val),
                 ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax1.set_title("各阶频繁项集数量分布 (min_sup = 0.005)", fontsize=11, fontweight="bold", pad=10)
    ax1.set_ylabel("频繁项集数量", fontsize=10)
    ax1.set_ylim(0, max(k_cnts) * 1.15)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    bars2 = ax2.barh(top1_names, top1_cnts, color="#2e7d6b", height=0.65, edgecolor="#1c4d42")
    for bar, cnt, sup in zip(bars2, top1_cnts, top1_sups):
        ax2.text(cnt + 35, bar.get_y() + bar.get_height() / 2, f"{cnt} ({sup:.1f}%)",
                 va="center", ha="left", fontsize=8.5)
    ax2.set_title("高频单品支持度 Top 12 (N = 9835)", fontsize=11, fontweight="bold", pad=10)
    ax2.set_xlabel("出现事务数 (Support Count)", fontsize=10)
    ax2.set_xlim(0, max(top1_cnts) * 1.25)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)

    plt.tight_layout()
    fig.savefig(fig_dir / "fig_itemsets_summary.png", dpi=220)
    plt.close(fig)

    # Figure 2: Rules Scatter (Support vs Confidence colored by Lift) + Top 10 by Lift
    sups = np.array([float(r[3]) * 100 for r in rule_rows])
    confs = np.array([float(r[4]) * 100 for r in rule_rows])
    lifts = np.array([float(r[5]) for r in rule_rows])

    top_lift_rows = sorted(rule_rows, key=lambda r: (-float(r[5]), -float(r[4])))[:10][::-1]
    rule_labels = [f"{r[0]} -> {r[1]}" for r in top_lift_rows]
    rule_lifts = [float(r[5]) for r in top_lift_rows]
    rule_confs = [float(r[4]) * 100 for r in top_lift_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.6), dpi=220)
    sc = ax1.scatter(sups, confs, c=lifts, cmap="viridis", s=28, alpha=0.82, edgecolors="none")
    cbar = fig.colorbar(sc, ax=ax1)
    cbar.set_label("提升度 (Lift)", fontsize=9.5)
    ax1.set_title(f"关联规则分布 ({len(rule_rows)} 条, min_conf = 30%)", fontsize=11, fontweight="bold", pad=10)
    ax1.set_xlabel("支持度 Support (%)", fontsize=10)
    ax1.set_ylabel("置信度 Confidence (%)", fontsize=10)
    ax1.grid(True, linestyle="--", alpha=0.35)

    bars3 = ax2.barh(range(len(rule_labels)), rule_lifts, color="#c05a2b", height=0.65, edgecolor="#7a3517")
    ax2.set_yticks(range(len(rule_labels)))
    ax2.set_yticklabels(rule_labels, fontsize=7.8)
    for bar, lift_v, conf_v in zip(bars3, rule_lifts, rule_confs):
        ax2.text(lift_v + 0.06, bar.get_y() + bar.get_height() / 2,
                 f"{lift_v:.2f} ({conf_v:.1f}%)", va="center", ha="left", fontsize=8)
    ax2.set_title("高提升度关联规则 Top 10 (Lift / Conf)", fontsize=11, fontweight="bold", pad=10)
    ax2.set_xlabel("提升度 (Lift)", fontsize=10)
    ax2.set_xlim(0, max(rule_lifts) * 1.28)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)

    plt.tight_layout()
    fig.savefig(fig_dir / "fig_association_rules.png", dpi=220)
    plt.close(fig)
    print("Generated charts in:", fig_dir)


if __name__ == "__main__":
    main()
