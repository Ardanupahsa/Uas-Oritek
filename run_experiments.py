"""
Main Experiment Runner & Chart Generator.
Runs all 4 cache architectures across 3 controlled workloads, validates invariants,
exports CSV/JSON results, and generates publication-grade Matplotlib charts.
"""

from __future__ import annotations
import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))

from cache_sim import create_simulator
from workloads import build_all_workloads, load_trace_csv


def main() -> None:
    with open(os.path.join(ROOT, "config.json"), "r", encoding="utf-8") as f:
        cfg = json.load(f)

    workloads_dir = os.path.join(ROOT, "workloads")
    results_dir = os.path.join(ROOT, "results")
    charts_dir = os.path.join(results_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)

    wl_files = build_all_workloads(
        workloads_dir,
        n=cfg["workloads"]["accesses_per_workload"],
        seed=cfg["workloads"]["seed"],
    )

    arch_order = ["baseline_dm", "alt_a_2way", "proposed_v1", "proposed_v2"]
    arch_short = {
        "baseline_dm": "Baseline\n(Direct-Mapped)",
        "alt_a_2way": "Alternatif A\n(2-Way LRU)",
        "proposed_v1": "Usulan v1\n(DM+4VC+Pref)",
        "proposed_v2": "Usulan v2\n(DM+8VC+Conf)",
    }

    rows = []
    for wl_name, wl_path in wl_files.items():
        trace = load_trace_csv(wl_path)
        for arch_key in arch_order:
            sim = create_simulator(arch_key, cfg)
            m = sim.run_trace(trace, wl_name)
            assert m.l1_hits + m.victim_hits + m.misses == m.total_accesses
            row = m.to_dict()
            row["arch_key"] = arch_key
            rows.append(row)

    # Save CSV & JSON
    csv_path = os.path.join(results_dir, "experiment_summary.csv")
    fieldnames = list(rows[0].keys())
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    json_path = os.path.join(results_dir, "experiment_summary.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)

    # Print summary table to stdout
    print("\n=== EXPERIMENT SUMMARY ===")
    print(f"{'Workload':<25} {'Arch':<13} {'Hit%':>7} {'L1Hit':>6} {'VHit':>6} {'Miss':>6} {'AMAT':>7} {'Cycles':>8} {'Pref':>6} {'PrefAcc%':>9} {'Cost':>6}")
    for r in rows:
        print(
            f"{r['workload']:<25} {r['arch_key']:<13} {r['hit_rate_pct']:>7.2f} "
            f"{r['l1_hits']:>6} {r['victim_hits']:>6} {r['misses']:>6} "
            f"{r['amat_cycles']:>7.3f} {r['total_cycles']:>8} {r['prefetches_issued']:>6} "
            f"{r['prefetch_accuracy_pct']:>8.2f}% {r['hardware_cost_score']:>6.2f}"
        )

    # --- Generate Publication-Grade Charts ---
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.fontsize": 9,
    })

    colors = {
        "baseline_dm": "#64748B",   # slate gray
        "alt_a_2way": "#0284C7",    # ocean blue
        "proposed_v1": "#D97706",   # amber
        "proposed_v2": "#0F766E",   # deep teal (winner)
    }
    labels = {
        "baseline_dm": "Baseline (Direct-Mapped)",
        "alt_a_2way": "Alternatif A (2-Way LRU)",
        "proposed_v1": "Usulan v1 (DM+4VC+Always Prefetch)",
        "proposed_v2": "Usulan v2 (DM+8VC+2-Bit Conf+Bypass)",
    }

    wl_names = list(wl_files.keys())
    wl_labels = ["W1: Sequential\nStream", "W2: Strided\nConflict (4-Array)", "W3: Mixed\nRandom Hybrid"]
    x = np.arange(len(wl_names))
    w = 0.19

    # Chart 1: Hit Rate Comparison (%)
    fig, ax = plt.subplots(figsize=(6.8, 3.8), dpi=220, constrained_layout=True)
    for idx, ak in enumerate(arch_order):
        vals = [next(r["hit_rate_pct"] for r in rows if r["workload"] == wl and r["arch_key"] == ak) for wl in wl_names]
        bars = ax.bar(x + (idx - 1.5) * w, vals, width=w, label=labels[ak], color=colors[ak], edgecolor="none")
        for b in bars:
            h = b.get_height()
            ax.annotate(f"{h:.1f}%", xy=(b.get_x() + b.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7.8, fontweight="bold")
    ax.set_ylabel("Total Hit Rate (%)")
    ax.set_title("Perbandingan Total Hit Rate pada 3 Workload Terkontrol (N = 2.000 Akses)")
    ax.set_xticks(x)
    ax.set_xticklabels(wl_labels)
    ax.set_ylim(0, 114)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2, frameon=False)
    fig.savefig(os.path.join(charts_dir, "chart_hit_rate.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Chart 2: AMAT Comparison (Cycles/Access - lower is better)
    fig, ax = plt.subplots(figsize=(6.8, 3.8), dpi=220, constrained_layout=True)
    for idx, ak in enumerate(arch_order):
        vals = [next(r["amat_cycles"] for r in rows if r["workload"] == wl and r["arch_key"] == ak) for wl in wl_names]
        bars = ax.bar(x + (idx - 1.5) * w, vals, width=w, label=labels[ak], color=colors[ak], edgecolor="none")
        for b in bars:
            h = b.get_height()
            ax.annotate(f"{h:.2f}", xy=(b.get_x() + b.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7.8, fontweight="bold")
    ax.set_ylabel("AMAT (Siklus / Akses)")
    ax.set_title("Perbandingan Average Memory Access Time (AMAT) Antar Arsitektur")
    ax.set_xticks(x)
    ax.set_xticklabels(wl_labels)
    ax.set_ylim(0, max(r["amat_cycles"] for r in rows) * 1.18)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2, frameon=False)
    fig.savefig(os.path.join(charts_dir, "chart_amat.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Chart 3: Trade-off Scatter (Mean AMAT vs Relative Hardware Cost)
    fig, ax = plt.subplots(figsize=(6.8, 3.6), dpi=220, constrained_layout=True)
    offsets = {
        "baseline_dm": (12, -16),
        "alt_a_2way": (12, 10),
        "proposed_v1": (12, 12),
        "proposed_v2": (-155, 16),
    }
    for ak in arch_order:
        ak_rows = [r for r in rows if r["arch_key"] == ak]
        mean_amat = np.mean([r["amat_cycles"] for r in ak_rows])
        cost = ak_rows[0]["hardware_cost_score"]
        ax.scatter(cost, mean_amat, s=160, color=colors[ak], zorder=5, edgecolors="white", linewidth=1.5)
        ox, oy = offsets[ak]
        ax.annotate(
            f"{labels[ak]}\n(Biaya {cost:.2f}x, AMAT {mean_amat:.2f})",
            xy=(cost, mean_amat),
            xytext=(ox, oy),
            textcoords="offset points",
            fontsize=8.5,
            fontweight="bold" if ak == "proposed_v2" else "normal",
            arrowprops=dict(arrowstyle="->", color="#475569", lw=1.0),
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=colors[ak], lw=1.0, alpha=0.95),
        )
    ax.set_xlabel("Biaya Perangkat Keras Relatif (Baseline Direct-Mapped = 1.00x)")
    ax.set_ylabel("Rata-rata AMAT pada 3 Workload (Siklus)")
    ax.set_title("Analisis Trade-Off: Kinerja (AMAT) vs Biaya Perangkat Keras Relatif")
    ax.set_xlim(0.95, 1.38)
    ax.set_ylim(0, max(np.mean([r["amat_cycles"] for r in rows if r["arch_key"] == ak]) for ak in arch_order) * 1.25)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.savefig(os.path.join(charts_dir, "chart_tradeoff.png"), dpi=220, bbox_inches="tight")
    plt.close(fig)

    print(f"\nCharts saved to: {charts_dir}")


if __name__ == "__main__":
    main()
