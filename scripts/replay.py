"""Replay held-out CSV transactions locally or to Kinesis. Labels never enter the payload."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cloudguard.inference import Predictor

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv', type=Path, default=ROOT / 'data/processed/test.csv')
    parser.add_argument('--stream', help='Omit to predict locally without contacting AWS')
    parser.add_argument('--region', help='AWS region, required with --stream')
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--rate', type=float, default=1, help='Records per second')
    args = parser.parse_args()
    if args.limit < 1 or args.rate <= 0:
        parser.error('limit and rate must be positive')
    predictor = Predictor()
    if args.stream:
        if not args.region:
            parser.error('--region is required with --stream')
        import boto3
        client = boto3.client('kinesis', region_name=args.region)
    with args.csv.open() as handle:
        for i, row in enumerate(csv.DictReader(handle)):
            if i >= args.limit:
                break
            payload = dict(transaction_id=row['transaction_id'],
                features={name: float(row[name]) for name in predictor.features},
                sent_at=datetime.now(timezone.utc).isoformat())
            if args.stream:
                client.put_record(StreamName=args.stream, PartitionKey=payload['transaction_id'],
                                  Data=json.dumps(payload).encode())
                print('sent', payload['transaction_id'], flush=True)
                time.sleep(1 / args.rate)
            else:
                print(json.dumps(dict(transaction_id=payload['transaction_id'], **predictor.predict(payload['features']))))

if __name__ == '__main__':
    main()
