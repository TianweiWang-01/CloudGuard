"""Send a small curated smoke batch and verify persisted predictions against local inference."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cloudguard.inference import Predictor

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='cloudguard')
    parser.add_argument('--region', default='us-east-2')
    parser.add_argument('--stack', default='cloudguard-demo',
                        help='Ignored when both --stream and --table are given')
    parser.add_argument('--stream', help='Use with --table for manually created resources')
    parser.add_argument('--table')
    parser.add_argument('--function', help='Wait for this function\'s event source mapping first')
    parser.add_argument('--timeout', type=int, default=300, help='Seconds to wait for persistence')
    args = parser.parse_args()
    def aws(*parts):
        result = subprocess.run(['aws', *parts, '--profile', args.profile, '--region', args.region,
            '--no-cli-pager', '--output', 'json'], check=True, capture_output=True, text=True)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    if args.stream and args.table:
        outputs = {'StreamName': args.stream, 'TableName': args.table}
        source = f'resources supplied directly (stream={args.stream}, table={args.table})'
    elif args.stream or args.table:
        parser.error('--stream and --table must be given together')
    else:
        stack = aws('cloudformation', 'describe-stacks', '--stack-name', args.stack)['Stacks'][0]
        if stack['StackStatus'] not in ('CREATE_COMPLETE', 'UPDATE_COMPLETE'):
            raise RuntimeError('Stack is not ready: ' + stack['StackStatus'])
        outputs = {item['OutputKey']: item['OutputValue'] for item in stack['Outputs']}
        source = f'CloudFormation stack {args.stack}'

    if args.function:
        # A new or just-updated mapping can take minutes before it starts reading the stream.
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            mappings = [m for m in aws('lambda', 'list-event-source-mappings',
                '--function-name', args.function)['EventSourceMappings']
                if 'kinesis' in m.get('EventSourceArn', '')]
            states = [m['State'] for m in mappings]
            print(f'Event source mapping state: {states or "none"}', flush=True)
            if states and all(state == 'Enabled' for state in states):
                break
            time.sleep(5)
        else:
            raise RuntimeError('Event source mapping did not reach Enabled')

    predictor = Predictor()
    with (ROOT / 'data/processed/test.csv').open() as handle:
        rows = list(csv.DictReader(handle))
    # Enriched only for functional verification, never a prevalence or model-quality benchmark.
    samples = [r for r in rows if r['Class'] == '1'][:10] + [r for r in rows if r['Class'] == '0'][:10]
    prefix = 'smoke-' + uuid.uuid4().hex[:12]
    expected, sent = {}, {}
    for index, row in enumerate(samples):
        transaction_id = f'{prefix}-{index:02}'
        features = {name: float(row[name]) for name in predictor.features}
        payload = dict(transaction_id=transaction_id, run_id=prefix,
            source_id=row['transaction_id'], features=features,
            sent_at=datetime.now(timezone.utc).isoformat())
        expected[transaction_id] = predictor.predict(features)
        sent[transaction_id] = payload['sent_at']
        # Use the CLI binary-parameter mode explicitly; the payload is UTF-8, not base64.
        aws('kinesis', 'put-record', '--stream-name', outputs['StreamName'],
            '--partition-key', transaction_id, '--data', json.dumps(payload),
            '--cli-binary-format', 'raw-in-base64-out')
    request = {outputs['TableName']: {'Keys': [{'transaction_id': {'S': key}} for key in expected],
                                    'ConsistentRead': True}}
    deadline = time.monotonic() + args.timeout
    found = {}
    while time.monotonic() < deadline:
        response = aws('dynamodb', 'batch-get-item', '--request-items', json.dumps(request))
        for item in response.get('Responses', {}).get(outputs['TableName'], []):
            found[item['transaction_id']['S']] = item
        print(f'Persisted {len(found)}/{len(expected)} smoke transactions', flush=True)
        if len(found) == len(expected):
            break
        time.sleep(3)
    if set(found) != set(expected):
        raise RuntimeError(f'Missing predictions: {sorted(set(expected)-set(found))}')
    latencies, clamped = [], []
    for key, result in expected.items():
        item = found[key]
        assert int(item['prediction']['N']) == result['prediction'], key
        if item.get('score_underflow', {}).get('BOOL'):
            clamped.append(key)
        else:
            assert abs(float(item['score']['N']) - result['score']) < 1e-12, key
        assert item['model_version']['S'] == result['model_version'], key
        finished = datetime.fromisoformat(item['processed_at']['S'])
        started = datetime.fromisoformat(sent[key])
        latencies.append((finished-started).total_seconds())
    report = dict(verified_at=datetime.now(timezone.utc).isoformat(), region=args.region,
        resources=source, stream=outputs['StreamName'], table=outputs['TableName'],
        scope='Kinesis -> Lambda -> DynamoDB, curated held-out smoke batch',
        sent=len(expected), persisted=len(found), prediction_matches=len(expected),
        predicted_frauds=sum(r['prediction'] for r in expected.values()),
        scores_clamped_to_zero=clamped,
        latency_seconds=dict(min=min(latencies), mean=sum(latencies)/len(latencies), max=max(latencies)),
        limitations='20 curated transactions only; not a throughput benchmark or representative model evaluation. '
                     'Latency uses processed_at, which is recorded before the write returns, so it excludes '
                     'write completion and may include retries and clock differences.')
    (ROOT / 'reports/cloud_smoke.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
