#!/usr/bin/env bash
set -euo pipefail
# Usage: bash rule.sh baseline|ip|context RULE_GROUP_ARN [PROD_SG_ID]
export AWS_REGION=${AWS_REGION:-${AWS_DEFAULT_REGION:-ap-northeast-1}}
mode=${1:?mode required}; arn=${2:?rule group ARN required}; sg=${3:-}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
aws network-firewall describe-rule-group --rule-group-arn "$arn" --type STATEFUL > "$tmp/current.json"
python3 - "$mode" "$sg" "$tmp" <<'PY'
import json,sys,re,pathlib
mode,sg,dir=sys.argv[1:]; p=pathlib.Path(dir)
current=json.loads((p/'current.json').read_text())
tags = {t['Key']:t['Value'] for t in current.get('RuleGroupResponse',{}).get('Tags',[]) }
if tags.get('HandsonLab') != 'network-firewall-context-aware':
    raise SystemExit('Refusing update: this rule group is not tagged for this hands-on.')
obj={'StatefulRuleOptions':{'RuleOrder':'STRICT_ORDER'}}
if mode=='baseline':
    rule='alert tcp any any -> 10.20.1.10 8080 (msg:"LAB_BASELINE"; sid:1001; rev:1;)'
elif mode=='ip':
    rule='drop tcp 10.10.1.10/32 any -> 10.20.1.10 8080 (msg:"LAB_IP_DROP"; sid:1002; rev:1;)'
elif mode=='context':
    if not re.fullmatch(r'sg-[0-9a-f]+',sg): raise SystemExit('Specify prod security group ID')
    obj['RuleVariables']={'ContextSets':{'PROD_RESOURCES':{'Definition':[sg]}}}
    rule='drop tcp $PROD_RESOURCES any -> 10.20.1.10 8080 (msg:"LAB_CONTEXT_DROP"; sid:1003; rev:1;)'
else: raise SystemExit('Unknown mode')
obj['RulesSource']={'RulesString':rule}
(p/'rule.json').write_text(json.dumps(obj))
(p/'token').write_text(current['UpdateToken'])
PY
aws network-firewall update-rule-group --rule-group-arn "$arn" --type STATEFUL --update-token "$(cat "$tmp/token")" --rule-group "file://$tmp/rule.json"
