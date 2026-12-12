#!/usr/bin/env python3
"""Resumable, process-isolated TypeT5 analysis wrapper."""

from __future__ import annotations

import argparse
import json
import os
import pickle
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
BATCH_DIR = ROOT / "rq1-results" / "batches"
SKIP_FILE = ROOT / "rq1-results" / "skipped-problems.jsonl"
TIMEOUT_PER_PROBLEM = 30
MIN_TIMEOUT = 600


def batch_file(start: int, end: int) -> Path:
    return BATCH_DIR / f"typet5_{start:05d}_{end:05d}.pkl"


def load_analysis():
    from analysis.run import TypeT5Analysis

    return TypeT5Analysis()


def cmd_run(start: int, end: int) -> None:
    analysis = load_analysis()
    full = analysis.problem_list.get_problem_list()
    end = min(end, len(full))
    analysis.problem_list.problem_list = full[start:end]
    analysis.get_after_solutions()
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    target = batch_file(start, end)
    temporary = target.with_suffix(".tmp")
    with temporary.open("wb") as stream:
        pickle.dump(analysis.problem_list.problem_list, stream)
    os.replace(temporary, target)
    print(f"[batch] saved {start}-{end} ({end - start} problems)", flush=True)


def total_problems() -> int:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from analysis.run import TypeT5Analysis; "
            "print('TOTAL', len(TypeT5Analysis().problem_list.get_problem_list()))",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    for line in result.stdout.splitlines():
        if line.startswith("TOTAL "):
            return int(line.split()[1])
    raise RuntimeError(f"Unable to determine problem count:\n{result.stdout}{result.stderr}")


def run_subprocess(start: int, end: int) -> bool:
    timeout = max(MIN_TIMEOUT, TIMEOUT_PER_PROBLEM * (end - start))
    process = subprocess.Popen(
        [
            sys.executable,
            __file__,
            "run",
            "--start",
            str(start),
            "--end",
            str(end),
        ],
        cwd=ROOT,
        env=os.environ.copy(),
        start_new_session=True,
    )
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"[timeout] {start}-{end} exceeded {timeout}s", flush=True)
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    return batch_file(start, end).exists()


def record_skip(index: int) -> None:
    SKIP_FILE.parent.mkdir(parents=True, exist_ok=True)
    with SKIP_FILE.open("a") as stream:
        stream.write(json.dumps({"index": index}) + "\n")


def run_range(start: int, end: int) -> None:
    if batch_file(start, end).exists():
        print(f"[skip] {start}-{end}", flush=True)
        return
    print(f"[run] {start}-{end}", flush=True)
    if run_subprocess(start, end):
        return
    if end - start == 1:
        print(f"[give-up] problem {start}", flush=True)
        record_skip(start)
        return
    midpoint = start + (end - start) // 2
    print(f"[retry] {start}-{end} -> {start}-{midpoint}, {midpoint}-{end}", flush=True)
    run_range(start, midpoint)
    run_range(midpoint, end)


def cmd_orchestrate(batch: int) -> None:
    total = total_problems()
    print(f"[orchestrate] {total} problems, batch size {batch}", flush=True)
    for start in range(0, total, batch):
        run_range(start, min(start + batch, total))
    print("[orchestrate] all batches done", flush=True)


class ProblemUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str):
        if module == "__main__":
            module = "analysis.run"
        return super().find_class(module, name)


def collect_batches(total: int):
    skipped = set()
    if SKIP_FILE.exists():
        skipped = {
            json.loads(line)["index"]
            for line in SKIP_FILE.read_text().splitlines()
            if line.strip()
        }
    position = 0
    chosen = []
    for path in sorted(BATCH_DIR.glob("typet5_*.pkl")):
        _, start, end = path.stem.split("_")
        start, end = int(start), int(end)
        while position in skipped:
            position += 1
        if start == position:
            chosen.append((start, end, path))
            position = end
    while position in skipped:
        position += 1
    if position != total:
        raise RuntimeError(f"batches cover 0-{position}, expected 0-{total}")
    return chosen, skipped


def cmd_merge() -> None:
    from config import TYPET5_OUTPUT_PATH

    analysis = load_analysis()
    full = analysis.problem_list.get_problem_list()
    chosen, skipped = collect_batches(len(full))
    merged = []
    for start, end, path in chosen:
        with path.open("rb") as stream:
            problems = ProblemUnpickler(stream).load()
        if len(problems) != end - start:
            raise RuntimeError(f"{path} contains {len(problems)} problems")
        merged.extend(problems)
    if len(merged) + len(skipped) != len(full):
        raise RuntimeError("merged and skipped coverage does not match input")
    analysis.problem_list.problem_list = merged
    TYPET5_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TYPET5_OUTPUT_PATH.open("wb") as stream:
        pickle.dump(analysis, stream)
    print(f"[merge] {len(merged)} evaluated, {len(skipped)} skipped")


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run")
    run.add_argument("--start", type=int, required=True)
    run.add_argument("--end", type=int, required=True)
    orchestrate = subparsers.add_parser("orchestrate")
    orchestrate.add_argument("--batch", type=int, default=200)
    subparsers.add_parser("merge")
    args = parser.parse_args()
    if args.command == "run":
        cmd_run(args.start, args.end)
    elif args.command == "orchestrate":
        cmd_orchestrate(args.batch)
    else:
        cmd_merge()


if __name__ == "__main__":
    main()
