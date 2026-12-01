# Demo dashboard

Read-only Streamlit view of the CloudGuard results table: recent transactions, `prediction=1`
alerts, per-minute processed counts, and the model-flagged rate. It runs locally and writes nothing.

Requires a deployed stack (see [../infra/README.md](../infra/README.md)); there is no offline mode.

## Run

```bash
python3 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
pip install -r dashboard/requirements.txt
export AWS_PROFILE=cloudguard-dashboard AWS_REGION=us-east-1
export CLOUDGUARD_TABLE=$(aws cloudformation describe-stacks --stack-name cloudguard-demo \
  --query "Stacks[0].Outputs[?OutputKey=='TableName'].OutputValue" --output text \
  --profile cloudguard --region us-east-1)
streamlit run dashboard/app.py
```

Open `http://localhost:8501`, then send transactions in another shell:

```bash
python scripts/replay.py --stream YOUR_STREAM --region us-east-1 --limit 20 --rate 1
```

Keep it on localhost. Do not expose it publicly and do not commit `.streamlit/secrets.toml`.

## Permissions

Use a separate read-only identity. Do not add read permissions to the Lambda execution role.

```json
{"Version": "2012-10-17", "Statement": [
  {"Effect": "Allow", "Action": "dynamodb:Scan", "Resource": "RESULTS_TABLE_ARN"}]}
```

## Limits

- The table has only a partition key, so the page scans with pagination and sorts in the
  application. Scan order is unspecified. It reads at most 5,000 items; a time-based index would
  be needed at larger volumes.
- Counts are deduplicated by `transaction_id`. They exclude retried deliveries and are not Lambda
  invocation counts.
- **Model-flagged rate is not fraud prevalence.** Curated demo runs are deliberately enriched;
  select runs separately and label them as curated when presenting.
- `run_id` is not written by the current handler. Until it is added, the page groups by the
  `transaction_id` prefix, which is a display heuristic, not a run identifier.
- `processed_at` is recorded before the DynamoDB write returns, so refresh age is not an
  end-to-end latency measurement.
