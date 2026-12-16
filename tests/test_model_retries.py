import contextlib
import io
import json
import unittest
from unittest.mock import Mock

from bids_shared.model import PennsieveModel, ModelError

SCHEMA = {'type': 'object', 'properties': {'ok': {'type': 'boolean'}},
          'required': ['ok'], 'additionalProperties': False}


class ManagedRetryTests(unittest.TestCase):
    def model(self, outcomes):
        client = Mock()
        client.preflight.return_value = {'reasoning': 'test-model'}
        call = Mock(side_effect=outcomes)
        return PennsieveModel('test', client=client, call_json=call), client, call

    def test_sdk_value_error_retries_and_recovers(self):
        model, client, call = self.model([ValueError('private metadata'), {'ok': True}])
        logs = io.StringIO()
        with contextlib.redirect_stderr(logs):
            self.assertEqual(model.decide('role', 'rules', {}, SCHEMA), {'ok': True})
        self.assertEqual(call.call_count, 2)
        client.preflight.assert_called_once()
        self.assertEqual([c['status'] for c in model.calls], ['failed', 'completed'])
        self.assertEqual(model.calls[0]['phase'], 'sdk_call_json')
        self.assertNotIn('private metadata', logs.getvalue())
        self.assertIn('Previous attempt', call.call_args.kwargs['system'])

    def test_schema_validation_retries(self):
        model, _, call = self.model([{'ok': 'not a boolean'}, {'ok': True}])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(model.decide('role', 'rules', {}, SCHEMA), {'ok': True})
        self.assertEqual(call.call_count, 2)
        self.assertEqual(model.calls[0]['phase'], 'schema_validation')

    def test_retry_limit_blocks_and_redacts(self):
        model, _, call = self.model([json.JSONDecodeError('bad', 'private response', 0)] * 3)
        logs = io.StringIO()
        with contextlib.redirect_stderr(logs), self.assertRaisesRegex(ModelError, 'attempt=3'):
            model.decide('role', 'rules', {}, SCHEMA)
        self.assertEqual(call.call_count, 3)
        self.assertEqual(len(model.calls), 3)
        self.assertEqual(model.calls[0]['json_line'], 1)
        self.assertNotIn('private response', logs.getvalue())

    def test_non_response_error_is_not_retried(self):
        model, _, call = self.model([RuntimeError('network failure')])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(ModelError):
            model.decide('role', 'rules', {}, SCHEMA)
        self.assertEqual(call.call_count, 1)

    def test_preflight_failure_is_not_retried(self):
        model, client, call = self.model([])
        client.preflight.side_effect = ValueError('private config')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(ModelError, 'preflight'):
            model.decide('role', 'rules', {}, SCHEMA)
        client.preflight.assert_called_once()
        call.assert_not_called()

    def test_success_preserves_live_provenance(self):
        model, _, call = self.model([{'ok': True}])
        self.assertEqual(model.decide('role', 'rules', {}, SCHEMA), {'ok': True})
        self.assertEqual(call.call_count, 1)
        self.assertFalse(model.calls[0]['simulated'])
        self.assertEqual(model.calls[0]['assignments'], {'reasoning': 'test-model'})


if __name__ == '__main__':
    unittest.main()
