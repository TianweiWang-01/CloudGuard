# Baseline training results

## Ready to use without retraining for each demo

The deployment artifact is `models/model.json`. It contains the model parameters, feature order, fitted scaler, and validation-selected classification threshold. Lambda inference uses the Python standard library and does not require sklearn.

We independently trained Logistic Regression and Random Forest using common baselines discussed in the ULB practical handbook. We did not download or reuse third-party model weights. Model selection used validation AP, rather than choosing the model with the highest test score.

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

## Suggested presentation wording

“We trained two established machine-learning baselines locally, selected the model and threshold using validation data, and evaluated the frozen model on a later chronological test set with its natural class distribution. The cloud system only loads the model for inference, and the transaction stream replays historical held-out data.”

The complete raw dataset, test CSV, and demo CSV with an intentionally increased fraud proportion remain local. They can be regenerated using the download and training scripts. The curated demo CSV must not be used to calculate formal evaluation metrics.

## Remaining work

Live AWS deployment, end-to-end latency measurement, and the dashboard remain to be completed. This repository includes a Kinesis producer, Lambda handler, and ZIP packaging utility. Passing local tests does not establish that the integration has been verified on AWS.
