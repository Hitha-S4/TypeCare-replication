#!/usr/bin/env python3
"""Compare the fresh and author TypeT5 analysis pickles."""

from __future__ import annotations

import csv
import importlib
import json
import pickle
import random
import sys
from collections import Counter
from pathlib import Path

from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
importlib.import_module("analysis.run")

OUT = ROOT / "rq1-results"
OUR_PICKLE = ROOT / "output/typet5_result.pkl"
AUTHOR_PICKLE = OUT / "author-artifacts-backup/output/typet5_result.pkl"
TRANSFORM = ROOT / "prediction/TypeT5/transformed_result.json"


class CompatUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str):
        if module == "__main__":
            module = "analysis.run"
        return super().find_class(module, name)


def load(path: Path):
    with path.open("rb") as stream:
        return CompatUnpickler(stream).load()


def normalize_path(repo: str, path: str) -> str:
    path = path.replace("\\", "/")
    marker = f"/repos/test/{repo}/"
    if marker in path:
        return path.split(marker, 1)[1]
    return path.lstrip("/")


def key(problem) -> tuple[str, str, str]:
    return (
        problem.repo_name,
        normalize_path(problem.repo_name, problem.file_path),
        problem.target,
    )


def correctness(problem, after: bool, rank: int) -> bool:
    solutions = problem.after_solutions if after else problem.before_solutions
    if rank >= len(solutions):
        return False
    return solutions[rank] in problem.correct_num_list


def metric_counts(analysis):
    plist = analysis.problem_list
    return {
        "exact_before": plist.calc_before_top_k(),
        "exact_after": plist.calc_after_top_k(),
        "base_before": plist.calc_before_base_top_k(),
        "base_after": plist.calc_after_base_top_k(),
    }


def percent(value: int, denominator: int) -> float:
    return round(value / denominator * 100, 2) if denominator else 0.0


def main() -> None:
    ours = load(OUR_PICKLE)
    authors = load(AUTHOR_PICKLE)
    our_by_key = {key(p): p for p in ours.problem_list.problem_list}
    author_by_key = {key(p): p for p in authors.problem_list.problem_list}
    intersection_keys = sorted(set(our_by_key) & set(author_by_key))

    intersection_ours = [our_by_key[k] for k in intersection_keys]
    intersection_authors = [author_by_key[k] for k in intersection_keys]
    our_intersection = load(OUR_PICKLE)
    author_intersection = load(AUTHOR_PICKLE)
    our_intersection.problem_list.problem_list = intersection_ours
    author_intersection.problem_list.problem_list = intersection_authors

    summary = {
        "our_full_count": len(ours.problem_list.problem_list),
        "author_full_count": len(authors.problem_list.problem_list),
        "intersection_count": len(intersection_keys),
    }
    (OUT / "same-problem-comparison.txt").write_text(
        json.dumps(summary, indent=2) + "\n"
    )

    with (OUT / "same-problem-metrics.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["run", "metric", "top1", "top3", "top5", "denominator"])
        for label, analysis in (("ours", our_intersection), ("authors", author_intersection)):
            counts = metric_counts(analysis)
            for metric, values in counts.items():
                writer.writerow(
                    [
                        label,
                        metric,
                        *[values[i] for i in (0, 2, 4)],
                        len(intersection_keys),
                    ]
                )

    differing = [
        pkey
        for pkey in intersection_keys
        if our_by_key[pkey].correct_num_list
        != author_by_key[pkey].correct_num_list
    ]
    with (OUT / "correct-num-differences.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["repo_name", "file_path", "target", "ours", "authors"])
        for pkey in differing:
            writer.writerow([*pkey, our_by_key[pkey].correct_num_list, author_by_key[pkey].correct_num_list])

    transform_records = json.loads(TRANSFORM.read_text())
    transform_keys = {
        (r["repo_name"], normalize_path(r["repo_name"], r["file_path"]), r["target"])
        for r in transform_records
    }
    missing = sorted(set(author_by_key) - set(our_by_key))
    with (OUT / "author-only-diagnostics.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["repo_name", "file_path", "target", "reason", "detail"])
        for pkey in missing:
            repo, relative, target = pkey
            if pkey not in transform_keys:
                reason = "absent from current transformed_result.json"
                detail = ""
            else:
                reason = "present in transformed input but absent from fresh output"
                detail = "inspect TypeCare data-path resolution and info.json"
            writer.writerow([repo, relative, target, reason, detail])

    full = ours.problem_list.problem_list
    before = [correctness(p, False, 0) for p in full]
    after = [correctness(p, True, 0) for p in full]
    b = sum(x and not y for x, y in zip(before, after))
    c = sum(not x and y for x, y in zip(before, after))
    discordant = b + c
    p_value = (
        binomtest(min(b, c), discordant, 0.5).pvalue if discordant else 1.0
    )

    rng = random.Random(520)
    bootstrap_rows = []
    n = len(full)
    for _ in range(10000):
        sample = [rng.randrange(n) for _ in range(n)]
        before_acc = sum(before[i] for i in sample) / n
        after_acc = sum(after[i] for i in sample) / n
        bootstrap_rows.append((before_acc, after_acc, after_acc - before_acc))

    def ci(index):
        values = sorted(row[index] for row in bootstrap_rows)
        return values[250], values[9749]

    stats = {
        "n": n,
        "before_top1_count": sum(before),
        "after_top1_count": sum(after),
        "before_top1_percent": percent(sum(before), n),
        "after_top1_percent": percent(sum(after), n),
        "gain_percentage_points": percent(sum(after) - sum(before), n),
        "mcnemar_before_correct_after_wrong": b,
        "mcnemar_before_wrong_after_correct": c,
        "mcnemar_exact_p_value": p_value,
        "bootstrap_95_ci_before": [round(x * 100, 2) for x in ci(0)],
        "bootstrap_95_ci_after": [round(x * 100, 2) for x in ci(1)],
        "bootstrap_95_ci_gain_points": [round(x * 100, 2) for x in ci(2)],
    }
    (OUT / "full-run-statistics.json").write_text(json.dumps(stats, indent=2) + "\n")

    report = [
        f"Fresh full problems: {summary['our_full_count']}",
        f"Author full problems: {summary['author_full_count']}",
        f"Intersection: {summary['intersection_count']}",
        f"correct_num_list differences on intersection: {len(differing)}",
        f"Author-only problems: {len(missing)}",
        "",
        "McNemar Top-1:",
        f"before correct / after wrong: {b}",
        f"before wrong / after correct: {c}",
        f"two-sided exact p-value: {p_value:.6g}",
        "",
        "Full-run bootstrap 95% percentile CIs (percent):",
        f"before Top-1: {stats['bootstrap_95_ci_before']}",
        f"after Top-1: {stats['bootstrap_95_ci_after']}",
        f"gain in percentage points: {stats['bootstrap_95_ci_gain_points']}",
    ]
    (OUT / "same-problem-comparison.txt").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    print("Five correct_num_list examples:")
    for pkey in differing[:5]:
        print(pkey, our_by_key[pkey].correct_num_list, author_by_key[pkey].correct_num_list)


if __name__ == "__main__":
    main()
