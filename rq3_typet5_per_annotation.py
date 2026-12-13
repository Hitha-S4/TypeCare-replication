import pickle
from collections import defaultdict
from tabulate import tabulate
from analysis.run import TypeT5Analysis
from typet5.type_check import parse_type_str
from rq3_analysis import classify_type_str

with open("output/typet5_result.pkl", "rb") as f:
    t5 = pickle.load(f)

stats = defaultdict(lambda: {"n": 0, "b1": 0, "b3": 0, "b5": 0, "a1": 0, "a3": 0, "a5": 0, "oracle": 0, "wins": 0, "regs": 0})

for p in t5.problem_list.problem_list:
    b_preds = [p.preds[i] for i in p.before_solutions if i < len(p.preds)]
    a_preds = [p.preds[i] for i in p.after_solutions if i < len(p.preds)]

    for idx, exp in enumerate(p.expects):
        cat = classify_type_str(exp)
        s = stats[cat]
        s["n"] += 1
        exp_norm = str(parse_type_str(exp).normalized())

        def hits(pred_list, k):
            for cand in pred_list[:k]:
                if cand and idx < len(cand) and cand[idx] is not None:
                    try:
                        if str(parse_type_str(cand[idx]).normalized()) == exp_norm:
                            return True
                    except Exception:
                        if str(cand[idx]).strip() == str(exp).strip():
                            return True
            return False

        b1, b3, b5 = hits(b_preds, 1), hits(b_preds, 3), hits(b_preds, 5)
        a1, a3, a5 = hits(a_preds, 1), hits(a_preds, 3), hits(a_preds, 5)
        in_pool = any(
            cand and idx < len(cand) and cand[idx] is not None and str(cand[idx]).strip() == str(exp).strip()
            for cand in p.preds
        )

        s["b1"] += int(b1); s["b3"] += int(b3); s["b5"] += int(b5)
        s["a1"] += int(a1); s["a3"] += int(a3); s["a5"] += int(a5)
        s["oracle"] += int(in_pool or a5 or b5)
        if not b1 and a1: s["wins"] += 1
        if b1 and not a1: s["regs"] += 1

rows = []
for cat in ["Elementary", "Parameterized", "User-Defined"]:
    s = stats[cat]
    n = s["n"]
    b1p, a1p = s["b1"]/n*100, s["a1"]/n*100
    rel = (a1p - b1p)/b1p*100
    rows.append([
        cat, n, f"{b1p:.1f}%", f"{a1p:.1f}%", f"{a1p-b1p:+.1f} pp ({rel:+.1f}%)",
        f"{s['b3']/n*100:.1f}%->{s['a3']/n*100:.1f}%",
        f"{s['b5']/n*100:.1f}%->{s['a5']/n*100:.1f}%",
        f"+{s['wins']} / -{s['regs']}"
    ])

print("\n=== TypeT5 (BetterTypes4Py) — Individual Annotation Level Breakdown ===")
print(tabulate(rows, headers=["Category", "Annotations (N)", "Base T1", "TypeCare T1", "T1 Gain", "Top-3", "Top-5", "Wins/Regs"], tablefmt="grid"))
