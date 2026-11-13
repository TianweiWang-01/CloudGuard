import base64
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

from cloudguard.inference import Predictor
from cloudguard.lambda_handler import handler

ROOT = Path(__file__).resolve().parents[1]

class InferenceTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / 'models/example_transaction.json').read_text())
        self.predictor = Predictor()

    def record(self, payload, sequence='123'):
        return {'kinesis': {'sequenceNumber': sequence,
            'data': base64.b64encode(json.dumps(payload).encode()).decode()}}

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

if __name__ == '__main__':
    unittest.main()
