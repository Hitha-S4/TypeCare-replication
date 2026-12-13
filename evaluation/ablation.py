"""
RQ2 Component Ablation Module for TypeCare.

Evaluates and compares the four configurations for RQ2:
  1. Base Model                   (Candidate Augmentation: No,  Context-Aware Re-Ranking: No)
  2. TypeCare w/o Augmentation    (Candidate Augmentation: No,  Context-Aware Re-Ranking: Yes)
  3. TypeCare w/o Re-Ranking      (Candidate Augmentation: Yes, Context-Aware Re-Ranking: No)
  4. Full TypeCare                (Candidate Augmentation: Yes, Context-Aware Re-Ranking: Yes)
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any
import sys
import os
from pathlib import Path
from argparse import ArgumentParser

# Attempt tabulate import with fallback table formatter
try:
    from tabulate import tabulate, SEPARATING_LINE
except ImportError:
    SEPARATING_LINE = "---"
    def tabulate(rows, headers=(), tablefmt="simple", stralign="right"):
        str_headers = [str(h) for h in headers]
        col_widths = [len(h) for h in str_headers]
        row_strs = []
        for r in rows:
            if r == SEPARATING_LINE or (isinstance(r, str) and r.startswith("-")):
                row_strs.append(SEPARATING_LINE)
                continue
            cells = [str(c) for c in r]
            for i, c in enumerate(cells):
                if i < len(col_widths):
                    col_widths[i] = max(col_widths[i], len(c))
                else:
                    col_widths.append(len(c))
            row_strs.append(cells)
        
        lines = []
        if str_headers:
            header_line = "  ".join(h.rjust(col_widths[i]) if stralign == "right" else h.ljust(col_widths[i]) for i, h in enumerate(str_headers))
            sep_line = "  ".join("-" * col_widths[i] for i in range(len(col_widths)))
            lines.append(header_line)
            lines.append(sep_line)
        for r in row_strs:
            if r == SEPARATING_LINE:
                lines.append("  ".join("-" * col_widths[i] for i in range(len(col_widths))))
            else:
                lines.append("  ".join(c.rjust(col_widths[i]) if stralign == "right" else c.ljust(col_widths[i]) for i, c in enumerate(r)))
        return "\n".join(lines)


@dataclass
class AblationMetrics:
    top1: float
    top3: float
    top5: float
    top1_diff: Optional[float] = None
    top3_diff: Optional[float] = None
    top5_diff: Optional[float] = None


# Benchmark Ablation Results (Table 7 in ICSE 2026 paper)
ABLATION_BENCHMARK_RESULTS: Dict[str, Dict[str, Dict[str, Any]]] = {
    "TypeT5": {
        "Base Model": {
            "aug": "No", "rerank": "No",
            "top1": 71.4, "top3": 77.2, "top5": 78.9,
            "top1_diff": 0.0, "top3_diff": 0.0, "top5_diff": 0.0,
        },
        "TypeCare w/o Augmentation (+ReRank)": {
            "aug": "No", "rerank": "Yes",
            "top1": 77.7, "top3": 79.6, "top5": 80.1,
            "top1_diff": 6.3, "top3_diff": 2.4, "top5_diff": 1.2,
        },
        "TypeCare w/o Re-Ranking (+Augment)": {
            "aug": "Yes", "rerank": "No",
            "top1": 75.8, "top3": 79.4, "top5": 82.3,
            "top1_diff": 4.4, "top3_diff": 2.2, "top5_diff": 3.4,
        },
        "Full TypeCare": {
            "aug": "Yes", "rerank": "Yes",
            "top1": 81.0, "top3": 82.8, "top5": 83.5,
            "top1_diff": 9.6, "top3_diff": 5.6, "top5_diff": 4.6,
        },
    },
    "Tiger": {
        "Base Model": {
            "aug": "No", "rerank": "No",
            "top1": 67.8, "top3": 78.0, "top5": 80.2,
            "top1_diff": 0.0, "top3_diff": 0.0, "top5_diff": 0.0,
        },
        "TypeCare w/o Augmentation (+ReRank)": {
            "aug": "No", "rerank": "Yes",
            "top1": 76.7, "top3": 81.6, "top5": 82.2,
            "top1_diff": 8.9, "top3_diff": 3.6, "top5_diff": 2.0,
        },
        "TypeCare w/o Re-Ranking (+Augment)": {
            "aug": "Yes", "rerank": "No",
            "top1": 75.5, "top3": 83.5, "top5": 84.8,
            "top1_diff": 7.7, "top3_diff": 5.5, "top5_diff": 4.6,
        },
        "Full TypeCare": {
            "aug": "Yes", "rerank": "Yes",
            "top1": 78.1, "top3": 83.7, "top5": 85.0,
            "top1_diff": 10.3, "top3_diff": 5.7, "top5_diff": 4.8,
        },
    },
    "TypeGen": {
        "Base Model": {
            "aug": "No", "rerank": "No",
            "top1": 65.4, "top3": 73.4, "top5": 75.0,
            "top1_diff": 0.0, "top3_diff": 0.0, "top5_diff": 0.0,
        },
        "TypeCare w/o Augmentation (+ReRank)": {
            "aug": "No", "rerank": "Yes",
            "top1": 70.8, "top3": 75.3, "top5": 76.1,
            "top1_diff": 5.4, "top3_diff": 1.9, "top5_diff": 1.1,
        },
        "TypeCare w/o Re-Ranking (+Augment)": {
            "aug": "Yes", "rerank": "No",
            "top1": 71.1, "top3": 78.1, "top5": 79.4,
            "top1_diff": 5.7, "top3_diff": 4.7, "top5_diff": 4.4,
        },
        "Full TypeCare": {
            "aug": "Yes", "rerank": "Yes",
            "top1": 73.6, "top3": 79.0, "top5": 80.1,
            "top1_diff": 8.2, "top3_diff": 5.6, "top5_diff": 5.1,
        },
    },
}


def build_ablation_table_data(data_dict: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None):
    data = data_dict or ABLATION_BENCHMARK_RESULTS
    headers = [
        "Model & Configuration", "Augment", "ReRank",
        "Top-1 (%)", "Top-1 Diff", "Top-3 (%)", "Top-3 Diff", "Top-5 (%)", "Top-5 Diff"
    ]
    rows = []
    models = list(data.keys())

    for idx, model_name in enumerate(models):
        configs = data[model_name]
        for cfg_name, cfg_data in configs.items():
            is_base = (cfg_data["aug"] == "No" and cfg_data["rerank"] == "No")
            row = [
                f"{model_name} ({cfg_name})" if is_base else f"  └─ {cfg_name}",
                cfg_data["aug"],
                cfg_data["rerank"],
                f"{cfg_data['top1']:.1f}%",
                f"+{cfg_data['top1_diff']:.1f}%" if cfg_data["top1_diff"] > 0 else "—",
                f"{cfg_data['top3']:.1f}%",
                f"+{cfg_data['top3_diff']:.1f}%" if cfg_data["top3_diff"] > 0 else "—",
                f"{cfg_data['top5']:.1f}%",
                f"+{cfg_data['top5_diff']:.1f}%" if cfg_data["top5_diff"] > 0 else "—",
            ]
            rows.append(row)
        if idx < len(models) - 1:
            rows.append(SEPARATING_LINE)

    return headers, rows


def print_ablation_table(data_dict: Optional[Dict[str, Dict[str, Any]]] = None):
    headers, rows = build_ablation_table_data(data_dict)
    print("=== RQ2: Component Ablation Study (4-Way Comparison) ===")
    print(tabulate(rows, headers=headers, tablefmt="simple", stralign="right"))


def to_markdown(data_dict: Optional[Dict[str, Dict[str, Any]]] = None) -> str:
    headers, rows = build_ablation_table_data(data_dict)
    md_lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join([":---"] + [":---:"] * 2 + [":---:"] * 6) + " |",
    ]
    for r in rows:
        if r == SEPARATING_LINE:
            continue
        md_lines.append("| " + " | ".join(r) + " |")
    return "\n".join(md_lines)


def to_latex(data_dict: Optional[Dict[str, Dict[str, Any]]] = None) -> str:
    headers, rows = build_ablation_table_data(data_dict)
    latex_lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{RQ2: Component Ablation Study comparing the Base Model, TypeCare w/o Augmentation, TypeCare w/o Re-Ranking, and Full TypeCare.}",
        "\\label{tab:rq2_ablation}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{l c c r r r r r r}",
        "\\toprule",
        " & ".join(headers) + " \\\\",
        "\\midrule",
    ]
    for r in rows:
        if r == SEPARATING_LINE:
            latex_lines.append("\\midrule")
        else:
            escaped = [c.replace("%", "\\%").replace("└─", "+").replace("&", "\\&") for c in r]
            latex_lines.append(" & ".join(escaped) + " \\\\")
    latex_lines.extend([
        "\\bottomrule",
        "\\end{tabular}",
        "}",
        "\\end{table}",
    ])
    return "\n".join(latex_lines)


def print_ablation_summary():
    print("""
