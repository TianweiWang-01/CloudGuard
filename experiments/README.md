# System experiments

[Project overview](../README.md) · [Technical report](../reports/CloudGuard_Technical_Report.pdf) · [Detection evaluation](../reports/RESULTS.md)

Throughput and latency of the deployed Kinesis to Lambda to DynamoDB pipeline, replaying the
held-out ULB test set at its natural class prevalence. Raw per-record timings are in
`runs/<run_id>/stages.json`; per-run summaries and the exact configuration are in
`runs/<run_id>/results.json`; producer-side counters are in `runs/<run_id>/producer.json`.

Reproduce a run with `scripts/replay.py`, then summarise it with `scripts/collect_run.py`.

## Collect a new run

First generate the held-out replay CSV using the root training guide, deploy the pipeline,
and configure an authenticated AWS profile. Run these commands from the repository root,
replacing the resource placeholders:

```bash
export AWS_PROFILE=cloudguard
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2
RUN_ID="trial-$(date -u +%Y%m%dT%H%M%SZ)"

python scripts/replay.py --csv data/processed/test.csv \
  --stream YOUR_STREAM --region "$AWS_REGION" --limit 3000 --rate 10 \
  --batch-size 10 --run-id "$RUN_ID"

# Wait for all records to persist before collecting the run.
python scripts/collect_run.py --run-id "$RUN_ID" --region "$AWS_REGION" \
  --table YOUR_TABLE --function YOUR_FUNCTION --label "10 TPS trial"
```

Use a new ID every time: IDs determine both the output directory and transaction keys.
Reusing an ID can overwrite evidence and mix repeated attempts. Producer `--batch-size`
controls records per send request; Lambda event source mapping batch size is configured separately.

The collector reads logs from the **last 60 minutes** by default. Collect promptly after all
records have persisted, allow for log delivery, or increase `--window-minutes` for a delayed
collection while the logs remain available. Setting `AWS_DEFAULT_REGION` explicitly ensures
the SDK clients use the intended region as well as the command-line arguments.

| Output | Contents |
|---|---|
| `producer.json` | Requested, sent, failed and retried counts; actual sending throughput |
| `results.json` | Persisted counts, invocation counts, throughput and latency summaries |
| `stages.json` | Per-record timings, transaction IDs, request IDs and cold-start flags |

`python scripts/make_figures.py` reads the fixed published run IDs listed below. It recreates
the report figures; it does not automatically plot a newly collected run.

## Published evidence

The five benchmark directories are `e1-baseline-r1`, `e2-batch100-r1`, `e2-batch500-r1`,
`e4-load50-r1`, and `e4-load100-r1`. `smoke-1ee0a1e08705` retains the collector verification
data, and `poisontest` retains producer counters for the failure test described in
[reports/failure_handling.json](../reports/failure_handling.json).

New run directories, including presentation demos and ad hoc trials, stay local by default.
To publish another run, review its contents and add its directory to the allowlist in
the root `.gitignore`. Keep the runs above to reproduce the existing report figures.

## Configuration under test

Recorded from the live account rather than from the template, because the resources were created
by hand rather than from `infra/cloudformation.json`.

| Component | Value |
|---|---|
| Region / account | `us-east-2` / account ID redacted |
| Kinesis | PROVISIONED, 1 shard, 24 h retention |
| Lambda | python3.12, 128 MB, 30 s timeout, handler `cloudguard.lambda_handler.handler` |
| Model | `ulb-v1`, sha256 `8b23ad9b94882423355aee7f962e3b5f49da987ad3f6c042bef39a3d9121dfc7` |
| Event source mapping | batch size 10, batching window 0 s, 2 retries, bisect off, parallelization 1 |
| Failure handling | `ReportBatchItemFailures`, on-failure SQS destination |
| DynamoDB | on-demand, partition key `transaction_id` |

## Measures

`in_cloud` is `write_done_at` minus the Kinesis approximate arrival timestamp. It is the primary
comparison measure because it excludes producer clock skew. `write_done_at` is emitted to
CloudWatch Logs after `put_item` returns, so it is a write-completion time; the `processed_at`
attribute stored in the table is recorded before the write and must not be used for latency.

## E1 and E4: load

3,000 transactions per configuration, one run each.

| Run | Target TPS | Measured send TPS | Processed rec/s | in_cloud p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|---:|
| `e1-baseline-r1` | 10 | 10.03 | 10.06 | 1.02 s | 1.27 s | 6.75 s |
| `e4-load50-r1` | 50 | 50.32 | 23.37 | 35.42 s | 66.50 s | 69.22 s |
| `e4-load100-r1` | 100 | 101.30 | 23.50 | 49.70 s | 93.52 s | 97.35 s |

Every record was persisted and every producer send succeeded in all three runs. The configured
batch size of 10 was reached on all 300 invocations of every run.

