"""Kinesis trigger; enable ReportBatchItemFailures on the event source mapping."""
import base64
from decimal import Decimal
import json
import logging
import os
import time
from datetime import datetime, timezone
from functools import lru_cache

from cloudguard.inference import Predictor

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# DynamoDB rejects a non-zero number whose magnitude is below this; the label is unaffected.
MIN_NUMBER = Decimal('1E-130')
_warm = False

@lru_cache(maxsize=1)
def predictor():
    return Predictor()

@lru_cache(maxsize=1)
def table():
    import boto3  # Provided by the managed Lambda Python runtime.
    return boto3.resource('dynamodb').Table(os.environ['TABLE_NAME'])

def now():
    return datetime.now(timezone.utc).isoformat()

def arrival(record):
    stamp = record['kinesis'].get('approximateArrivalTimestamp')
    # Service-side approximate arrival, reported by Kinesis as epoch seconds.
    return datetime.fromtimestamp(float(stamp), timezone.utc).isoformat() if stamp else None

def handler(event, context):
    global _warm
    cold_start, _warm = not _warm, True
    batch_started_at = now()
    request_id = getattr(context, 'aws_request_id', None)
    failures = []
    for record in event.get('Records', []):
        sequence = record['kinesis']['sequenceNumber']
        try:
            payload = json.loads(base64.b64decode(record['kinesis']['data'], validate=True))
            transaction_id = payload['transaction_id']
            if not isinstance(transaction_id, str) or not transaction_id.strip() or len(transaction_id) > 128:
                raise ValueError('Invalid transaction_id')
            prediction_started_at = now()
            started = time.perf_counter()
            result = predictor().predict(payload['features'])
            prediction_ms = round((time.perf_counter() - started) * 1000, 3)
            score = Decimal(repr(result['score']))
            underflow = score != 0 and abs(score) < MIN_NUMBER
            item = dict(transaction_id=transaction_id, **result,
                score_underflow=underflow, run_id=payload.get('run_id'),
                source_id=payload.get('source_id'), sent_at=payload.get('sent_at'),
                arrival_at=arrival(record), batch_started_at=batch_started_at,
                prediction_started_at=prediction_started_at, prediction_done_at=now(),
                prediction_ms=prediction_ms, cold_start=cold_start, request_id=request_id,
                # Recorded before the write returns, so it is not a write-completion time.
                processed_at=now())
            if underflow:
                item['score'] = 0.0
            if os.environ.get('TABLE_NAME'):
                write_started = time.perf_counter()
                # Repeated deliveries overwrite the same key, rather than adding duplicate rows.
                table().put_item(Item=json.loads(json.dumps(item), parse_float=Decimal))
                # write_done_at is only knowable after the call returns, so it stays in the log.
                log.info('write=%s', json.dumps(dict(run_id=item['run_id'],
                    transaction_id=transaction_id, write_done_at=now(),
                    write_ms=round((time.perf_counter() - write_started) * 1000, 3),
                    arrival_at=item['arrival_at'], batch_started_at=batch_started_at,
                    prediction_ms=prediction_ms, cold_start=cold_start, request_id=request_id)))
            else:
                log.info('prediction=%s', json.dumps(item))
        except Exception:
            log.exception('Record failed: sequence=%s', sequence)
            failures.append({'itemIdentifier': sequence})
    return {'batchItemFailures': failures}
