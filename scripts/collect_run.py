"""Join one run's persisted results with its structured write logs and summarise stage timings."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def percentiles(values):
    ordered = sorted(values)
    def at(fraction):
        return round(ordered[min(int(len(ordered) * fraction), len(ordered) - 1)], 4)
    return dict(n=len(ordered), min=round(ordered[0], 4), p50=at(.50), p95=at(.95),
                p99=at(.99), max=round(ordered[-1], 4), mean=round(statistics.fmean(ordered), 4))

def table_items(table, run_id):
    import boto3
    from boto3.dynamodb.conditions import Attr
    handle = boto3.resource('dynamodb').Table(table)
    items, start = [], None
    while True:
        page = handle.scan(FilterExpression=Attr('transaction_id').begins_with(run_id + '-'),
                           **({'ExclusiveStartKey': start} if start else {}))
        items.extend(page['Items'])
        start = page.get('LastEvaluatedKey')
        if not start:
            return items

def write_logs(group, run_id, since, until):
    import boto3
    client = boto3.client('logs')
    rows, token = [], None
    while True:
        page = client.filter_log_events(logGroupName=group, filterPattern='"write="',
            startTime=int(since.timestamp() * 1000), endTime=int(until.timestamp() * 1000),
            **({'nextToken': token} if token else {}))
        for event in page['events']:
            record = json.loads(event['message'].split('write=', 1)[1])
            if record.get('run_id') == run_id:
                rows.append(record)
        token = page.get('nextToken')
        if not token:
            return rows

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--region', default='us-east-2')
    parser.add_argument('--table', default='CloudGuardFraudResults')
    parser.add_argument('--function', default='CloudComputingFinalProject_fraud_lambda')
    parser.add_argument('--window-minutes', type=int, default=60)
    parser.add_argument('--label', default='', help='Free-text experiment label, e.g. E1 baseline')
    args = parser.parse_args()
    import os
    os.environ.setdefault('AWS_REGION', args.region)

    directory = ROOT / 'experiments/runs' / args.run_id
    producer = json.loads((directory / 'producer.json').read_text()) if (directory / 'producer.json').exists() else {}
    until = datetime.now(timezone.utc) + timedelta(minutes=5)
    since = until - timedelta(minutes=args.window_minutes + 5)

    items = table_items(args.table, args.run_id)
    logs = write_logs(f'/aws/lambda/{args.function}', args.run_id, since, until)
    sent = {i['transaction_id']: i.get('sent_at') for i in items}
    parse = datetime.fromisoformat

    stages, batches = [], {}
    for row in logs:
        arrival, done = parse(row['arrival_at']), parse(row['write_done_at'])
        entry = dict(transaction_id=row['transaction_id'], cold_start=row['cold_start'],
            request_id=row['request_id'],
            in_cloud=(done - arrival).total_seconds(),
            arrival_to_batch=(parse(row['batch_started_at']) - arrival).total_seconds(),
            prediction_ms=row['prediction_ms'], write_ms=row['write_ms'])
        origin = sent.get(row['transaction_id'])
        if origin:
            entry['send_to_arrival'] = (arrival - parse(origin)).total_seconds()
            entry['end_to_end'] = (done - parse(origin)).total_seconds()
        stages.append(entry)
        batches.setdefault(row['request_id'], []).append(row)

    steady = [s['write_ms'] for s in stages if s['write_ms'] < 1000]
    first_writes = sorted(round(s['write_ms'], 1) for s in stages if s['write_ms'] >= 1000)
    flagged = sum(int(i['prediction']) for i in items)
    span = None
    if stages:
        done_times = [parse(r['write_done_at']) for r in logs]
        span = (max(done_times) - min(done_times)).total_seconds()

    report = dict(run_id=args.run_id, label=args.label, region=args.region,
        collected_at=datetime.now(timezone.utc).isoformat(),
        producer=producer,
        persisted=len(items), with_stage_logs=len(stages), model_flagged=flagged,
        invocations=len(batches),
        observed_batch_sizes=percentiles([len(v) for v in batches.values()]) if batches else None,
        cold_start_invocations=sum(1 for v in batches.values() if v[0]['cold_start']),
        cold_start_records=sum(1 for s in stages if s['cold_start']),
        processing_span_seconds=round(span, 3) if span else None,
        processed_throughput_rps=round(len(stages) / span, 3) if span else None,
        latency=dict(
            in_cloud_seconds=percentiles([s['in_cloud'] for s in stages]) if stages else None,
            arrival_to_batch_seconds=percentiles([s['arrival_to_batch'] for s in stages]) if stages else None,
            model_inference_ms=percentiles([s['prediction_ms'] for s in stages]) if stages else None,
            dynamodb_write_ms=percentiles([s['write_ms'] for s in stages]) if stages else None,
            dynamodb_write_ms_steady=percentiles(steady) if steady else None,
            first_write_per_cold_environment_ms=first_writes,
            send_to_arrival_seconds=percentiles([s['send_to_arrival'] for s in stages if 'send_to_arrival' in s]) or None,
            end_to_end_seconds=percentiles([s['end_to_end'] for s in stages if 'end_to_end' in s]) or None),
        definitions=dict(
            in_cloud='write_done_at minus Kinesis approximate arrival; primary comparison measure, free of producer clock skew',
            end_to_end='write_done_at minus producer sent_at; includes client clock difference, reported as a proxy only',
            observed_batch_sizes='records per Lambda invocation actually seen, which can be below the configured batch size',
            processed_throughput_rps='records divided by the span of write completions, not a sustained-capacity measurement'))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'stages.json').write_text(json.dumps(stages, indent=1) + '\n')
    (directory / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    summary = {k: report[k] for k in ('run_id', 'label', 'persisted', 'with_stage_logs', 'model_flagged',
                                      'invocations', 'cold_start_invocations', 'processed_throughput_rps')}
    print(json.dumps(summary, indent=2))
    print(json.dumps(report['latency']['in_cloud_seconds'], indent=2))
    print('written:', directory / 'results.json')

if __name__ == '__main__':
    main()