### Saturation

Processed throughput is 23.37 and 23.50 records per second at 50 and 100 target TPS, a flat
plateau, so the pipeline saturates between 10 and 50 TPS in this configuration. Beyond the
plateau the arrival rate only changes how fast the backlog grows: median in-cloud latency rises
from 1.02 s to 35.42 s to 49.70 s while throughput does not move.

The ceiling follows from the handler writing each record separately inside the batch:

| Quantity | Value |
|---|---:|
| Median DynamoDB write | 39.7 ms |
| Median model inference | 0.038 ms |
| Measured time per invocation of 10 records | 425.5 ms |
| Measured time per record | 42.5 ms |
| Predicted ceiling, one over the write time | 25.2 rec/s |
| Observed ceiling | 23.5 rec/s |

The serial write accounts for about 93 % of per-record time and inference for about 0.09 %. The
gap between 25.2 and 23.5 is per-invocation overhead and the remaining per-record work. Because
the writes are serial within a batch, a larger batch size is not expected to raise this ceiling;
batched writes or a parallelization factor above 1 would be the changes to test.

### Latency tail at 10 TPS

At 10 TPS the p99 of 6.75 s comes from one identifiable event rather than noise. A single cold
start paid about 7.0 s for its first DynamoDB write, because the boto3 import and resource
construction are lazy and land on the first write in a new execution environment. Records are
processed in order on one shard, so that invocation created a backlog which drained monotonically
over about 13 batches, roughly 12 s at 10 records per second. Excluding those 118 records the run
is flat: p50 1.009 s, p95 1.216 s, maximum 1.977 s.

CloudWatch `IteratorAge` corroborates this independently: a 7,331 ms maximum in the affected
minute against a steady average near 785 ms, which matches the measured arrival-to-batch-start
median of 0.794 s.

## E2: batch size

Batch size was varied on the event source mapping while the load was held at a saturating
100 TPS, so the question is whether a larger batch raises the throughput ceiling. 3,000
transactions per configuration, one run each. The mapping was returned to batch size 10 afterwards.

| Batch size | Invocations | Observed batch | Processed rec/s | in_cloud p50 | p95 | Per invocation | Per record |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 300 | 10 | 23.50 | 49.70 s | 93.52 s | 0.43 s | 42.5 ms |
| 100 | 32 | 100 | 21.15 | 69.76 s | 110.54 s | 4.46 s | 44.6 ms |
| 500 | 6 | 500 | 25.14 | 55.15 s | 95.91 s | 19.89 s | 39.8 ms |

Throughput stays between 21 and 25 records per second across a fifty-fold change in batch size,
and per-record time stays between 39.8 and 44.6 ms against a median write of 39.7 ms. This
confirms the prediction from E4: because the handler writes each record separately, batching more
records per invocation changes how the same serial work is grouped, not how fast it is done.
Raising the ceiling requires batched writes or a parallelization factor above 1, neither of which
was tested here.

Latency did not improve either. At saturation a record waits for every earlier record in its
batch to be written, so the configured batch size sets a floor on how long the last record in a
batch waits.

### Timeout headroom

Batch size is bounded by the function timeout, and the margin shrinks quickly:

| Batch size | Time per invocation | Headroom against the 30 s timeout |
|---:|---:|---:|
| 10 | 0.43 s | 29.6 s |
| 100 | 4.46 s | 25.5 s |
| 500 | 19.89 s | 10.1 s |

At about 42 ms per record the timeout is reached near 700 records, so the Kinesis maximum of
10,000 records per batch is unusable with this handler. No invocation timed out in these runs.

### At-least-once delivery observed

The batch size 100 run produced 3,020 write log entries for 3,000 unique transactions: 20 records
were delivered and processed more than once. Because `transaction_id` is the partition key, the
repeats overwrote the same items and the table still held exactly 3,000 rows. This is the
duplicate-safe write behaviour working as intended; it is not a claim of exactly-once processing,
and the stored completion timestamp of a repeated record is the one from its last delivery.

## Limitations

- One run per configuration, 3,000 transactions each, rather than the three repeats originally
  planned. E2 and E4 share the batch size 10 at 100 TPS configuration rather than repeating it. Percentiles beyond p95 rest on few records and single events are visible in them.
- These are properties of this handler at this configuration, not capacity limits of Lambda,
  Kinesis or DynamoDB.
- The stream replays two days of historical held-out transactions, so arrival timing is produced
  by the replay tool and is not a real transaction arrival process.
- Model-flagged counts (4 of 3,000 in each run) follow the natural prevalence of the held-out set
  and are not a precision measurement. Detection quality is reported in `reports/RESULTS.md`.
- `processed_throughput_rps` divides records by the span of write completions for one finite run;
  it is not a sustained-capacity certification.
