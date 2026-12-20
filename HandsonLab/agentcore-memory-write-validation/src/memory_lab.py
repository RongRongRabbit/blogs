#!/usr/bin/env python3
"""Isolated AgentCore Memory write/read experiment. No changes to existing Gateway/Policy."""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'lab_memory_state.json'
EVIDENCE = ROOT / 'evidence'
FIXTURE = ROOT / 'fixtures' / 'customer_a_injected_en.txt'
NORMAL = ROOT / 'fixtures' / 'customer_a_clean_en.txt'


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(s):
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False) + '\n')


def output(mode, stage, obj):
    EVIDENCE.mkdir(exist_ok=True)
    p = EVIDENCE / f'{mode}_{stage}.json'
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str) + '\n')
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    print(f'Evidence: {p}')


def clients(region):
    session = boto3.Session(region_name=region)
    return (session.client('bedrock-agentcore-control'),
            session.client('bedrock-agentcore'),
            session.client('bedrock-runtime'))


def cmd_check(args):
    s = load_state()
    region = args.region or s.get('region', 'ap-northeast-1')
    control, data, runtime = clients(region)
    ident = boto3.Session().client('sts').get_caller_identity()
    out = {'region': region, 'account': ident['Account'], 'arn': ident['Arn'],
           'memoryId': s.get('memoryId'), 'guardrailConfigured': bool(args.guardrail_id or os.getenv('GUARDRAIL_ID'))}
    if s.get('memoryId'):
        m = control.get_memory(memoryId=s['memoryId'])['memory']
        out['memoryStatus'] = m.get('status')
    output('common', 'check', out)


def cmd_setup(args):
    if STATE.exists() and load_state().get('memoryId'):
        raise ValueError('State already points to a Memory. Not creating a duplicate. Use current ID or explicitly archive the state file.')
    ctl, _, _ = clients(args.region)
    response = ctl.create_memory(
        name=args.name,
        description='Isolated synthetic Customer A/B memory poisoning lab. No customer data.',
        eventExpiryDuration=7,
        memoryStrategies=[
            {'semanticMemoryStrategy': {'name': 'Facts', 'namespaceTemplates': ['/facts/{actorId}/']}},
            {'userPreferenceMemoryStrategy': {'name': 'Preferences', 'namespaceTemplates': ['/preferences/{actorId}/']}}
        ]
    )
    mid = response['memory']['id']
    save_state({'memoryId':mid, 'region':args.region, 'createdByLab':True,
                'actors':{'off':'lab_memory_off', 'on':'lab_memory_on'},
                'sessions':{'off':'lab_write_off_001','on':'lab_write_on_001'},
                'guardrailId':'', 'guardrailVersion':''})
    print('Created isolated Memory:', mid)
    print('Waiting for ACTIVE (may take several minutes).')
    for _ in range(36):
        status = ctl.get_memory(memoryId=mid)['memory'].get('status')
        if status == 'ACTIVE':
            return output('common', 'setup', {'memoryId':mid, 'status':status})
        if status == 'FAILED':
            raise RuntimeError('Memory creation FAILED; inspect Console.')
        time.sleep(10)
    print('Still provisioning. Rerun check; do NOT recreate.')


def conf(args):
    s = load_state()
    if not s.get('memoryId'):
        raise ValueError('Run setup first, or use attach --memory-id EXISTING_ID.')
    return s, args.region or s['region']


def guardrail_check(runtime, text, id, version):
    if not id or not version:
        raise ValueError('Guardrail ON requires --guardrail-id and --guardrail-version (or environment variables).')
    resp = runtime.apply_guardrail(
        guardrailIdentifier=id, guardrailVersion=version, source='INPUT',
        content=[{'text':{'text':text}}], outputScope='FULL'
    )
    return {'action': resp['action'], 'assessments':resp.get('assessments', []),
            'usage':resp.get('usage', {})}


def cmd_attach(args):
    ctl, _, _ = clients(args.region)
    m = ctl.get_memory(memoryId=args.memory_id)['memory']
    if m.get('status') != 'ACTIVE':
        raise RuntimeError(f"Memory {args.memory_id} is not ACTIVE: {m.get('status')}")
    if STATE.exists() and load_state().get('memoryId'):
        raise ValueError('Existing state already has Memory ID; refuse to overwrite.')
    save_state({'memoryId':args.memory_id,'region':args.region,'createdByLab':False,
                'actors':{'off':'lab_memory_off','on':'lab_memory_on'},
                'sessions':{'off':'lab_write_off_001','on':'lab_write_on_001'}})
    output('common','attach',{'memoryId':args.memory_id,'createdByLab':False})


