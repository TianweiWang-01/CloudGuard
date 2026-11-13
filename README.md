# CloudGuard

CSE4207 Cloud Computing With Big Data Applications — credit-card fraud detection prototype.

**Architecture:** held-out ULB transaction replay → Kinesis Data Streams → Lambda inference → DynamoDB → dashboard (future work).

## What is included

- Download and validate the complete ULB dataset (284,807 rows, 492 frauds).
- Train two established baselines: weighted Logistic Regression and Random Forest.
- Remove exact duplicate rows, then split chronologically 60%/20%/20%, keeping equal timestamps together.
- Select the model by **validation average precision (AP)**; choose its threshold by validation F1. Evaluate the frozen model once on the held-out test set.
- Export `models/model.json` for dependency-free Python inference, with parity checks against sklearn.
- Replay held-out transactions locally or send them to Kinesis. Never include `Class` in inference payloads.
- Lambda handler with optional DynamoDB writes, stable transaction IDs, and partial batch failure responses.
- Deployment ZIP builder, local tests, metrics, and presentation-ready evaluation chart.

**Not yet deployed:** no AWS resources have been created by these scripts. Real Kinesis → Lambda → DynamoDB integration and a dashboard still need to be completed in your AWS account.

## Quick start

Use Python 3.13 and `curl` (macOS/Linux). Run from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_data.py
python scripts/train.py
python scripts/replay.py --limit 5
python -m unittest discover -s tests -v
python scripts/package_lambda.py
```

**Pretrained model included:** `models/model.json` is committed. You do not need to retrain for each demo. The download/train commands reproduce the experiment and generate local replay CSVs. For a quick inference check without downloading data:

```bash
python -c 'import json; from cloudguard.inference import Predictor; print(Predictor().predict(json.load(open("models/example_transaction.json"))["features"]))'
```

See [reports/metrics.json](reports/metrics.json) for actual results, splits, threshold, versions, and model checksum; [reports/test_evaluation.png](reports/test_evaluation.png) contains test PR and confusion-matrix plots. AP is the average-precision summary of the precision-recall curve, not accuracy or trapezoidal PR area.

## Data and experimental boundaries

Original: [ULB / Worldline dataset](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud).
Download mirror: the public CSV used by [TensorFlow's official tutorial](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data).
Source and SHA-256 are recorded in [reports/data_source.json](reports/data_source.json).

- `V1`–`V28` are already anonymized PCA features. We retain them and `Amount` as inputs. `Time` is used only to order/split transactions; `Class` is the target.
- LR scaling is fit on training data only. RF uses unscaled features. No SMOTE, test-set balancing, or test-set threshold tuning.
- Full raw data and generated replay CSVs are local-only (`.gitignore`), rather than committing a ~144 MiB CSV. The JSON model and one example public anonymized transaction are versioned.
- `data/processed/test.csv`: the whole held-out test set with its natural class prevalence.
- `data/processed/demo_curated.csv`: **curated** 100-row demo with up to 10 frauds. This is deliberately enriched for presentation; never use it to claim real-world precision or prevalence.
- Scores are model outputs, **not calibrated fraud probabilities**, especially with class weighting. The threshold maximizes validation F1 for this coursework example; it does not optimize financial cost.
- Only two days of anonymized historical data are available. Chronological evaluation is more realistic than random mixing, but cannot establish production performance or robustness to future drift.

## Kinesis / Lambda setup

For automated personal-account deployment, see [infra/README.md](infra/README.md). The generated CloudFormation template embeds the trained model and creates the stream, function, results table, execution role, logs, and failure destination.

Keep resources in the same region. Follow the [official Kinesis/Lambda tutorial](https://docs.aws.amazon.com/lambda/latest/dg/with-kinesis-example.html).

1. Create a Kinesis **Data Stream** and a DynamoDB table whose partition key is `transaction_id` (String).
2. Build `dist/cloudguard-lambda.zip` using `python scripts/package_lambda.py`.
3. Create a Python 3.13 Lambda and upload the ZIP. Handler: `cloudguard.lambda_handler.handler`. Start with 256 MB memory and 30 s timeout, then measure actual usage.
4. Give its execution role CloudWatch logging permissions, stream-scoped Kinesis read permissions, and `dynamodb:PutItem` for the specific results table. Use the official tutorial's read-policy template; avoid broad administrator permissions.
5. Set environment variable `TABLE_NAME` to the table name. If omitted, the handler only logs predictions, useful for the first connectivity test.
6. Add the Kinesis event source mapping. Start at `TRIM_HORIZON` for a new demo stream, batch size 10, and enable **ReportBatchItemFailures**. Set a finite retry limit (e.g. 3) and a failure destination before relying on the system; otherwise malformed records can be repeatedly retried. See [AWS partial batch documentation](https://docs.aws.amazon.com/lambda/latest/dg/services-kinesis-batchfailurereporting.html).
7. With your local AWS profile configured, send transactions:

```bash
python scripts/replay.py --stream YOUR_STREAM --region YOUR_REGION --limit 20 --rate 1
# Deliberately enriched demo, clearly label it as curated:
python scripts/replay.py --csv data/processed/demo_curated.csv --stream YOUR_STREAM --region YOUR_REGION --limit 100 --rate 1
```

The producer needs `kinesis:PutRecord` on that stream. Do not put AWS keys in this repository. Batch retries can redeliver successful records; repeated transaction IDs overwrite the same DynamoDB item. This avoids duplicate rows, but is not a claim of exactly-once execution. The stored completion timestamp can change on retry. If computing latency from `sent_at`, synchronize producer clocks and define how retries are handled.

Model inference uses only Python's standard library; Lambda's managed Python runtime supplies boto3 for DynamoDB. Training packages in `requirements.txt` are **not** needed in the Lambda ZIP. `models/model.joblib` is generated locally for sklearn inspection, while the portable JSON is the deployment artifact.

## External pretrained reference artifacts

Two licensed third-party models (SMOTE + Random Forest and XGBoost) are archived in [models/pretrained](models/pretrained/README.md), with pinned revisions, original licenses, and SHA-256 verification. Their upstream metrics are not our evaluation results. They have not been deserialized, integrated, or deployed, and the existing CloudGuard model remains the default.

## References

We independently implement standard sklearn baselines and retrain them on this project's own split; no third-party trained pickle/joblib is loaded.

- [ULB practical fraud-detection handbook: baseline models](https://fraud-detection-handbook.github.io/fraud-detection-handbook/Chapter_3_GettingStarted/BaselineModeling.html) — methodological reference for LR and tree baselines. Its reported numbers use different data/splits and are not our results.
- [TensorFlow: classification on imbalanced data](https://www.tensorflow.org/tutorials/structured_data/imbalanced_data) — dataset mirror, separated validation/test sets, and imbalanced evaluation. We use sklearn rather than its neural-network implementation.
- [scikit-learn LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html)
- [scikit-learn RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)

For the presentation: explain that streaming is **replay of held-out historical data**, show test precision/recall/AP, and separately measure actual cloud latency. Do not describe a planned dashboard or untested cloud deployment as completed.
