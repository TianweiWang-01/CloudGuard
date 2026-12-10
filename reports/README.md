# Reports and evidence

English | [简体中文](README.zh-CN.md) · [Project overview](../README.md)

This directory contains the technical report and evidence supporting the published model and
system results. Start with the PDF for the full study, or use the files below to trace a claim.

| File | Contents |
|---|---|
| [CloudGuard_Technical_Report.pdf](CloudGuard_Technical_Report.pdf) | Formatted final technical report |
| [technical_report.html](technical_report.html) | Editable report source using relative figure paths |
| [RESULTS.md](RESULTS.md) | Training methodology, validation comparison, and held-out evaluation |
| [metrics.json](metrics.json) | Detection metrics, split counts, environment versions, and model checksum |
| [data_source.json](data_source.json) | Dataset mirror, row counts, and recorded SHA-256 |
| [test_evaluation.png](test_evaluation.png) | Held-out precision–recall curve and confusion matrix |
| [cloud_smoke.json](cloud_smoke.json) | Curated 20-transaction cloud integration verification |
| [failure_handling.json](failure_handling.json) | Malformed-record rejection, retry exhaustion, SQS evidence, and following valid records |
| [figures/](figures/) | Architecture and four system experiment figures |

Raw system timings and per-run summaries live in [experiments/runs/](../experiments/runs/).
The [experiment guide](../experiments/README.md) defines the measurements and limitations.

## Regeneration

Run commands from the repository root in the training environment:

```bash
# Use the published experiment files to regenerate figures/.
python scripts/make_figures.py
```

The report HTML uses these figures by relative path. Open it in a browser to read or print it;
keep the PDF consistent with the HTML when publishing an updated report.

`python scripts/train.py` separately regenerates the model evaluation artifacts and local CSVs.
The cloud verifier overwrites `cloud_smoke.json` after a successful new test. Preserve published
evidence before either operation, and review changes to model checksums and reported numbers.

## Interpretation

Detection metrics come from the frozen model on the full chronological test split. The smoke
batch is deliberately enriched and only verifies integration. Failure evidence records one
injected malformed transaction. System benchmarks have one run per configuration, and their
latencies use logged write completion rather than the table's `processed_at` field.
