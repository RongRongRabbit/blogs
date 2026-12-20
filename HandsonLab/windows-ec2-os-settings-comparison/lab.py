import argparse, datetime, json, pathlib, subprocess, time, re
base=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument('mode', choices=['run','inventory','setup','offline','sample'])
p.add_argument('--instance',required=True)
p.add_argument('--stack',default='ec2-os-windows-lab')
p.add_argument('--region',default='ap-northeast-1')
p.add_argument('--output',required=True)
p.add_argument('--drive')
p.add_argument('--value',choices=['1','2'])
a=p.parse_args()
def aws(*args):
 r=subprocess.run(['aws','--region',a.region,'--no-cli-pager','--output','json',*args],capture_output=True,text=True)
 if r.returncode: raise RuntimeError(r.stderr)
 return json.loads(r.stdout)
outputs=aws('cloudformation','describe-stacks','--stack-name',a.stack)['Stacks'][0]['Outputs']
expected=dict((x['OutputKey'],x['OutputValue']) for x in outputs)
role='AnalysisInstanceId' if a.mode=='offline' else 'TargetInstanceId'
if expected.get(role)!=a.instance: p.error('Instance does not match stack output')
if a.mode=='offline' and not re.fullmatch('[D-Zd-z]:',a.drive or ''): p.error('--drive D: through Z: required')
if a.mode=='sample' and not a.value: p.error('--value required')
out=pathlib.Path(a.output);out.mkdir(parents=True,exist_ok=False)
def save(n,x): (out/(n+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
save('metadata',{'instance':a.instance,'stack':a.stack,'region':a.region,'mode':a.mode,'time':datetime.datetime.now(datetime.timezone.utc).isoformat()})
if a.mode=='setup':
 params={'windowsRegistry':[ (base/'registry.json').read_text() ],'applications':['Enabled'],'windowsUpdates':['Enabled'],'services':['Enabled']}
 result=aws('ssm','create-association','--name','AWS-GatherSoftwareInventory','--association-name',a.stack+'-inventory','--targets',json.dumps([{'Key':'InstanceIds','Values':[a.instance]}]),'--parameters',json.dumps(params),'--schedule-expression','rate(30 minutes)')
 save('association',result)
elif a.mode=='inventory':
 for typ in ['AWS:InstanceInformation','AWS:Application','AWS:WindowsUpdate','AWS:Service','AWS:WindowsRegistry']:
  try: save(typ.replace(':','_'),aws('ssm','list-inventory-entries','--instance-id',a.instance,'--type-name',typ))
  except RuntimeError as e: save(typ.replace(':','_'),{'error':str(e)})
else:
 if a.mode=='sample':
  script="$ErrorActionPreference='Stop'; New-Item 'HKLM:\\SOFTWARE\\OSComparisonLab' -Force | Out-Null; New-ItemProperty 'HKLM:\\SOFTWARE\\OSComparisonLab' -Name SampleValue -PropertyType DWord -Value "+a.value+" -Force | Out-Null"
 elif a.mode=='offline':
  script='& {\n'+(base/'offline.ps1').read_text()+'\n} -Drive '+a.drive
 else: script=(base/'collect.ps1').read_text()
 result=aws('ssm','send-command','--instance-ids',a.instance,'--document-name','AWS-RunPowerShellScript','--parameters',json.dumps({'commands':[script],'executionTimeout':['180']}))
 save('command',result); cid=result['Command']['CommandId']
 for _ in range(100):
  try: r=aws('ssm','get-command-invocation','--command-id',cid,'--instance-id',a.instance)
  except RuntimeError as e:
   if 'InvocationDoesNotExist' not in str(e): raise
   time.sleep(3);continue
  save('invocation',r)
  if r['Status'] not in ['Pending','InProgress','Delayed','Cancelling']:
   print(r['Status']);break
  time.sleep(3)
 else: raise SystemExit('Timeout: command ID saved')
 if r['Status']!='Success': raise SystemExit(1)
print(out)
