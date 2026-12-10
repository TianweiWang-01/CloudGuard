# Baseline training results

[Project overview](../README.md) · [Report index](README.md) · [System experiments](../experiments/README.md)

## Model selection

The deployment artifact is `models/model.json`. It contains the model parameters, feature order, fitted scaler, and validation-selected classification threshold. Lambda inference uses the Python standard library and does not require sklearn.

We independently trained Logistic Regression and Random Forest using common baselines discussed in the ULB practical handbook. Neither candidate uses third-party model weights. The separately archived reference artifacts are unused by training and inference. Model selection used validation AP, rather than choosing the model with the highest test score.

| Model | Validation AP | Validation precision | Validation recall | Validation F1 |
|---|---:|---:|---:|---:|
| Logistic Regression (selected) | 0.7727 | 93.02% | 70.18% | 0.8000 |
| Random Forest | 0.7615 | 95.56% | 75.44% | 0.8431 |

The selection criterion was AP. Although Random Forest achieved higher F1 at its validation-selected threshold, LR was selected for this experiment. Do not change the selection criterion after inspecting test results.

## Held-out chronological test set

The original dataset contains 284,807 rows. We removed 1,081 exact duplicate rows to prevent identical records from appearing in different splits. Transactions were sorted by Time, with equal timestamps at split boundaries kept in the same split.

| Split | Transactions | Frauds |
|---|---:|---:|
| Training | 170,235 | 342 |
| Validation | 56,745 | 57 |
| Test | 56,746 | 74 |

Final model test results:

- Precision: 94.23%
- Recall: 66.22%
- F1: 0.7778
- Average precision (AP): 0.7466
- ROC-AUC: 0.9819
- Detected 49 of 74 frauds, missed 25 frauds, and falsely flagged 3 legitimate transactions.

This coursework baseline produces few false alarms but still misses a substantial number of frauds. It does not detect every fraud, and model scores should not be interpreted as calibrated fraud probabilities. The threshold selected by validation F1 is approximately 0.999991708. This high threshold reflects the weighted model and its score distribution; it is not a 99.999% confidence guarantee.

See [test_evaluation.png](test_evaluation.png) for the chart and [metrics.json](metrics.json) for complete results and environment details.

## Data scope

The cloud system loads the frozen model for inference and replays historical held-out transactions.
Formal detection metrics come from the full chronological test split with its natural class distribution.

The complete raw dataset, test CSV, and demo CSV with an intentionally increased fraud proportion remain local. They can be regenerated using the download and training scripts. The curated demo CSV must not be used to calculate formal evaluation metrics.

## Cloud verification and system results

The manually deployed Kinesis → Lambda → DynamoDB pipeline passed a 20-transaction curated
smoke test; the evidence is in [cloud_smoke.json](cloud_smoke.json). Failure isolation and the
SQS destination were also verified; see [failure_handling.json](failure_handling.json).
The read-only [dashboard](../dashboard/README.md) is implemented, and the measured throughput
and latency results are documented in [experiments/README.md](../experiments/README.md).

These system checks are separate from the held-out detection evaluation above. The
CloudFormation template has not been deployed, and the system experiments have one run per
configuration; those limitations remain.
