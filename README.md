# CloudGuard

CSE4207 Cloud Computing With Big Data Applications — a near-real-time credit-card fraud
detection prototype, and a measurement study of what a managed streaming pipeline actually
costs once a classifier is embedded in it.

```
replay.py  →  Kinesis Data Stream  →  Lambda inference  →  DynamoDB  →  Streamlit dashboard
(held-out       1 shard, 24 h          python3.12,          results        local, read-only
 ULB test set)                         128 MB, batch 10        │
                                            │                  └─ failed batches → SQS
                                     JSON model, trained offline
```

**The stream replays held-out historical transactions, not live traffic.** Arrival timing is
produced by the replay tool. Results characterise this system under this configuration; they are
not production performance claims.

## Headline results

**Detection** (frozen model, held-out chronological test set, natural prevalence):
precision 94.23 %, recall 66.22 %, F1 0.778, average precision 0.747, ROC-AUC 0.982 —
49 of 74 frauds detected, 25 missed, 3 false alarms. See [reports/RESULTS.md](reports/RESULTS.md).

**System** (3,000 transactions per configuration, one run each):

| Measure | Value |
|---|---|
| Throughput ceiling | **23.5 records/s**, flat from 50 to 100 records/s offered |
| In-cloud latency at 10 records/s | p50 1.02 s, p95 1.27 s |
| Model inference | **0.038 ms** median — 0.09 % of per-record time |
| DynamoDB write | 39.7 ms median — **93 %** of per-record time |
| First write in a new execution environment | ~7.0 s (lazy boto3 import) |

The bottleneck is the handler's record-by-record write, not the model. Full analysis with
figures: [experiments/README.md](experiments/README.md) and
[reports/CloudGuard_Technical_Report.pdf](reports/CloudGuard_Technical_Report.pdf).

## Quick start

Python 3.12+ and `curl`. Run from the repository root.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_data.py      # download + verify SHA-256
python scripts/train.py              # split, train, select, export, parity-check
python -m unittest discover -s tests -v
python scripts/replay.py --limit 5   # local inference, no AWS
```

`models/model.json` is committed, so a quick inference check needs no dataset:

```bash
python -c 'import json; from cloudguard.inference import Predictor; print(Predictor().predict(json.load(open("models/example_transaction.json"))["features"]))'
```

`train.py` overwrites `models/model.json`, `models/example_transaction.json`,
`reports/metrics.json` and `reports/test_evaluation.png`. Record the current model SHA-256 first
and check `git diff` afterwards; floating-point differences between Python builds can change the
hash without changing any metric.

## Repository map

| Path | Contents |
|---|---|
| [cloudguard/inference.py](cloudguard/inference.py) | Scoring with the Python standard library only — no numpy, no scikit-learn |
| [cloudguard/lambda_handler.py](cloudguard/lambda_handler.py) | Kinesis handler: validation, inference, DynamoDB write, partial batch failures, stage timing |
| [scripts/download_data.py](scripts/download_data.py) | Fetch and verify the dataset |
| [scripts/train.py](scripts/train.py) | Deduplicate, split chronologically, train, select, export, parity-check |
| [scripts/replay.py](scripts/replay.py) | Producer: per-run unique IDs, `PutRecords` batching, retries, measured TPS |
| [scripts/package_lambda.py](scripts/package_lambda.py) | Build the 3.9 KB deployment ZIP |
| [scripts/verify_deployment.py](scripts/verify_deployment.py) | 20-transaction cloud smoke test |
| [scripts/collect_run.py](scripts/collect_run.py) | Join CloudWatch stage logs with the results table, emit percentiles |
| [scripts/check_score_range.py](scripts/check_score_range.py) | Confirm no score falls below the DynamoDB number minimum |
| [scripts/make_figures.py](scripts/make_figures.py) | Render the report figures from collected runs |
| [scripts/build_infrastructure.py](scripts/build_infrastructure.py) | Generate the CloudFormation template |
| [infra/](infra/README.md) | CloudFormation template — **written but never deployed** |
| [dashboard/](dashboard/README.md) | Read-only Streamlit view of the results table |
| [experiments/](experiments/README.md) | Experiment results, raw per-record timings, methodology |
| [reports/](reports/) | Metrics, cloud evidence, figures, technical report |
| [models/pretrained/](models/pretrained/README.md) | Licensed third-party reference models — archived only, never loaded |
| [tests/](tests/test_inference.py) | 9 tests: feature-order invariance, label-leakage rejection, partial batch failure, duplicate keys, storage failure, observability fields, cold-start flag, score clamping, write logging |

## Deploying

The measured system was created by hand in the AWS console (`us-east-2`) and updated with
`update-function-code`. `infra/cloudformation.json` provisions the same topology but has not been
deployed to a live account, so the configuration in `experiments/README.md` is read back from the
running resources rather than from the template.

```bash
python scripts/package_lambda.py
aws lambda update-function-code --function-name FUNCTION --zip-file fileb://dist/cloudguard-lambda.zip
python scripts/verify_deployment.py --stream STREAM --table TABLE --function FUNCTION
```

The function's execution role needs stream-scoped Kinesis read permissions, `dynamodb:PutItem` on
the results table, `sqs:SendMessage` on the failure queue, and CloudWatch Logs. Enable
**ReportBatchItemFailures** on the event source mapping and set a finite retry limit with an
on-failure destination; otherwise malformed records are retried until they expire. Keep every
resource in one region. See [infra/README.md](infra/README.md).

Kinesis is **not** in the AWS free tier: one provisioned shard bills continuously whether or not
traffic flows. Delete the stack when the demo is over.

## Running an experiment

```bash
python scripts/replay.py --csv data/processed/test.csv --stream STREAM --region us-east-2 \
       --limit 3000 --rate 10 --batch-size 10 --run-id e1-baseline-r1