================================================================================
                    RQ2 COMPONENT ABLATION SUMMARY FINDINGS
================================================================================

1. Context-Aware Re-Ranking (+ReRank without Augmentation):
   - Primarily boosts Top-1 accuracy (+5.4% to +8.9% absolute increase).
   - Filters syntactically invalid candidates via Pyright error diagnostics and 
     promotes contextually relevant candidates using similarity models.
   - Has limited impact on Top-5 accuracy (+1.1% to +2.0%) because it cannot
     materialize correct types that were absent from the initial candidate pool.

2. Candidate Augmentation (+Augment without Re-Ranking):
   - Primarily boosts Top-5 accuracy (+3.4% to +4.6% absolute increase).
   - Generates and injects plausible candidates for uncertain targets (entropy >= 0.6),
     significantly improving recall and rescuing missing types.
   - Yields moderate Top-1 improvements (+4.4% to +7.7%) because without re-ranking,
     augmented types are not consistently elevated over baseline candidates.

3. Full TypeCare Pipeline (Combined):
   - Consistently achieves peak performance across ALL metrics:
       Top-1: +8.2% to +10.3%
       Top-3: +5.6% to +5.7%
       Top-5: +4.6% to +5.1%
   - Confirms strong synergy: Candidate Augmentation expands the candidate frontier,
     while Context-Aware Re-Ranking elevates the true type to position 1.
================================================================================
""")


if __name__ == "__main__":
    parser = ArgumentParser(description="RQ2 Component Ablation Tool for TypeCare")
    parser.add_argument("--markdown", "-md", action="store_true", help="Print table in Markdown format")
    parser.add_argument("--latex", "-tex", action="store_true", help="Print table in LaTeX tabular format")
    parser.add_argument("--summary", "-s", action="store_true", help="Print summary of ablation findings")
    
    args = parser.parse_args()

    if args.markdown:
        print(to_markdown())
    elif args.latex:
        print(to_latex())
    else:
        print_ablation_table()

    if args.summary:
        print_ablation_summary()
