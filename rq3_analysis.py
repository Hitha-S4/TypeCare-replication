import pickle
import builtins
from collections import defaultdict
from tabulate import tabulate
from analysis.run import TigerAnalysis, TypeGenAnalysis, TypeT5Analysis

BUILTINS = set(dir(builtins)) | {"None", "Any", "object", "NoReturn"}
GENERICS = {
    "List", "Dict", "Set", "Tuple", "Optional", "Union", "Callable",
    "Sequence", "Iterable", "Mapping", "Generator", "Type", "FrozenSet",
    "Deque", "DefaultDict", "OrderedDict", "Counter", "Iterator", "AsyncIterator",
    "Coroutine", "Awaitable", "Literal", "Annotated", "Final", "ClassVar",
    "list", "dict", "set", "tuple", "type"
}

def classify_type_str(type_str: str) -> str:
    clean = str(type_str).strip()
    if "[" in clean:
        return "Parameterized"
    head = clean.split(".")[-1]
    if head in GENERICS or clean.split(".")[0] in GENERICS:
        return "Parameterized"
    if clean in BUILTINS or head in BUILTINS:
        return "Elementary"
    return "User-Defined"

def get_problem_category(problem, force_infer=False) -> str:
    if not force_infer and getattr(problem, "cat", None) is not None:
        if problem.cat == "builtins":
            return "Elementary" if problem.generic is False else "Parameterized"
        return "User-Defined"
    if len(problem.expects) > 0:
        return classify_type_str(problem.expects[0])
    return "Elementary"

def analyze_model(name, pkl_path, force_infer=False):
    with open(pkl_path, "rb") as f:
        analysis_obj = pickle.load(f)
    problems = analysis_obj.problem_list.problem_list

    buckets = defaultdict(list)
    for p in problems:
        cat = get_problem_category(p, force_infer=force_infer)
        buckets[cat].append(p)

    print(f"\n==================== {name} (Total={len(problems)}) ====================")
    rows = []
    for cat in ["Elementary", "Parameterized", "User-Defined"]:
        plist = buckets[cat]
        n = len(plist)
        if n == 0:
            continue

        b_t1 = b_t3 = b_t5 = 0
        a_t1 = a_t3 = a_t5 = 0
        oracle_in_pool = 0
        wins = regressions = 0
        arg_n = ret_n = arg_a_t1 = ret_a_t1 = arg_b_t1 = ret_b_t1 = 0

        for p in plist:
            correct_set = set(p.correct_num_list)
            if len(correct_set) > 0:
                oracle_in_pool += 1

            b_sols = p.before_solutions
            a_sols = p.after_solutions

            b_hit_1 = len(b_sols) > 0 and b_sols[0] in correct_set
            b_hit_3 = any(x in correct_set for x in b_sols[:3])
            b_hit_5 = any(x in correct_set for x in b_sols[:5])

            a_hit_1 = len(a_sols) > 0 and a_sols[0] in correct_set
            a_hit_3 = any(x in correct_set for x in a_sols[:3])
            a_hit_5 = any(x in correct_set for x in a_sols[:5])

            b_t1 += int(b_hit_1); b_t3 += int(b_hit_3); b_t5 += int(b_hit_5)
            a_t1 += int(a_hit_1); a_t3 += int(a_hit_3); a_t5 += int(a_hit_5)

            if not b_hit_1 and a_hit_1:
                wins += 1
            elif b_hit_1 and not a_hit_1:
                regressions += 1

            is_ret = "__RET__" in p.params
            if is_ret:
                ret_n += 1
                ret_b_t1 += int(b_hit_1)
                ret_a_t1 += int(a_hit_1)
            else:
                arg_n += 1
                arg_b_t1 += int(b_hit_1)
                arg_a_t1 += int(a_hit_1)

        b1_p = b_t1 / n * 100
        a1_p = a_t1 / n * 100
        rel_gain = ((a1_p - b1_p) / b1_p * 100) if b1_p > 0 else 0.0
        oracle_p = oracle_in_pool / n * 100

        rows.append([
            cat, n,
            f"{b1_p:.1f}%", f"{a1_p:.1f}%", f"{a1_p - b1_p:+.1f} pp ({rel_gain:+.1f}%)",
            f"{b_t5/n*100:.1f}% -> {a_t5/n*100:.1f}%",
            f"{oracle_p:.1f}%",
            f"+{wins} / -{regressions} (Net {wins - regressions:+d})",
            f"{arg_b_t1/max(arg_n,1)*100:.1f}%->{arg_a_t1/max(arg_n,1)*100:.1f}% (n={arg_n})",
            f"{ret_b_t1/max(ret_n,1)*100:.1f}%->{ret_a_t1/max(ret_n,1)*100:.1f}% (n={ret_n})"
        ])

    headers = [
        "Category", "N", "Base T1", "TypeCare T1", "T1 Gain (Abs / Rel)",
        "Top-5 (Before->After)", "Pool Oracle %", "Wins / Regressions",
        "Arg T1", "Ret T1"
    ]
    print(tabulate(rows, headers=headers, tablefmt="grid"))

    print(f"\n--- Sample Qualitative Cases for {name} ---")
    for cat in ["Elementary", "Parameterized", "User-Defined"]:
        win_samples, reg_samples = [], []
        for p in buckets[cat]:
            correct_set = set(p.correct_num_list)
            b_sols, a_sols = p.before_solutions, p.after_solutions
            if not b_sols or not a_sols:
                continue
            b_hit = b_sols[0] in correct_set
            a_hit = a_sols[0] in correct_set
            b_pred = p.preds[b_sols[0]] if b_sols[0] < len(p.preds) else "?"
            a_pred = p.preds[a_sols[0]] if a_sols[0] < len(p.preds) else "?"
            if not b_hit and a_hit and len(win_samples) < 3:
                win_samples.append((p.repo_name, p.target, p.params, p.expects, b_pred, a_pred))
            elif b_hit and not a_hit and len(reg_samples) < 2:
                reg_samples.append((p.repo_name, p.target, p.params, p.expects, b_pred, a_pred))
        print(f"\n[{cat}] WINS (Base wrong -> TypeCare right):")
        for s in win_samples:
            print(f"  Repo={s[0]} | Func={s[1]} | Param={s[2]} | True={s[3]} | Base={s[4]} -> TypeCare={s[5]}")
        print(f"[{cat}] REGRESSIONS (Base right -> TypeCare wrong):")
        for s in reg_samples:
            print(f"  Repo={s[0]} | Func={s[1]} | Param={s[2]} | True={s[3]} | Base={s[4]} -> TypeCare={s[5]}")

if __name__ == "__main__":
    analyze_model("Tiger (ManyTypes4Py)", "output/tiger_result.pkl", force_infer=False)
    analyze_model("TypeGen (ManyTypes4Py)", "output/typegen_result.pkl", force_infer=False)
    analyze_model("TypeT5 (BetterTypes4Py - RQ3 Extension)", "output/typet5_result.pkl", force_infer=True)
