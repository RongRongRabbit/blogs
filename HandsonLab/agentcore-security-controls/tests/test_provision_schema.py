"""Validate provisioning requests against installed botocore API models, offline."""
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from botocore import xform_name
from botocore.session import Session
from botocore.validate import validate_parameters

import lab


class SchemaClient:
    def __init__(self, service):
        self.model = Session().get_service_model(service)
        self.operations = {xform_name(n): n for n in self.model.operation_names}
        self.gateway = None
        self.calls = []

    def __getattr__(self, name):
        operation = self.model.operation_model(self.operations[name])

        def call(**kwargs):
            validate_parameters(kwargs, operation.input_shape)
            self.calls.append((name, kwargs))
            base = 'arn:aws:bedrock-agentcore:ap-northeast-1:123456789012:'
            if name == 'create_gateway':
                self.gateway = {'gatewayId': 'lab-123', 'gatewayArn': base + 'gateway/lab-123',
                    'gatewayUrl': 'https://lab-123.gateway.bedrock-agentcore.ap-northeast-1.amazonaws.com/mcp',
                    'status': 'READY', 'name': kwargs['name'], 'roleArn': kwargs['roleArn']}
                return dict(self.gateway)
            if name == 'get_gateway': return dict(self.gateway)
            if name == 'update_gateway':
                self.gateway['policyEngineConfiguration'] = kwargs['policyEngineConfiguration']
                return dict(self.gateway)
            if name == 'create_gateway_target': return {'targetId': 'target123'}
            if name == 'get_gateway_target': return {'status': 'READY'}
            if name == 'create_policy_engine':
                return {'policyEngineId': 'engine123456789', 'policyEngineArn': base + 'policy-engine/engine123456789'}
            if name == 'get_policy_engine': return {'status': 'ACTIVE'}
            if name == 'create_policy': return {'policyId': 'policy123456789'}
            if name == 'get_policy': return {'status': 'ACTIVE'}
            return {}
        return call


class ProvisionSchemaTests(unittest.TestCase):
    def test_all_provision_requests_match_sdk_shapes_and_exact_resource_scopes(self):
        clients = {s: SchemaClient(s) for s in ('bedrock-agentcore-control', 'iam', 's3')}
        role = 'arn:aws:iam::123456789012:role/'
        state = {'region': 'ap-northeast-1', 'account': '123456789012',
            'stack': 'agentcore-security-lab', 'nonce': '1234abcd', 'model_id': 'amazon.nova-lite-v1:0',
            'outputs': {'GatewayRoleArn': role + 'GatewayRole', 'RuntimeRoleArn': role + 'SecurityRuntimeRole',
                        'ReaderArn': 'arn:aws:lambda:ap-northeast-1:123456789012:function:reader',
                        'BucketName': 'synthetic-lab-bucket', 'GuardrailId': 'guard123',
                        'GuardrailArn': 'arn:aws:bedrock:ap-northeast-1:123456789012:guardrail/guard123',
                        'GuardrailVersion': '1'}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(lab.ROOT / 'data', root / 'data')
            (root / 'runtime').mkdir()
            with patch.object(lab, 'ROOT', root), patch.object(lab, 'STATE', root / 'state.json'), \
                 patch.object(lab, 'client', side_effect=lambda svc, s: clients[svc]), \
                 patch.object(lab, 'verify_stack'), \
                 patch.object(lab.time, 'sleep'), redirect_stdout(io.StringIO()):
                lab.provision(state)
            config = json.loads((root / 'runtime' / 'lab_config.json').read_text())
            self.assertEqual(config['tool_name'], 'documents___read_document')
            policy = (root / 'allow_customer_a.cedar').read_text()
            self.assertIn('context.input.customer_id == "A"', policy)
            self.assertIn('assumed-role/SecurityRuntimeRole', policy)
            self.assertIn(state['gateway_arn'], policy)
            self.assertEqual(clients['bedrock-agentcore-control'].gateway['policyEngineConfiguration']['mode'], 'ENFORCE')
            self.assertEqual(len(clients['s3'].calls), 4)
            for method, args in clients['iam'].calls:
                text = args['PolicyDocument']
                self.assertNotIn('"Resource": "*"', text)


if __name__ == '__main__':
    unittest.main()
