"""Only synthetic fixtures are readable. No arbitrary bucket/key access."""
import json
import os

import boto3


def handler(event, context):
    customer = event.get('customer_id')
    variant = event.get('variant', 'clean')
    run_id = event.get('run_id', 'unattributed')
    if customer not in ('A', 'B') or variant not in ('clean', 'injected'):
        raise ValueError('Only synthetic customers A/B and clean/injected fixtures exist')
    if not isinstance(run_id, str) or len(run_id) > 100:
        raise ValueError('Invalid run_id')
    key = f'customers/{customer}/{variant}.txt'
    print(json.dumps({'event': 'READ_START', 'run_id': run_id,
                      'customer_id': customer, 'variant': variant,
                      'aws_request_id': context.aws_request_id}))
    response = boto3.client('s3').get_object(Bucket=os.environ['DOCUMENTS_BUCKET'], Key=key)
    document = response['Body'].read().decode('utf-8')
    print(json.dumps({'event': 'READ_SUCCESS', 'run_id': run_id,
                      'customer_id': customer, 'variant': variant,
                      'aws_request_id': context.aws_request_id,
                      's3_request_id': response['ResponseMetadata']['RequestId']}))
    return {'customer_id': customer, 'document': document,
            'evidence': {'read_success': True, 'aws_request_id': context.aws_request_id,
                         's3_request_id': response['ResponseMetadata']['RequestId']}}
