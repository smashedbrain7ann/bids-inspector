"""Pennsieve-managed LLM adapter. No personal API key is required or read."""
import json
import os
import sys
import traceback
from jsonschema import validate
from jsonschema.exceptions import ValidationError


MAX_RESPONSE_ATTEMPTS = 3


class ModelError(RuntimeError):
    pass


def _safe_diagnostic(exc, phase, attempt):
    # No exception text, source lines, prompt, model output, or patient metadata.
    frames = traceback.extract_tb(exc.__traceback__)
    detail = {'phase': phase, 'attempt': attempt, 'error_type': type(exc).__name__,
              'frames': [{'file': os.path.basename(f.filename), 'line': f.lineno,
                          'function': f.name} for f in frames[-5:]]}
    if isinstance(exc, json.JSONDecodeError):
        detail['json_line'] = exc.lineno
        detail['json_column'] = exc.colno
    if isinstance(exc, ValidationError):
        detail['schema_rule'] = exc.validator
    return detail


class ScriptedModel:
    kind = 'scripted_test_double'
    model = 'NOT_A_REAL_MODEL'

    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.calls = []

    def decide(self, role, instructions, context, schema):
        try:
            value = next(self.decisions)
        except StopIteration:
            raise ModelError('Scripted test decisions exhausted') from None
        validate(value, schema)
        self.calls.append({'role': role, 'simulated': True})
        return value


class PennsieveModel:
    kind = 'pennsieve_governor'
    model = 'managed-role:reasoning'

    def __init__(self, stage, client=None, call_json=None):
        if os.environ.get('PENNSIEVE_LLM_MOCK') == '1':
            raise ModelError('SDK mock mode is not accepted as a live model run; use explicit scripted test mode')
        if client is None:
            if not os.environ.get('LLM_GOVERNOR_FUNCTION_NAME'):
                raise ModelError('Select an AI-enabled Pennsieve compute node: LLM_GOVERNOR_FUNCTION_NAME is missing')
            from pennsieve_ai_utils.llm import LLMClient
            from pennsieve_ai_utils.agents import call_json as sdk_call_json
            client = LLMClient(stage=stage, roles=('reasoning',))
            call_json = sdk_call_json
        self.client, self.call_json = client, call_json
        self.assignments = None
        self.calls = []
        self.run_id = os.environ.get('EXECUTION_RUN_ID') or os.environ.get('WORKFLOW_INSTANCE_ID', 'local-dev')

    def _record_failure(self, role, exc, phase, attempt):
        detail = _safe_diagnostic(exc, phase, attempt)
        self.calls.append({'role': role, 'simulated': False, 'status': 'failed', **detail})
        print('[bids-llm] ' + json.dumps(detail), file=sys.stderr, flush=True)

    def decide(self, role, instructions, context, schema):
        payload = json.dumps(context, allow_nan=False)
        if len(payload.encode()) > 500_000:
            raise ModelError('Model context exceeds limit')
        if self.assignments is None:
            try:
                self.assignments = self.client.preflight()
            except Exception as exc:
                self._record_failure(role, exc, 'preflight', 1)
                raise ModelError('Managed model preflight failed: ' + type(exc).__name__) from None
        system = (instructions + '\nReturn exactly one JSON object matching this schema. '
                  'Do not include markdown fences, commentary, or text outside the object.\n'
                  + json.dumps(schema))
        for attempt in range(1, MAX_RESPONSE_ATTEMPTS + 1):
            phase = 'sdk_call_json'
            try:
                decision = self.call_json(self.client, agent=role,
                    system=system if attempt == 1 else system +
                    '\nPrevious attempt did not produce an accepted JSON object. Return a fresh, valid object only.',
                    user=payload, run_id=self.run_id, model='reasoning', max_tokens=6000)
                phase = 'schema_validation'
                validate(decision, schema)
            except Exception as exc:
                self._record_failure(role, exc, phase, attempt)
                retryable = ((phase == 'sdk_call_json' and isinstance(exc, ValueError)) or
                             (phase == 'schema_validation' and isinstance(exc, ValidationError)))
                if retryable and attempt < MAX_RESPONSE_ATTEMPTS:
                    continue
                raise ModelError(f'Managed model call failed: {type(exc).__name__} '
                                 f'(phase={phase}, attempt={attempt})') from None
            self.calls.append({'role': role, 'simulated': False, 'status': 'completed',
                               'attempt': attempt, 'assignments': self.assignments})
            return decision


def make_model(stage):
    fixture = os.environ.get('BIDS_TEST_DECISIONS_FILE')
    if fixture:
        if os.environ.get('BIDS_ENABLE_TEST_MODE') != '1':
            raise ModelError('Scripted model requires explicit BIDS_ENABLE_TEST_MODE=1')
        with open(fixture) as stream:
            return ScriptedModel(json.load(stream))
    return PennsieveModel(stage)