python scripts/collect_run.py --run-id e1-baseline-r1 --label "E1 baseline"
python scripts/make_figures.py
```

`replay.py` writes producer counters to `experiments/runs/<run_id>/producer.json`.
`collect_run.py` joins them with the structured write logs and the results table and writes
`results.json` (percentiles, batch sizes, cold starts) and `stages.json` (per-record timings).
Every transaction ID is unique per run, so repeated runs never overwrite each other's evidence.

## Data and experimental boundaries

Original dataset: [ULB / Worldline](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud).
Download mirror: the CSV used by
[TensorFlow's imbalanced-data tutorial](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data).
Source and SHA-256 recorded in [reports/data_source.json](reports/data_source.json).

- `V1`–`V28` are already PCA-anonymised. They are used with `Amount`; `Time` only orders and
  splits the data; `Class` is the target and **never enters an inference payload**.
- Scaling is fitted on training data only. No SMOTE, no test-set balancing, no test-set threshold
  tuning, no model reselection after seeing test results.
- Scores are weighted-model outputs, **not calibrated probabilities**. The threshold of 0.999992
  reflects the score distribution, not 99.999 % confidence.
- A trivial always-legitimate classifier reaches 99.87 % accuracy on this set, which is why
  accuracy is not reported.
- `data/processed/test.csv` is the whole held-out test set at its natural prevalence.
  `data/processed/demo_curated.csv` is a **deliberately enriched** 100-row demo with 10 frauds —
  label it as curated and never use it to claim precision or prevalence.
- Only two days of anonymised historical data exist. Chronological evaluation is more realistic
  than random mixing but cannot establish production performance or robustness to drift.
- Raw data and generated replay CSVs are local only; the JSON model and one anonymised example
  transaction are versioned.

## External reference models

Two licensed third-party models (SMOTE + Random Forest, XGBoost) are archived in
[models/pretrained](models/pretrained/README.md) with pinned revisions, original licences and
SHA-256 verification. They have **not** been deserialised, evaluated, integrated or deployed, and
their upstream metrics are not our results.

## References

We independently implement standard scikit-learn baselines and retrain them on this project's own
split; no third-party trained pickle or joblib is loaded.

- [ULB practical fraud-detection handbook — baseline modelling](https://fraud-detection-handbook.github.io/fraud-detection-handbook/Chapter_3_GettingStarted/BaselineModeling.html) — methodological reference; its numbers use different data and splits.
- [TensorFlow: classification on imbalanced data](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data) — dataset mirror and separated validation/test methodology.
- [AWS Lambda with Kinesis](https://docs.aws.amazon.com/lambda/latest/dg/with-kinesis.html) and [batch failure reporting](https://docs.aws.amazon.com/lambda/latest/dg/services-kinesis-batchfailurereporting.html).
- [scikit-learn LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html) · [RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)

中文版：[README.zh-CN.md](README.zh-CN.md)
