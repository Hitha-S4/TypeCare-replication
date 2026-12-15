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


OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output"

# Tool name -> prefix of its result files in output/
TOOLS = {"TypeT5": "typet5", "Tiger": "tiger", "TypeGen": "typegen"}

# (row label, result file suffix, augmentation, re-ranking)
CONFIGS = [
    ("Base Model", "base", "No", "No"),
    ("TypeCare w/o Augmentation (+ReRank)", "no_augment", "No", "Yes"),
    ("TypeCare w/o Re-Ranking (+Augment)", "no_rerank", "Yes", "No"),
    ("Full TypeCare", "full", "Yes", "Yes"),
]

# A result is only compared with our base run if their "before" scores agree this closely.
BASELINE_TOLERANCE = 0.5


def _read_scores(path, tool):
    """Return (before, after), each [top1, top3, top5] in percent, from a result pickle."""
    import gc
    import pickle

    # The pickles were written by `python -m analysis.run`, so their classes live in __main__.
    import analysis.run as run_module
    main_module = sys.modules["__main__"]
    for name in dir(run_module):
        if name[0].isupper() and not hasattr(main_module, name):
            setattr(main_module, name, getattr(run_module, name))

    with open(path, "rb") as f:
        analysis = pickle.load(f)

    # TypeT5 is scored per individual type; Tiger and TypeGen use their own top-k.
    if tool == "typet5":
        values = analysis.return_arg_ret_top_k()["Exact"]["Total"]
    else:
        values = analysis.return_top_k()

    scores = tuple([float(values[i][k]) for k in (0, 2, 4)] for i in (1, 3))
    del analysis
    gc.collect()
    return scores


def load_ablation_results() -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Compute the RQ2 table from output/<tool>_<config>_result.pkl."""
    import filecmp

    results = {}
    for model_name, tool in TOOLS.items():
        base_scores = None
        results[model_name] = {}
        for label, suffix, aug, rerank in CONFIGS:
            entry = {"aug": aug, "rerank": rerank, "status": "not run"}
            results[model_name][label] = entry

            path = OUTPUT_DIR / f"{tool}_{suffix}_result.pkl"
            if not path.exists():
                continue

            before, after = _read_scores(path, tool)
            if suffix == "base":
                base_scores = after

            # An exact copy of <tool>_result.pkl is the released file, not a separate run.
            released = OUTPUT_DIR / f"{tool}_result.pkl"
            copied = (suffix == "full" and released.exists()
                      and filecmp.cmp(path, released, shallow=False))

            comparable = base_scores is not None and all(
                abs(x - y) <= BASELINE_TOLERANCE for x, y in zip(before, base_scores))
            if copied and not comparable:
                entry["status"] = "not run"
                continue

            entry["status"] = "released" if copied else "ours"
            for i, k in enumerate(("top1", "top3", "top5")):
                entry[k] = after[i]
                entry[f"{k}_diff"] = after[i] - base_scores[i] if comparable else None
    return results


def build_ablation_table_data(data_dict: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None):
    data = data_dict or load_ablation_results()
    headers = [
        "Model & Configuration", "Augment", "ReRank",
        "Top-1 (%)", "Top-1 Diff", "Top-3 (%)", "Top-3 Diff", "Top-5 (%)", "Top-5 Diff"
    ]
    rows = []
    models = list(data.keys())

    for idx, model_name in enumerate(models):
        for cfg_name, cfg in data[model_name].items():
            is_base = (cfg["aug"] == "No" and cfg["rerank"] == "No")
            label = f"{model_name} ({cfg_name})" if is_base else f"  └─ {cfg_name}"
            if cfg["status"] == "released":
                label += " *"
            row = [label, cfg["aug"], cfg["rerank"]]
            for k in ("top1", "top3", "top5"):
                if cfg["status"] == "not run":
                    row += ["not run", "—"]
                    continue
                diff = cfg[f"{k}_diff"]
                row.append(f"{cfg[k]:.1f}%")
                row.append("—" if is_base or diff is None else f"{diff:+.1f}")
            rows.append(row)
        if idx < len(models) - 1:
            rows.append(SEPARATING_LINE)

    return headers, rows


FOOTNOTE = "Diffs are percentage points over our base run. * = released result file, not our run."


def print_ablation_table(data_dict: Optional[Dict[str, Dict[str, Any]]] = None):
    headers, rows = build_ablation_table_data(data_dict)
    print("=== RQ2: Component Ablation Study (4-Way Comparison) ===")
    print(tabulate(rows, headers=headers, tablefmt="simple", stralign="right"))
    print(FOOTNOTE)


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
    md_lines += ["", FOOTNOTE.replace("*", "\\*")]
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


def print_ablation_summary(data_dict: Optional[Dict[str, Dict[str, Any]]] = None):
    data = data_dict or load_ablation_results()
    print("\n=== RQ2 Top-1 change over our base run (percentage points) ===")
    for model_name, configs in data.items():
        parts = []
        for cfg_name, cfg in configs.items():
            if cfg_name == "Base Model":
                continue
            diff = cfg.get("top1_diff")
            parts.append(f"{cfg_name}: {'not run' if diff is None else f'{diff:+.1f}'}")
        print(f"{model_name}: " + "; ".join(parts))


if __name__ == "__main__":
    parser = ArgumentParser(description="RQ2 Component Ablation Tool for TypeCare")
    parser.add_argument("--markdown", "-md", action="store_true", help="Print table in Markdown format")
    parser.add_argument("--latex", "-tex", action="store_true", help="Print table in LaTeX tabular format")
    parser.add_argument("--summary", "-s", action="store_true", help="Print summary of ablation findings")
    
    args = parser.parse_args()

    results = load_ablation_results()
    if args.markdown:
        print(to_markdown(results))
    elif args.latex:
        print(to_latex(results))
    else:
        print_ablation_table(results)

    if args.summary:
        print_ablation_summary(results)
