# RQ1 Retraining Attempt Report

## Scope and decision

Retraining TypeCare's similarity models is supplementary for RQ1. The primary replication
uses the authors' trained similarity models, then independently reruns Pyright pre-analysis
and TypeCare analysis. The primary results do not depend on successful execution of the
training scripts.

The baseline TypeT5, Tiger, and TypeGen prediction files are also used as supplied. The
baseline models themselves are not retrained because they are inputs to TypeCare rather
than the system under replication.

## Author artifacts used for primary RQ1

The supplied model files were backed up before any attempted retraining. After the failed
training attempts, the following verified author models were restored to
`prediction/typesim_model/`:

- `random_forest_model.pkl`
- `ret_random_forest_model.pkl`
- `many_random_forest_model.pkl`
- `many_ret_random_forest_model.pkl`

Each restored pickle was loaded successfully with Python's `pickle` module.

## Attempts and blockers

### 1. Initial BetterTypes training attempt: parquet dependency mismatch

The first `train_model.train` attempt processed all 532 BetterTypes training projects but
failed when writing parquet data because the environment's installed PyArrow could not load
with the repository-pinned NumPy:

- NumPy: `1.26.4`
- PyArrow initially installed: `26.0.1`
- Failure: PyArrow required NumPy 2 or newer

PyArrow `16.1.0` was installed and NumPy `1.26.4` was restored. Pandas parquet-engine
loading, SciPy, and scikit-learn were then verified successfully.

### 2. Released `train.py`: empty training data

The next attempt completed training-data generation but failed during Random Forest fitting:

```text
ValueError: Found array with 0 sample(s) (shape=(0, 26))
```

Both `train_data.parquet` and `ret_train_data.parquet` contained zero rows.

Code inspection identified defects in the released BetterTypes script:

1. The script created `arg_oracle_datas` but did not convert it into argument feature rows.
2. The script passed repository-rooted file paths into context extractors that expect paths
   relative to the project root.
3. Small-list sampling could produce zero samples when the calculated fraction was below one.
4. The released script contained path/output defects:
   - string division for `BetterTypes4Py / repos / test`;
   - test parquet written to the current directory but read from `data/train`;
   - models written to the current directory but loaded from `prediction/typesim_model`.

### 3. Diagnostic patches and verification

The missing argument loop and relative-path issue were patched temporarily to diagnose the
failure. A representative BetterTypes project then generated:

- 1,346,703 argument feature rows
- 20,672 return feature rows

This confirmed that the source repositories and context analyzer contain usable training
data, and that the released script's data-construction path is defective.

### 4. Multiprocessing resource failure

A full corrected run then failed while multiprocessing workers returned large feature lists:

```text
BrokenPipeError: [Errno 32] Broken pipe
```

The container's `/dev/shm` was only 64 MB. Disk space was sufficient, so this was an IPC
shared-memory limitation rather than a storage limitation.

### 5. Sequential fallback was impractical

Feature generation was switched to sequential execution to avoid the IPC failure. The run
was stopped after reaching approximately 153 of 532 projects in nearly two hours, with no
fresh model produced. Continuing would have required several additional hours and would
not have improved the required primary RQ1 result.

## Patches and environment adaptations

The attempts involved the following changes or adaptations:

- corrected `Path` construction for the BetterTypes test repository;
- corrected test parquet output location;
- corrected similarity-model output location;
- capped Random Forest workers to available CPUs;
- restored the missing argument feature-generation loop for diagnosis;
- passed project-relative paths to context extraction;
- installed a NumPy-compatible PyArrow version;
- attempted sequential feature generation after the Docker IPC failure.

These are documented as replication-artifact defects or environment adaptations. They are
not used to claim that a freshly retrained model reproduces the authors' model.

## Conclusion

The released BetterTypes training script could not regenerate training data and a fresh
BetterTypes similarity model was not produced within the available execution environment.
The primary RQ1 results therefore use the authors' trained similarity model.

This does not invalidate RQ1. The required replication target is TypeCare's reported
post-processing improvement. The required independent work is to rerun Pyright pre-analysis
and TypeCare analysis, compare the resulting metrics with the paper and supplied outputs,
and report this retraining limitation under deviations and threats to validity.

## Evidence files

The detailed logs are stored under the persistent `rq1-results` directory, including:

- `train-bettertypes.log`
- `train-bettertypes-rerun.log`
- `train-bettertypes-final.log`
- `train-bettertypes-corrected.log`
- `train-bettertypes-sequential.log`
- `install-pyarrow-compatible.log`
- `restore-numpy-pyarrow.log`
