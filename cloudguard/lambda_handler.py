"""Kinesis trigger; enable ReportBatchItemFailures on the event source mapping."""
import base64
from decimal import Decimal
import json
import logging
import os
from datetime import datetime, timezone
from functools import lru_cache

from cloudguard.inference import Predictor

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

@lru_cache(maxsize=1)
def predictor():
    return Predictor()

@lru_cache(maxsize=1)
def table():
    import boto3  # Provided by the managed Lambda Python runtime.
    return boto3.resource('dynamodb').Table(os.environ['TABLE_NAME'])

def handler(event, context):
    failures = []
    for record in event.get('Records', []):
        sequence = record['kinesis']['sequenceNumber']
        try:
            payload = json.loads(base64.b64decode(record['kinesis']['data'], validate=True))
            transaction_id = payload['transaction_id']
            if not isinstance(transaction_id, str) or not transaction_id.strip() or len(transaction_id) > 128:
                raise ValueError('Invalid transaction_id')
            result = predictor().predict(payload['features'])
            item = dict(transaction_id=transaction_id, **result,
                processed_at=datetime.now(timezone.utc).isoformat(), sent_at=payload.get('sent_at'))
            # Repeated deliveries overwrite the same key, rather than adding duplicate rows.
            if os.environ.get('TABLE_NAME'):
                table().put_item(Item=json.loads(json.dumps(item), parse_float=Decimal))
            else:
                log.info('prediction=%s', json.dumps(item))
        except Exception:
            log.exception('Record failed: sequence=%s', sequence)
            failures.append({'itemIdentifier': sequence})
    return {'batchItemFailures': failures}
