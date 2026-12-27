import argparse
import json
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from config import BASE_DIR
from constants import ISSUE_TYPES
from generator import generate
from tools.attribution import find_root_cause, run_all_checks


ASSETS_DIR = BASE_DIR / "assets"


def run_benchmark(n: int, seed: int):
    counts = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    root_correct = root_total = 0
    clean_total = clean_flagged = 0

    for trace, truth in generate(n, seed=seed):
        findings = run_all_checks(trace)

        if truth is None:
            clean_total += 1
            clean_flagged += bool(findings)
        else:
            root_total += 1
            root = find_root_cause(findings)
            root_correct += bool(root and root["step"] == truth["step"] and root["agent"] == truth["agent"])

        for issue in ISSUE_TYPES:
            predicted = {f["step"] for f in findings if f["issue"] == issue}
            expected = {truth["step"]} if truth and truth["issue"] == issue else set()
            if truth:
                expected |= {extra["step"] for extra in truth.get("also", []) if extra["issue"] == issue}
            counts[issue]["tp"] += len(predicted & expected)
            counts[issue]["fp"] += len(predicted - expected)
            counts[issue]["fn"] += len(expected - predicted)

    def summarize(c):
        precision = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 0.0
        recall = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {"precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3), **c}

    return {
        "traces":              n,
        "faulty_traces":       root_total,
        "clean_traces":        clean_total,
        "per_issue":           {issue: summarize(counts[issue]) for issue in ISSUE_TYPES},
        "root_cause_accuracy": round(root_correct / root_total, 3) if root_total else 0.0,
        "clean_false_alarms":  round(clean_flagged / clean_total, 3) if clean_total else 0.0,
    }


def save_chart(results, path):
    issues = list(results["per_issue"])
    precision = [results["per_issue"][i]["precision"] for i in issues]
    recall = [results["per_issue"][i]["recall"] for i in issues]

    x = np.arange(len(issues))
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.bar(x - 0.2, precision, 0.4, label="Precision", color="#6a3fb5")
    ax.bar(x + 0.2, recall, 0.4, label="Recall", color="#b9a3e3")
    ax.set_xticks(x)
    ax.set_xticklabels([i.replace("_", "\n") for i in issues], fontsize=9)
    ax.set_ylim(0, 1.05)
    ax.set_title(f"Step-level detection on {results['traces']} synthetic traces — "
                 f"root cause accuracy {results['root_cause_accuracy']:.1%}")
    ax.legend(loc="lower left")
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    print("=" * 60)
    print("  agent-trace-lens — Benchmark")
    print("=" * 60)

    results = run_benchmark(args.n, args.seed)

    print(f"{'issue':<22}{'precision':>10}{'recall':>9}{'f1':>7}")
    for issue, s in results["per_issue"].items():
        print(f"{issue:<22}{s['precision']:>10.3f}{s['recall']:>9.3f}{s['f1']:>7.3f}")
    print("=" * 60)
    print(f"Root cause accuracy : {results['root_cause_accuracy']:.1%} ({results['faulty_traces']} faulty traces)")
    print(f"Clean false alarms  : {results['clean_false_alarms']:.1%} ({results['clean_traces']} clean traces)")

    ASSETS_DIR.mkdir(exist_ok=True)
    (ASSETS_DIR / "benchmark_results.json").write_text(json.dumps(results, indent=2))
    save_chart(results, ASSETS_DIR / "benchmark.png")


if __name__ == "__main__":
    main()
