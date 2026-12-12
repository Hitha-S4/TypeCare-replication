# RQ1 TypeT5 Replication Package

This document describes how to reproduce the TypeT5 RQ1 results recorded in
`rq1-results/`. It documents the executed scope, required external artifacts, commands,
and generated outputs. Large datasets, model files, and pickle results are not committed;
the instructions below obtain the required inputs.

## Scope and reported result

This replication reruns TypeCare's TypeT5 preprocessing and analysis using the released
TypeT5 predictions and authors' trained similarity models. The baseline TypeT5 model and
TypeCare similarity models were not retrained. Retraining was attempted but blocked by
defects in the released training scripts and the container's shared-memory limit; see
[`RQ1_RETRAINING_REPORT.md`](./RQ1_RETRAINING_REPORT.md).

The fresh run evaluated 6,585 functions with no skipped batch problems. The reported
whole-function exact Top-1 result was 60.1% before reranking and 75.5% after reranking.
The per-type Top-1 result was 72.2% before and 81.8% after. These are different metrics:
whole-function scoring requires the entire signature to be correct, while per-type
scoring counts parameter and return types independently.

For comparison against the authors' output, the results were matched on
`(repo_name, file_path, target)`. There were 6,067 shared functions. On this shared
subset, authors' and fresh-run whole-function exact Top-1 results were 62.75% to 78.26%
and 62.75% to 78.24%, respectively. The current transformed prediction input did not
contain 1,226 functions present in the authors' result; the complete diagnostic is in
`rq1-results/author-only-diagnostics.csv`.

The full-run Top-1 McNemar test had 63 regressions and 1,075 improvements, with exact
two-sided `p = 1.7197e-238`. A 10,000-resample percentile bootstrap gave a 95% confidence
interval of 14.46 to 16.29 percentage points for the whole-function Top-1 gain.

## Prerequisites and input artifacts

Use the repository's Docker environment, particularly on Apple Silicon. Download and
extract the official precomputed release and benchmark dataset; neither is included in
this repository:

```bash
wget https://github.com/kupl/TypeCare/releases/download/v1.0.2/pre_computed.tar.zst
tar -I 'zstd -T8' -xvf pre_computed.tar.zst
hf download --repo-type dataset marinelay/TypeCare-Datasets --local-dir .
tar -I 'zstd -T8' -xvf BetterTypes4Py.tar.zst
```

Required inputs include:

- `prediction/TypeT5/transformed_result.json`
- `prediction/typesim_model/*.pkl` (the four released similarity-model files)
- `BetterTypes4Py/repos/test/`
- the authors' `output/typet5_result.pkl`, used only for the same-problem comparison

Preserve the authors' result before generating the fresh output:

```bash
mkdir -p rq1-results/author-artifacts-backup/output
cp output/typet5_result.pkl rq1-results/author-artifacts-backup/output/
```

Build the image and start a container with the checkout mounted so generated output
persists on the host:

```bash
docker build --platform=linux/amd64 -t typecare-rq1 .
docker run -it --rm --platform=linux/amd64 \
  -v "$PWD:/home/TypeCare" -w /home/TypeCare \
  typecare-rq1 bash
```

The commands below are run inside the container from `/home/TypeCare`. Install any
repository prerequisites missing from the image, including `libcst==0.4.2` and Pyright.
The recorded environment was Python 3.11.13 and Pyright 1.1.414; see
`rq1-results/environment.txt`.

## Reproduce the fresh TypeT5 run

Run Pyright preprocessing and the resumable, process-isolated TypeCare analysis:

```bash
export PYRIGHT_PYTHON_FORCE_VERSION=1.1.414
export MALLOC_ARENA_MAX=1
export PYTHONMALLOC=malloc

python -m pre_analysis.run --tool=typet5 \
  2>&1 | tee rq1-results/fresh-typet5-pre-analysis.log

python rq1-results/rq1_batch_analysis.py orchestrate --batch 200 \
  2>&1 | tee rq1-results/rq1-orchestrate.log
python rq1-results/rq1_batch_analysis.py merge \
  2>&1 | tee rq1-results/fresh-typet5-merge.log

python -c "from analysis.run import evaluate_typet5; evaluate_typet5()" \
  2>&1 | tee rq1-results/fresh-typet5-tables.txt
```

The wrapper saves each completed batch under `rq1-results/batches/`, resumes saved
batches, and recursively splits a failed batch. It writes the merged fresh result to
`output/typet5_result.pkl`. Keep the batch files and logs locally if a run must be
resumed; they are generated artifacts and are intentionally not committed.

## Reproduce comparisons and statistics

After both the fresh output and the preserved author output exist, run:

```bash
python rq1-results/compare_typet5_runs.py
```

This writes or refreshes:

- `rq1-results/same-problem-metrics.csv`
- `rq1-results/author-only-diagnostics.csv`
- `rq1-results/correct-num-differences.csv`
- `rq1-results/full-run-statistics.json`
- `rq1-results/same-problem-comparison.txt`

The bootstrap samples problems with replacement, uses a fixed random seed of 520, and
calculates percentile intervals from 10,000 resamples. McNemar's exact two-sided test is
calculated from the discordant paired Top-1 outcomes. Pickle inputs are loaded from
trusted artifacts produced by this project and its official release.

## Committed evidence

The compact result tables, same-problem metrics, coverage diagnostics, per-problem
correctness differences, environment record, and analysis scripts are committed under
`rq1-results/`. Large source datasets, author model files, per-batch pickles, transformed
prediction dumps, and merged result pickles are not committed; obtain the source artifacts
using the commands above and regenerate the results.
