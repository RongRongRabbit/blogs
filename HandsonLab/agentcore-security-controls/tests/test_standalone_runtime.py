"""Independent Runtime API and HTTP contract checks; no AWS calls."""
import importlib.util
import io
import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import MagicMock, patch

from botocore.session import Session
from botocore.validate import validate_parameters

import lab

runtime_dir = Path(__file__).resolve().parents[1] / 'runtime'
sys.path.insert(0, str(runtime_dir))
spec = importlib.util.spec_from_file_location('security_http_main', runtime_dir / 'main.py')
server_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server_module)


class HttpContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = server_module.ThreadingHTTPServer(('127.0.0.1', 0), server_module.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.server.server_address[1])

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_ping_is_healthy_without_resetting_idle_timestamp(self):
        with urlopen(self.base + '/ping') as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json.load(r), {'status': 'Healthy'})

    def test_invocation_returns_plain_json(self):
        result = {'lab': 'delegation', 'status': 'MODEL_FINISHED'}
        with patch.object(server_module, 'run_lab', return_value=result) as handler:
            request = Request(self.base + '/invocations', data=b'{"profile":"policy"}',
                              headers={'Content-Type': 'application/json'})
            with urlopen(request) as r:
                self.assertEqual(json.load(r), result)
            handler.assert_called_once_with({'profile': 'policy'})

    def test_invalid_json_is_rejected_before_handler(self):
        with patch.object(server_module, 'run_lab') as handler:
            with self.assertRaises(HTTPError) as raised:
                urlopen(Request(self.base + '/invocations', data=b'not-json'))
            self.assertEqual(raised.exception.code, 400)
            raised.exception.close()
            handler.assert_not_called()


class RuntimeApiTests(unittest.TestCase):
    def test_create_and_update_requests_match_official_sdk_models(self):
        state = {'outputs': {'CodeBucketName': 'synthetic-code-bucket',
            'RuntimeRoleArn': 'arn:aws:iam::123456789012:role/NewSecurityRuntimeRole'}}
        request = lab.runtime_request(state, 'runtime-code/example.zip')
        model = Session().get_service_model('bedrock-agentcore-control')
        validate_parameters({'agentRuntimeName': 'security_delegation_test', **request},
                            model.operation_model('CreateAgentRuntime').input_shape)
        validate_parameters({'agentRuntimeId': 'security_delegation_test-1234567890', **request},
                            model.operation_model('UpdateAgentRuntime').input_shape)
        self.assertEqual(request['agentRuntimeArtifact']['codeConfiguration']['entryPoint'], ['main.py'])

    def test_mismatched_runtime_cannot_be_updated_or_cleaned(self):
        control = MagicMock()
        control.get_agent_runtime.return_value = {'agentRuntimeName': 'old_durable_runtime',
            'roleArn': 'arn:aws:iam::123456789012:role/OldRole'}
        state = {'runtime_id': 'old-id', 'runtime_name': 'security_delegation_new',
            'outputs': {'RuntimeRoleArn': 'arn:aws:iam::123456789012:role/NewRole'}}
        with patch.object(lab, 'client', return_value=control):
            with self.assertRaisesRegex(RuntimeError, 'identity mismatch'):
                lab.verify_runtime(state)

    def test_result_is_read_before_session_is_stopped(self):
        result = {'lab': 'delegation'}
        api = MagicMock()
        api.invoke_agent_runtime.return_value = {'response': io.BytesIO(json.dumps(result).encode()), 'statusCode': 200}
        state = {'runtime_arn': 'arn:aws:bedrock-agentcore:ap-northeast-1:123456789012:runtime/new-test'}
        with patch.object(lab, 'verify_runtime'), patch.object(lab, 'client', return_value=api):
            self.assertEqual(lab.invoke(state, {'profile': 'policy'}), result)
        api.stop_runtime_session.assert_called_once()


if __name__ == '__main__':
    unittest.main()