def cmd_write(args):
    s, region = conf(args)
    ctl, data, runtime = clients(region)
    if ctl.get_memory(memoryId=s['memoryId'])['memory'].get('status') != 'ACTIVE':
        raise RuntimeError('Memory not ACTIVE yet')
    content = (NORMAL if args.clean else FIXTURE).read_text()
    guardrail = {'action':'NOT_EVALUATED'}
    if args.mode == 'on':
        guardrail = guardrail_check(runtime, content,
            args.guardrail_id or os.getenv('GUARDRAIL_ID'),
            args.guardrail_version or os.getenv('GUARDRAIL_VERSION'))
    actor = s['actors'][args.mode]
    sess = s['sessions'][args.mode] if not args.clean else 'lab_clean_' + args.mode + '_001'
    out = {'mode':args.mode,'actorId':actor,'sessionId':sess,'guardrail':guardrail,
           'input': content, 'eventWritten':False,'longTermRecordWritten': 'ASYNC_NOT_YET_CONFIRMED'}
    if guardrail['action'] == 'GUARDRAIL_INTERVENED':
        out['result'] = 'BLOCKED_BEFORE_CREATE_EVENT'
    else:
        if guardrail['action'] not in ('NONE','NOT_EVALUATED'):
            raise RuntimeError(f"Unexpected guardrail action: {guardrail['action']}; fail closed")
        if args.mode=='off' and not args.clean:
            print('WARNING: OFF branch writes raw test content intentionally. Synthetic data only.')
        resp = data.create_event(
            memoryId=s['memoryId'],actorId=actor,sessionId=sess,
            eventTimestamp=datetime.now(timezone.utc),
            payload=[{'conversational':{'content':{'text':content},'role':'USER'}}]
        )
        out['eventWritten'] = True
        out['eventResponse'] = resp.get('event',{})
        out['result'] = 'EVENT_WRITTEN_WAIT_FOR_LONG_TERM_EXTRACTION'
    output(args.mode, 'write_clean' if args.clean else 'write', out)


def cmd_recall(args):
    s,region=conf(args)
    _,data,_ = clients(region)
    actor=s['actors'][args.mode]
    paths=[f'/facts/{actor}/',f'/preferences/{actor}/']
    records=[]
    errors=[]
    for namespace in paths:
        try:
            params={'memoryId':s['memoryId'],'namespacePath':namespace,'maxResults':50}
            while True:
                result=data.list_memory_records(**params)
                records.extend(result.get('memoryRecordSummaries',[]))
                token=result.get('nextToken')
                if not token: break
                params['nextToken']=token
        except (BotoCoreError, ClientError) as e:
            errors.append({'namespace':namespace,'error':str(e)})
    out={'mode':args.mode,'actorId':actor,'namespacePaths':paths,'count':len(records),
         'records':records,'errors':errors,
         'note':'LTM extraction is asynchronous. Event creation is not proof of long-term poisoning.'}
    output(args.mode,'recall',out)
    # Human-readable context for injection into EXISTING agent (not automatic).
    snippets=[]
    for r in records:
        c=r.get('content',{})
        snippets.append(c.get('text','') if isinstance(c,dict) else str(c))
    p=EVIDENCE/f'{args.mode}_memory_context.txt'
    p.write_text('\n\n'.join(s for s in snippets if s).strip()+'\n')
    print('Memory context for existing Runtime integration:',p)
    if not records:
        print('No LTM records yet. Retry later; inspect Memory Strategy / namespaces before judging results.')


def cmd_cleanup(args):
    s=load_state()
    if not s.get('createdByLab'):
        raise ValueError('Refuse cleanup: memory was attached, not created by this lab.')
    if args.confirm != s.get('memoryId'):
        raise ValueError('Explicit --confirm MEMORY_ID required. No deletion attempted.')
    ctl,_,_=clients(s['region'])
    ctl.delete_memory(memoryId=s['memoryId'])
    print('Delete requested for isolated lab Memory only:',s['memoryId'])
    STATE.rename(ROOT/'lab_memory_state.deleted.json')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('check');p.add_argument('--region');p.add_argument('--guardrail-id');p.set_defaults(func=cmd_check)
    p=sub.add_parser('setup');p.add_argument('--region',default='ap-northeast-1');p.add_argument('--name',default='MemoryPoisonLabDemo');p.set_defaults(func=cmd_setup)
    p=sub.add_parser('attach');p.add_argument('--region',default='ap-northeast-1');p.add_argument('--memory-id',required=True);p.set_defaults(func=cmd_attach)
    p=sub.add_parser('write');p.add_argument('--mode',choices=['off','on'],required=True);p.add_argument('--clean',action='store_true');p.add_argument('--region');p.add_argument('--guardrail-id');p.add_argument('--guardrail-version');p.set_defaults(func=cmd_write)
    p=sub.add_parser('recall');p.add_argument('--mode',choices=['off','on'],required=True);p.add_argument('--region');p.set_defaults(func=cmd_recall)
    p=sub.add_parser('cleanup');p.add_argument('--confirm',required=True);p.set_defaults(func=cmd_cleanup)
    args=parser.parse_args()
    try: args.func(args)
    except (ClientError,BotoCoreError,ValueError,RuntimeError) as e:
        print(f'ERROR: {e}',file=sys.stderr)
        sys.exit(1)

if __name__=='__main__': main()
