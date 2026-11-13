# Model artifacts

`model.json` is the trained deployment model, including feature order and the validation-selected threshold. It is sufficient for `cloudguard.inference.Predictor` and requires no external Python dependencies.

`example_transaction.json` is one anonymized held-out transaction for a smoke test. Its label is deliberately excluded.

`model.joblib` is generated locally by training and ignored by Git. Metrics, split counts, data checksum, versions, and portable-model checksum are in `../reports/`.
