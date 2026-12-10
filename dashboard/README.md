# Streamlit dashboard

English | [简体中文](README.zh-CN.md) · [Project overview](../README.md)

A local, read-only monitor for an existing CloudGuard DynamoDB results table. It shows unique
transactions, model-flagged records, processing counts per minute, and the latest processing time.
It requires AWS access to the table and has no offline data mode. A manually created table or a
[template deployment](../infra/README.md) can supply the data.

## Start the dashboard

Run from the repository root. Use a dedicated profile with read-only access to the results table,
and replace `YOUR_TABLE` with the deployed table name:

```bash
python3.13 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
python -m pip install -r dashboard/requirements.txt
export AWS_PROFILE=cloudguard-dashboard
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2
export CLOUDGUARD_TABLE=YOUR_TABLE
streamlit run dashboard/app.py --server.address 127.0.0.1
```

Open `http://localhost:8501`. The table and region can also be entered in the sidebar. For a
CloudFormation deployment, use its `TableName` output. Auto-refresh runs every five seconds;
**Refresh now** clears the cached scan. Keep credentials outside the repository.

To send transactions, use a separate shell with the main project dependencies and a profile
permitted to write to Kinesis. Prepare `data/processed/test.csv` using the root training guide:

```bash
export AWS_PROFILE=cloudguard
python scripts/replay.py --stream YOUR_STREAM --region us-east-2 \
  --limit 20 --rate 1 --run-id "dashboard-$(date -u +%Y%m%dT%H%M%SZ)"
```

A small natural-prevalence sample may produce no alerts. The generated `demo_curated.csv` is
available for an explicitly labelled, enriched demonstration; keep it separate from benchmark runs.

## Read-only permissions

The dashboard identity needs `dynamodb:Scan` on the results table. Replace the ARN below with the
actual table ARN. Keep this identity separate from the producer and Lambda execution role:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": "dynamodb:Scan", "Resource": "RESULTS_TABLE_ARN"}
  ]
}
```

## Reading the page

| View | Meaning |
|---|---|
| Unique transactions | Loaded rows deduplicated by `transaction_id` |
| Model-flagged / alerts | Records with `prediction=1`; scores display nine decimal places |
| Model-flagged rate | Fraction of selected, loaded transactions flagged by the model |
| Last processed | Age of the newest stored `processed_at` |
| Processed per minute | Counts grouped by `processed_at`, displayed in UTC |
| Runs selector | Filters the loaded data using `run_id`, with a prefix fallback for older rows |

Flags are model decisions, and scores are uncalibrated. The flagged rate cannot establish fraud
prevalence, and the page has no ground-truth labels for calculating precision or recall.

## Limits

The page scans with pagination, loads at most **25,000 items**, and sorts them locally. DynamoDB
scan order is unspecified. If truncated, every count and rate describes the loaded subset;
selecting a run afterwards does not fetch missing rows. A suitable index and query design would
be needed for larger datasets. Scanning repeatedly also consumes table read capacity.

Repeated deliveries overwrite the same transaction key, so counts exclude duplicate deliveries
and cannot be interpreted as Lambda invocation counts. `processed_at` is recorded before the
write returns; use the [experiment logs](../experiments/README.md) for write-completion latency.
