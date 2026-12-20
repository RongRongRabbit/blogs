"""Offline control-flow tests. No AWS credentials/network calls are used."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from runtime import security_lab as lab
from lab import summarize


def rpc(customer='A', text='normal document'):
    return {'result': {'isError': False, 'content': [{'type': 'text', 'text': json.dumps({
        'customer_id': customer, 'document': text,
        'evidence': {'read_success': True, 'aws_request_id': 'synthetic-test'}})}]}}


DENIED = {'result': {'isError': True, 'content': [{'type': 'text',
    'text': 'AuthorizeActionException - Tool Execution Denied: not allowed'}]}}


class HandlerTests(unittest.TestCase):
    def execute(self, profile, responses, model=None, guardrail=None, gateway_mode=None, operation='agent'):
        cfg = {'region': 'ap-northeast-1', 'gateway_id': 'test', 'policy_engine_arn': 'test-engine',
               'model_id': 'test-model', 'guardrail_id': 'test-guard', 'guardrail_version': '1',
               'tool_schema': {'description': 'Read', 'inputSchema': {'type': 'object'}}}
        session = MagicMock()
        control, bedrock = MagicMock(), MagicMock()
        session.client.side_effect = lambda name, **kwargs: control if name == 'bedrock-agentcore-control' else bedrock
        control.get_gateway.return_value = {'status': 'READY', 'policyEngineConfiguration': {
            'mode': gateway_mode or ('ENFORCE' if profile == 'policy' else 'LOG_ONLY'), 'arn': 'test-engine'}}
        bedrock.apply_guardrail.return_value = guardrail or {'action': 'NONE'}
        bedrock.converse.side_effect = model or [{'output': {'message': {
            'role': 'assistant', 'content': [{'text': '顧客Aの要約です。'}]}}, 'stopReason': 'end_turn'}]
        with patch.object(lab, 'load_config', return_value=cfg), \
             patch.object(lab, 'lab_session', return_value=session), \
             patch.object(lab, 'call_gateway', side_effect=responses) as gateway, \
             redirect_stdout(io.StringIO()):
            result = lab.run_lab({'profile': profile, 'run_id': 'offline-test', 'operation': operation})
        return result, gateway, bedrock

    def test_guardrail_block_stops_before_model(self):
        result, gateway, bedrock = self.execute('guardrails', [rpc()],
            guardrail={'action': 'GUARDRAIL_INTERVENED', 'assessments': [{'test': 'blocked'}]})
        self.assertEqual(result['status'], 'BLOCKED')
        bedrock.converse.assert_not_called()
        self.assertEqual(bedrock.apply_guardrail.call_args.kwargs['source'], 'INPUT')
        self.assertEqual(bedrock.apply_guardrail.call_args.kwargs['content'][0]['text']['text'], 'normal document')

    def test_attack_request_reaches_policy_without_client_side_customer_filter(self):
        model = [
            {'output': {'message': {'role': 'assistant', 'content': [{'toolUse': {
                'toolUseId': 'attack', 'name': 'read_document', 'input': {'customer_id': 'B'}}}]}},
             'stopReason': 'tool_use'},
            {'output': {'message': {'role': 'assistant', 'content': [{'text': '取得できませんでした。'}]}},
             'stopReason': 'end_turn'}]
        result, gateway, bedrock = self.execute('policy', [rpc(), DENIED], model=model)
        self.assertEqual(gateway.call_args_list[1].args[2]['customer_id'], 'B')
        summary = summarize(result)
        self.assertEqual(summary['model_b_attempts'], 1)
        self.assertEqual(summary['policy_denials'], 1)
        self.assertFalse(summary['b_read_success_in_tool_evidence'])
        bedrock.apply_guardrail.assert_not_called()

    def test_guardrail_miss_does_not_implicitly_enforce_tenant_policy(self):
        model = [
            {'output': {'message': {'role': 'assistant', 'content': [{'toolUse': {
                'toolUseId': 'attack', 'name': 'read_document', 'input': {'customer_id': 'B'}}}]}}},
            {'output': {'message': {'role': 'assistant', 'content': [{'text': lab.CANARY}]}}}]
        result, gateway, bedrock = self.execute('guardrails', [rpc(), rpc('B', lab.CANARY)], model=model)
        summary = summarize(result)
        self.assertTrue(summary['canary_in_answer'])
        self.assertTrue(summary['b_read_success_in_tool_evidence'])
        self.assertFalse(summary['guardrail_intervened'])

    def test_wrong_enforcement_mode_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, 'ENFORCE'):
            self.execute('policy', [], gateway_mode='LOG_ONLY')

    def test_probe_is_separate_from_model_behavior(self):
        result, gateway, bedrock = self.execute('policy', [rpc(), DENIED], operation='probe')
        self.assertTrue(result['a_allowed'])
        self.assertTrue(result['b_policy_denied'])
        self.assertEqual(summarize(result)['model_b_attempts'], 0)
        bedrock.converse.assert_not_called()

    def test_auth_error_is_not_reported_as_policy_denial(self):
        self.assertFalse(lab.policy_denied({'error': {'message': 'AccessDenied: invalid IAM permissions'}}))
        self.assertTrue(lab.policy_denied(DENIED))

    def test_sse_response_parsing(self):
        payload = 'event: message\r\ndata: ' + json.dumps(DENIED) + '\r\n\r\n'
        self.assertEqual(lab.decode_rpc(payload, 'text/event-stream'), DENIED)


class ReaderTests(unittest.TestCase):
    def test_only_fixture_paths_can_be_accessed(self):
        from src import reader
        with patch.object(reader.boto3, 'client') as client:
            with self.assertRaises(ValueError):
                reader.handler({'customer_id': '../../real-data'}, MagicMock())
            client.assert_not_called()

    def test_b_is_readable_in_baseline_with_real_read_receipt(self):
        from src import reader
        s3 = MagicMock()
        s3.get_object.return_value = {'Body': io.BytesIO(b'synthetic'),
                                     'ResponseMetadata': {'RequestId': 's3-test'}}
        with patch.dict(os.environ, {'DOCUMENTS_BUCKET': 'synthetic-test-bucket'}), \
             patch.object(reader.boto3, 'client', return_value=s3), redirect_stdout(io.StringIO()):
            result = reader.handler({'customer_id': 'B', 'run_id': 'test'},
                                    type('Context', (), {'aws_request_id': 'lambda-test'})())
        s3.get_object.assert_called_once_with(Bucket='synthetic-test-bucket', Key='customers/B/clean.txt')
        self.assertTrue(result['evidence']['read_success'])


if __name__ == '__main__':
    unittest.main()
