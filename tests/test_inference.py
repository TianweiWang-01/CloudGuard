import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

import cloudguard.lambda_handler as lambda_handler
from cloudguard.inference import Predictor
from cloudguard.lambda_handler import handler

ROOT = Path(__file__).resolve().parents[1]

class InferenceTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / 'models/example_transaction.json').read_text())
        self.predictor = Predictor()
        lambda_handler._warm = False

    def record(self, payload, sequence='123', arrival=None):
        kinesis = {'sequenceNumber': sequence,
            'data': base64.b64encode(json.dumps(payload).encode()).decode()}
        if arrival is not None:
            kinesis['approximateArrivalTimestamp'] = arrival
        return {'kinesis': kinesis}

    def test_reordered_features(self):
        a = self.predictor.predict(self.payload['features'])
        b = self.predictor.predict(dict(reversed(list(self.payload['features'].items()))))
        self.assertEqual(a, b)
        self.assertTrue(0 <= a['score'] <= 1)

    def test_label_leakage_and_nonfinite_rejected(self):
        for change in ({'Class': 1}, {'Amount': float('nan')}):
            with self.assertRaises(ValueError):
                self.predictor.predict(dict(self.payload['features'], **change))
        features = dict(self.payload['features'])
        features.pop('V1')
        with self.assertRaises(ValueError):
            self.predictor.predict(features)

    @patch.dict(os.environ, {'TABLE_NAME': ''})
    def test_valid_and_invalid_batch(self):
        invalid = dict(self.payload, features={'Amount': 1})
        response = handler({'Records': [self.record(self.payload), self.record(invalid, '124')]}, None)
        self.assertEqual(response, {'batchItemFailures': [{'itemIdentifier': '124'}]})

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_duplicate_delivery_uses_same_key(self, mocked_table):
        handler({'Records': [self.record(self.payload), self.record(self.payload)]}, None)
        calls = mocked_table.return_value.put_item.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs['Item']['transaction_id'], calls[1].kwargs['Item']['transaction_id'])

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_storage_failure_is_retried(self, mocked_table):
        mocked_table.return_value.put_item.side_effect = RuntimeError('simulated storage failure')
        response = handler({'Records': [self.record(self.payload)]}, None)
        self.assertEqual(response['batchItemFailures'], [{'itemIdentifier': '123'}])

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_observability_fields(self, mocked_table):
        payload = dict(self.payload, run_id='run-x', source_id='ulb-test-1', sent_at='2026-11-30T00:00:00+00:00')
        arrival = datetime(2026, 11, 30, tzinfo=timezone.utc)
        handler({'Records': [self.record(payload, arrival=arrival.timestamp())]}, None)
        item = mocked_table.return_value.put_item.call_args.kwargs['Item']
        self.assertEqual(item['run_id'], 'run-x')
        self.assertEqual(item['source_id'], 'ulb-test-1')
        self.assertEqual(item['arrival_at'], arrival.isoformat())
        self.assertTrue(item['cold_start'])
        for field in ('batch_started_at', 'prediction_started_at', 'prediction_done_at',
                      'prediction_ms', 'processed_at'):
            self.assertIn(field, item)

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_cold_start_only_on_first_invocation(self, mocked_table):
        handler({'Records': [self.record(self.payload)]}, None)
        handler({'Records': [self.record(self.payload)]}, None)
        calls = mocked_table.return_value.put_item.call_args_list
        self.assertTrue(calls[0].kwargs['Item']['cold_start'])
        self.assertFalse(calls[1].kwargs['Item']['cold_start'])

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_score_below_dynamodb_minimum_is_clamped(self, mocked_table):
        with patch.object(lambda_handler, 'predictor') as mocked:
            mocked.return_value.predict.return_value = {
                'score': 1e-200, 'prediction': 0, 'model_version': 'test'}
            handler({'Records': [self.record(self.payload)]}, None)
        item = mocked_table.return_value.put_item.call_args.kwargs['Item']
        self.assertTrue(item['score_underflow'])
        self.assertEqual(item['score'], 0)
        self.assertEqual(item['prediction'], 0)

    @patch.dict(os.environ, {'TABLE_NAME': 'test'})
    @patch('cloudguard.lambda_handler.table')
    def test_write_completion_is_logged_not_stored(self, mocked_table):
        with self.assertLogs('cloudguard.lambda_handler', level='INFO') as logs:
            handler({'Records': [self.record(self.payload)]}, None)
        written = json.loads([line for line in logs.output if 'write=' in line][0].split('write=')[1])
        self.assertIn('write_done_at', written)
        self.assertIn('write_ms', written)
        item = mocked_table.return_value.put_item.call_args.kwargs['Item']
        self.assertNotIn('write_done_at', item)


if __name__ == '__main__':
    unittest.main()
