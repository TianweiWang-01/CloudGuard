"""Replay held-out CSV transactions locally or to Kinesis. Labels never enter the payload."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cloudguard.inference import Predictor

MAX_BATCH = 500  # Kinesis PutRecords hard limit.

def now():
    return datetime.now(timezone.utc).isoformat()

def payloads(path, features, run_id, limit):
    """One payload per row. transaction_id is unique per run so reruns never overwrite evidence."""
    with path.open() as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            if index >= limit:
                return
            yield {'transaction_id': f'{run_id}-{index:06}', 'run_id': run_id,
                   'source_id': row['transaction_id'],
                   'features': {name: float(row[name]) for name in features}}

def send_batch(client, stream, batch, attempts):
    """PutRecords reports per-record failures in its response, not by raising."""
    pending, failed, retries = list(batch), [], 0
    for attempt in range(attempts):
        if not pending:
            break
        if attempt:
            retries += len(pending)
            time.sleep(0.2 * 2 ** (attempt - 1))
        for item in pending:
            item['Data'] = json.dumps(dict(json.loads(item['Data']), sent_at=now())).encode()
        response = client.put_records(StreamName=stream, Records=pending)
        results = response['Records']
        pending = [item for item, result in zip(pending, results) if result.get('ErrorCode')]
    failed = [json.loads(item['Data'])['transaction_id'] for item in pending]
    return len(batch) - len(failed), failed, retries

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv', type=Path, default=ROOT / 'data/processed/test.csv')
    parser.add_argument('--stream', help='Omit to predict locally without contacting AWS')
    parser.add_argument('--region', help='AWS region, required with --stream')
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--rate', type=float, default=1, help='Target records per second')
    parser.add_argument('--batch-size', type=int, default=1,
                        help='1 sends one PutRecord per transaction; >1 uses PutRecords')
    parser.add_argument('--run-id', help='Defaults to a generated identifier')
    parser.add_argument('--attempts', type=int, default=3, help='Send attempts per batch')
    args = parser.parse_args()
    if args.limit < 1 or args.rate <= 0:
        parser.error('limit and rate must be positive')
    if not 1 <= args.batch_size <= MAX_BATCH:
        parser.error(f'batch-size must be between 1 and {MAX_BATCH}')
    run_id = args.run_id or 'run-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:4]

    predictor = Predictor()
    records = list(payloads(args.csv, predictor.features, run_id, args.limit))
    if not args.stream:
        for payload in records:
            print(json.dumps(dict(transaction_id=payload['transaction_id'],
                                  **predictor.predict(payload['features']))))
        return

    if not args.region:
        parser.error('--region is required with --stream')
    import boto3
    client = boto3.client('kinesis', region_name=args.region)
    sent = failed = retries = 0
    failed_ids = []
    started_at, clock = now(), time.monotonic()
    for offset in range(0, len(records), args.batch_size):
        chunk = records[offset:offset + args.batch_size]
        # Pace by transactions already scheduled, so batching does not inflate the target rate.
        delay = clock + offset / args.rate - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        batch = [{'PartitionKey': item['transaction_id'], 'Data': json.dumps(item).encode()}
                 for item in chunk]
        if args.batch_size == 1:
            try:
                item = dict(chunk[0], sent_at=now())
                client.put_record(StreamName=args.stream, PartitionKey=item['transaction_id'],
                                  Data=json.dumps(item).encode())
                ok, bad, tries = 1, [], 0
            except Exception as error:
                print('failed', chunk[0]['transaction_id'], error, file=sys.stderr)
                ok, bad, tries = 0, [chunk[0]['transaction_id']], 0
        else:
            ok, bad, tries = send_batch(client, args.stream, batch, args.attempts)
        sent += ok
        failed += len(bad)
        failed_ids.extend(bad)
        retries += tries
        print(f'sent {sent}/{len(records)} failed={failed}', flush=True)
    elapsed = time.monotonic() - clock

    report = dict(run_id=run_id, csv=str(args.csv), stream=args.stream, region=args.region,
        started_at=started_at, finished_at=now(), elapsed_seconds=round(elapsed, 3),
        target_rate=args.rate, batch_size=args.batch_size, requested=len(records),
        sent=sent, failed=failed, failed_ids=failed_ids[:50], retried_records=retries,
        actual_tps=round(sent / elapsed, 3) if elapsed > 0 else None,
        note='actual_tps is producer-side send throughput, not Lambda processing throughput')
    target = ROOT / 'experiments/runs' / run_id
    target.mkdir(parents=True, exist_ok=True)
    (target / 'producer.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
