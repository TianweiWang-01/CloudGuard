# External pretrained reference models

These are third-party educational models trained on the ULB credit-card dataset. Their weights were downloaded, not trained by CloudGuard. They do not replace `../model.json`, and they are not bundled in the Lambda deployment.

| Artifact | Upstream-reported test AP / PR-AUC | Precision | Recall | F1 | Upstream split |
|---|---:|---:|---:|---:|---|
| [SMOTE + Random Forest](https://huggingface.co/shalev396/credit-card-fraud) | 0.801642 | 0.9200 | 0.726316 | 0.811765 | Stratified 60/20/20 after duplicate removal |
| [XGBoost](https://huggingface.co/careerbytecode/mlops-ref-finance-fraud) | 0.804963 | 0.8750 | 0.746667 | 0.805755 | Chronological; latest 20% as test |

**These figures are upstream claims, not independently reproduced CloudGuard results.** Different preprocessing, split membership, duplicate policies, and thresholds make the rows unsuitable for direct model ranking against our baseline. Neither artifact establishes a best-in-market or production-ready model.

## Provenance and verification

`manifest.json` pins each upstream repository revision and records SHA-256 and byte size for every vendored artifact. Weight hashes were checked against the upstream Hugging Face LFS object identifiers. Both publishers include MIT license files, retained in their respective folders. The XGBoost publisher distinguishes its documentation license from its software license; we link to its model card instead of copying that prose.

To verify existing files or restore missing ones:

```bash
python3 scripts/download_pretrained.py
```

No artifact is deserialized by this script. The `.joblib` files use pickle-based serialization; loading them can execute code. They have not been loaded or smoke-tested here. Review upstream code and use a separate disposable environment before loading. A matching hash establishes file identity, not safety or predictive quality. Do not install these artifacts into the AWS inference path without a compatibility review and functional verification.

## SMOTE + Random Forest

Folder: `shalev396_smote_rf/`

- `model.joblib`: the fitted random forest (3,199,200 bytes).
- `scaler.joblib`: required fitted RobustScaler (807 bytes).
- `config.json`: upstream feature schema, feature order, thresholds, and dependency versions.
- `metrics.json`: original publisher-reported metrics.
- `LICENSE`: original MIT notice, copyright Shalev Ben Moshe.

The upstream model expects `V1` through `V28`, followed by scaled `Amount` and `Time`, for 30 float32 features. Transform Amount and Time using the supplied scaler and preserve its column order. Do not feed our 29-feature Lambda payload directly into this estimator. Its published decision threshold is 0.57. `config.json` also describes an optional Keras model; that alternative was not downloaded.

The recorded environment uses scikit-learn 1.9.1, numpy 2.5.3, pandas 3.0.6, and joblib 1.6.0. See the pinned upstream model card for full loading instructions and training details.

## XGBoost

Folder: `careerbytecode_xgboost/`

- `pipeline.joblib`: original `model/pipeline.joblib` (491,086 bytes).
- `training_config.json`: upstream features, training configuration, and environment versions.
- `metrics.json`: original publisher-reported metrics and threshold.
- `LICENSE`: original MIT notice, copyright CareerByteCode.

The publisher specifies a DataFrame with 29 numeric columns: `V1` through `V28`, followed by `Amount`. `Time` is the split variable, not an inference feature. The recommended threshold is 0.7017. The recorded environment includes xgboost 3.2.0, scikit-learn 1.8.0, numpy 2.4.6, pandas 2.3.3, and joblib 1.5.3; compatibility with our environment has not been verified.

## Evaluation boundary

Both artifacts were trained on parts of the same public ULB dataset that CloudGuard uses. We cannot assume their training rows are disjoint from our test rows. Do not score them on our test set and report the output as an independent held-out comparison. Keep their published results separate, or retrain the corresponding algorithms with our own split for a controlled comparison. These pretrained artifacts alone do not solve the AWS account-plan restriction.
