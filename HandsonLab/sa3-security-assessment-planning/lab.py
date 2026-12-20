#!/usr/bin/env python3
"""SA3 lab orchestrator. AWS CLI v2, git, uv and Python 3.12 recommended."""
import argparse, datetime as dt, hashlib, json, os, pathlib, re, shlex, shutil, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parent
UP = ROOT / "upstream"
EVID = ROOT / "evidence"
WORK = ROOT / "agent-workspace"
REPO = "https://github.com/awslabs/security-architect-agent"
OP, ROLE, KB, REPAIR = "SraAgentOperatorRole", "SA3SingleAssessmentRole", "SraAgentKnowledgeBase", "SA3LabSecurityHubRepair"
TAG = "SA3SingleLab"
C = {}
ENV = os.environ.copy()
for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_SECURITY_TOKEN", "AWS_WEB_IDENTITY_TOKEN_FILE", "AWS_ROLE_ARN", "AWS_ROLE_SESSION_NAME", "AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
    ENV.pop(key, None)
ENV.update(AWS_PAGER="", AWS_CLI_AUTO_PROMPT="off", AWS_EC2_METADATA_DISABLED="true")
class LabError(Exception): pass

def require(ok, message):
    if not ok: raise LabError(message)

def run(args, *, cwd=ROOT, env=ENV, capture=False, allow_error=False):
    print("+", shlex.join(map(str, args)), file=sys.stderr, flush=True)
    result = subprocess.run(list(map(str,args)), cwd=cwd, env=env, text=True, capture_output=capture)
    if result.returncode and not allow_error:
        raise LabError((result.stderr or "").strip() or f"Command failed: {result.returncode}")
    return result

def aws(profile, *args, allow_error=False):
    return run(["aws", "--profile", profile, "--region", C["region"], "--output", "json", "--no-cli-pager", *args], capture=True, allow_error=allow_error)

def data(profile, *args):
    raw = aws(profile, *args).stdout
    return json.loads(raw) if raw.strip() else {}

def p(role): return C[role+"_profile"]
def identity(role):
    result = data(p(role), "sts", "get-caller-identity")
    account = C["account_id"]
    require(result["Account"] == account, f"{role} profile points to wrong account")
    require(not result["Arn"].endswith(":root"), "Do not use root credentials.")
    if role == "operator":
        require(":assumed-role/SraAgentOperatorRole/" in result["Arn"], "Wrong operator role")
    return result

def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n")
    path.chmod(0o600)

def load():
    global C
    path = ROOT/"config.json"
    require(path.is_file(), "Copy config.example.json to config.json and replace all placeholders.")
    C = json.loads(path.read_text())
    account=C["account_id"]
    require(re.fullmatch(r"\d{12}",account) and account!="111111111111","Enter real test account ID.")
    require(re.fullmatch(r"o-[a-z0-9]{10,32}",C["organization_id"]),"Enter exact test Organization ID.")
    require(p("deploy")!=p("operator"),"Use distinct deploy and operator profiles.")
    require(re.fullmatch(r"arn:aws:iam::"+account+r":(?:role|user)/[A-Za-z0-9+=,.@_/-]+", C["trusted_principal_arn"]) and "REPLACE" not in C["trusted_principal_arn"],"Enter exact IAM role/user ARN, not STS ARN or root.")
    require(C["region"] in ("ap-northeast-1","us-east-1","us-west-2"), "Lab supports Tokyo, N. Virginia or Oregon only.")
    require(re.fullmatch(r"v\d+\.\d+\.\d+", C["release"]), "Pin a release tag.")
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", C["dependency_cutoff"]), "Use exact release dependency cutoff.")

def preflight():
    ident=identity("deploy")
    deploy_profile=p("deploy")
    org=data(deploy_profile,"organizations","describe-organization")["Organization"]
    require(org["Id"]==C["organization_id"] and org["MasterAccountId"]==C["account_id"] and org["FeatureSet"]=="ALL","Unexpected Organization, not management account, or not all-features.")
    members=data(deploy_profile,"organizations","list-accounts")["Accounts"]
    require(len(members)==1 and members[0]["Id"]==C["account_id"] and members[0].get("State",members[0].get("Status"))=="ACTIVE","Isolation: Organization must contain exactly one active account; no member account.")
    write_json(EVID/"preflight.json",{"identity":ident,"organization":org,"accounts":members})
    print("Preflight OK: one-account test Organization.")

def verify_upstream():
    require(UP.is_dir(), "Run bootstrap first.")
    tag = run(["git","describe","--tags","--exact-match","HEAD"], cwd=UP, capture=True).stdout.strip()
    require(tag == C["release"], "Upstream tag mismatch.")
    lines = (UP/"SHA256SUMS").read_text().splitlines()
    entries={}
    for line in lines:
        match=re.fullmatch(r"([a-fA-F0-9]{64}) [ *](.+)",line)
        require(match, "Unexpected checksum format.")
        digest,name=match.groups()
        rel=pathlib.PurePosixPath(name)
        require(not rel.is_absolute() and ".." not in rel.parts, "Unsafe checksum path.")
        target=UP/name
        require(target.is_file() and not target.is_symlink(), f"Missing/unsafe file: {name}")
        require(hashlib.sha256(target.read_bytes()).hexdigest()==digest.lower(), f"Hash mismatch: {name}")
        entries[name]=digest
    require(entries, "Empty SHA256SUMS.")
    for folder in ("templates","scripts","corpus"):
        require((UP/folder).is_dir(), f"Missing upstream {folder}")
        for f in (UP/folder).rglob("*"):
            if f.is_symlink() or f.is_file():
                require(f.relative_to(UP).as_posix() in entries and not f.is_symlink(), f"Unlisted file: {f}")
    require(C["dependency_cutoff"] in (UP/"constraints.txt").read_text(), "Cutoff differs from release constraints; consult release README.")
    print("Upstream checksum verification OK.")

def bootstrap():
    require(shutil.which("git") and shutil.which("uv"), "Install git and uv.")
    if not UP.exists():
        run(["git","clone","--depth","1","--branch",C["release"],REPO+".git",str(UP)])
    verify_upstream()
    run(["uv","tool","install","--force","--python","3.12","--exclude-newer",C["dependency_cutoff"],"--constraints",str(UP/"constraints.txt"),"--from",f"git+{REPO}@{C['release']}#subdirectory=packages/sra-agent-mcp","sra-agent-mcp"])
    run([str(server_path()),"--version"])

def server_path():
    path=pathlib.Path(run(["uv","tool","dir","--bin"],capture=True).stdout.strip())/"sra-agent-mcp"
    require(path.is_file(), "SA3 executable missing. Run bootstrap.")
    return path.resolve()

def stack(profile,name):
    res=aws(profile,"cloudformation","describe-stacks","--stack-name",name,allow_error=True)
    if res.returncode:
        if "ValidationError" in res.stderr and "does not exist" in res.stderr: return None
        raise LabError(res.stderr.strip())
    return json.loads(res.stdout)["Stacks"][0]

def owned(profile,name):
    s=stack(profile,name)
    if s:
        tags={t["Key"]:t["Value"] for t in s.get("Tags",[])}
        require(tags.get(TAG)==C["organization_id"], f"Refusing existing non-lab stack {name}")
    return s

def outputs(profile,name):
    s=owned(profile,name)
    require(s is not None and s["StackStatus"] in ("CREATE_COMPLETE","UPDATE_COMPLETE"), f"Stack not ready: {name}")
    return {x["OutputKey"]:x["OutputValue"] for x in s.get("Outputs",[])}

def deploy(profile,name,template,params=None,cap=None):
    owned(profile,name)
    args=["cloudformation","deploy","--stack-name",name,"--template-file",str(template),"--tags",f"{TAG}={C['organization_id']}","--no-fail-on-empty-changeset"]
    if cap: args+=["--capabilities",cap]
    if params: args+=["--parameter-overrides",*[f"{k}={v}" for k,v in params.items()]]
    aws(profile,*args)
    print(f"{name} deployed.")

def operator_params():
    return {"pTrustedPrincipalArns":C["trusted_principal_arn"]}

def tier1():
    verify_upstream()
    a=p("deploy")
    require(not owned(a,KB),"Tier 2 exists; do not revert operator parameters.")
    deploy(a,OP,UP/"templates/template-operator.yaml",operator_params(),"CAPABILITY_NAMED_IAM")
    arn=outputs(a,OP)["OperatorRoleArn"]
    print("Add this block manually to ~/.aws/config (do not overwrite existing profiles):")
    print(f"[profile {p('operator')}]\nrole_arn = {arn}\nsource_profile = {a}\nregion = {C['region']}")
    write_json(EVID/"tier1-outputs.json",{"operator":outputs(a,OP)})
    print("Operator reads its own account directly. No StackSet / delegated admin needed in this experimental setup.")

def assessment_role():
    # Optional: only if actual assessment specifically requires a same-account role.
    verify_upstream()
    a=p("deploy")
    arn=outputs(a,OP)["OperatorRoleArn"]
    template=UP/"templates/template.yaml"
    require(template.is_file() and template.stat().st_size<=51200,"Inspect official single-account template at release tag; cannot validate this file inline.")
    spec=data(a,"cloudformation","validate-template","--template-body","file://"+str(template.resolve()))
    parameters={x["ParameterKey"]:x for x in spec.get("Parameters",[])}
    require("pSraAgentRoleArn" in parameters,"Single-account template parameter differs; review release docs.")
    require(not any(k!="pSraAgentRoleArn" and "DefaultValue" not in v for k,v in parameters.items()),"Unexpected required parameters; review release docs.")
    deploy(a,ROLE,template,{"pSraAgentRoleArn":arn},"CAPABILITY_NAMED_IAM")

KB_MAP={"SRA_KNOWLEDGE_BASE_ID":"SraKnowledgeBaseId","SRA_KB_PROVENANCE_PARAMETER":"SraProvenanceParameterName","SRA_CONTENT_BUCKET":"SraKnowledgeBaseBucketName","SRA_KB_DATA_SOURCE_ID":"SraDataSourceId","SRA_KB_GUARDRAIL_ID":"SraGuardrailId","SRA_KB_GUARDRAIL_VERSION":"SraGuardrailVersion"}

def tier2():
    verify_upstream()
    a=p("deploy")
    outputs(a,OP)
    deploy(a,KB,UP/"templates/customer-knowledge-base.yaml", cap="CAPABILITY_IAM")
    o=outputs(a,KB)
    # The provenance parameter name starts with /; ARN requires parameter + path.
    parameter=o["SraProvenanceParameterName"]
    require(parameter.startswith("/"), "Unexpected provenance parameter name.")
    params=operator_params()|{"pKnowledgeBaseId":o["SraKnowledgeBaseId"],"pGuardrailId":o["SraGuardrailId"],"pGuardrailKeyId":o["SraGuardrailKeyId"],"pProvenanceParameterArn":f"arn:aws:ssm:{C['region']}:{C['account_id']}:parameter{parameter}"}
    # Record retained resources before updating the operator or uploading the corpus.
    write_json(EVID/"tier2-outputs.json",o)
    write_json(EVID/"kb-resources.json",data(a,"cloudformation","list-stack-resources","--stack-name",KB))
    deploy(a,OP,UP/"templates/template-operator.yaml",params,"CAPABILITY_NAMED_IAM")
    env=ENV|{"AWS_PROFILE":a,"AWS_REGION":C["region"],"AWS_DEFAULT_REGION":C["region"]}
    # aws login needs CRT in the isolated uv script environment, not in the shell's venv.
    try:
        run(["uv","run","--with","botocore[crt]","scripts/upload_corpus.py","--stack-name",KB,"--region",C["region"]],cwd=UP,env=env)
    except LabError as exc:
        raise LabError(f"{exc}\nKnowledge Base stack may remain deployed (charges may continue). Check the error and TROUBLESHOOTING.md before retrying tier2 --apply or cleaning up.") from exc
    print("Corpus ingestion complete. Check KB guidance in Kiro.")

def kiro(tier):
    identity("operator")
    env={"AWS_PROFILE":p("operator"),"AWS_REGION":C["region"]}
    if tier==2:
        o=outputs(p("deploy"),KB)
        env.update({k:o[v] for k,v in KB_MAP.items()});env["SRA_KB_REGION"]=C["region"]
    conf={"mcpServers":{"sra-agent":{"command":str(server_path()),"env":env}}}
    path=WORK/".kiro"/"settings"/"mcp.json"
    write_json(path,conf)
    print("Open this dedicated folder in Kiro and enable the workspace MCP server:",WORK)

def hub_status(profile):
    res=aws(profile,"securityhub","describe-hub",allow_error=True)
    if res.returncode==0: return {"state":"ENABLED","response":json.loads(res.stdout)}
    if "InvalidAccessException" in res.stderr and "not subscribed" in res.stderr.lower():
        return {"state":"NOT_SUBSCRIBED","error":res.stderr.strip()}
    return {"state":"UNKNOWN","error":res.stderr.strip()}

def collect(label):
    identity("deploy")
    w=p("deploy")
    doc={"timestamp":dt.datetime.now(dt.timezone.utc).isoformat(),"region":C["region"],"account":C["account_id"],"hub":hub_status(w)}
    if doc["hub"]["state"]=="ENABLED":
        res=aws(w,"securityhub","get-enabled-standards",allow_error=True)
        doc["securityhub_standards"]={"status":"ERROR","error":res.stderr.strip()} if res.returncode else {"status":"OK","response":json.loads(res.stdout)}
    for key,args in {"config_recorders":("configservice","describe-configuration-recorders"),"config_recorder_status":("configservice","describe-configuration-recorder-status"),"guardduty":("guardduty","list-detectors"),"trails":("cloudtrail","describe-trails","--no-include-shadow-trails")}.items():
        r=aws(w,*args,allow_error=True)
        doc[key]={"status":"ERROR","error":r.stderr.strip()} if r.returncode else {"status":"OK","response":json.loads(r.stdout)}
    path=EVID/label/"aws-facts.json"
    require(not path.exists(), f"Evidence already exists: {path}. Use a new label.")
    write_json(path,doc)
    print("Hub:",doc["hub"]["state"],"Evidence:",path)
    return doc

def repair():
    w=p("deploy")
    require((EVID/"before"/"aws-facts.json").exists(),"Collect baseline named before first.")
    baseline=json.loads((EVID/"before"/"aws-facts.json").read_text())
    require(baseline["account"]==C["account_id"] and baseline["region"]==C["region"] and baseline["hub"]["state"]=="NOT_SUBSCRIBED","Baseline does not establish the selected gap.")
    require((EVID/"tier2_before"/"sa3"/"findings.json").is_file() and (EVID/"tier2_before"/"sa3"/"user-stories.json").is_file(),"Archive grounded plan and findings as tier2_before before repair.")
    require(hub_status(w)["state"]=="NOT_SUBSCRIBED","Hub is already enabled or state unknown. Stop; never disable to create a gap.")
    require(owned(w,REPAIR) is None,"Repair stack already exists.")
    deploy(w,REPAIR,ROOT/"templates"/"repair-securityhub.yaml")
    require(hub_status(w)["state"]=="ENABLED","Hub not yet confirmed enabled. Recheck after propagation.")

def archive(label):
    dest=EVID/label/"sa3"
    require(not dest.exists(),"Archive exists; use a new label.")
    state=WORK/".sra"
    require(state.is_dir(),"No .sra directory; check Kiro working directory.")
    require((state/"findings.json").is_file(),"findings.json missing. Complete the assessment before archiving.")
    dest.mkdir(parents=True)
    for name in ("context.json","findings.json","user-stories.json","activity-log.jsonl","metrics.jsonl"):
        f=state/name
        if f.is_file(): shutil.copy2(f,dest/name)
    for f in WORK.glob("sra-*"):
        if f.is_file() and f.suffix in (".json",".csv",".md"): shutil.copy2(f,dest/f.name)
    require((dest/"findings.json").exists(),"findings.json missing. Assessment may not have completed.")
    print("Archived private evidence:",dest)

def compare():
    def facts(label):
        f=EVID/label/"aws-facts.json"
        require(f.is_file(),f"Missing {label} facts")
        return json.loads(f.read_text())
    before,after=facts("before"),facts("after")
    require(all(x["account"]==C["account_id"] and x["region"]==C["region"] for x in (before,after)),"Facts scope mismatch.")
    fields=("hub","securityhub_standards","config_recorders","config_recorder_status","guardduty","trails")
    changed={k:{"before":before.get(k),"after":after.get(k)} for k in fields if before.get(k)!=after.get(k)}
    report={"scope":{"account":C["account_id"],"region":C["region"]},"before_time":before["timestamp"],"after_time":after["timestamp"],"hub_before":before["hub"]["state"],"hub_after":after["hub"]["state"],"changed_fields":changed,"note":"Raw API comparison only. Dynamic timestamps/errors can differ. Compare SA3 check IDs and plan references manually; do not treat a Hub enablement as SRA compliance."}
    write_json(EVID/"facts-diff.json",report)
    print("Hub:",report["hub_before"],"->",report["hub_after"])
    print("Changed raw API fields:",", ".join(changed) or "none")
    print("Review evidence/facts-diff.json; no automatic SRA verdict.")

def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=["bootstrap","preflight","tier1","tier2","kiro1","kiro2","collect","repair","archive","compare","assessment-role"])
    ap.add_argument("--label",default="before")
    ap.add_argument("--apply",action="store_true",help="Required for AWS changes; use ONLY dedicated lab.")
    args=ap.parse_args()
    load()
    require(re.fullmatch(r"[a-zA-Z0-9_-]+",args.label),"Invalid evidence label.")
    if args.action=="bootstrap": bootstrap(); return
    if args.action=="archive": archive(args.label); return
    if args.action=="compare": compare(); return
    require(shutil.which("aws"),"Install AWS CLI v2.")
    if args.action in ("tier1","tier2","repair","assessment-role"):
        require(args.apply,"AWS changes require --apply after confirming dedicated lab.")
    preflight()
    if args.action=="tier1":tier1()
    elif args.action=="assessment-role":assessment_role()
    elif args.action=="tier2":tier2()
    elif args.action=="kiro1":kiro(1)
    elif args.action=="kiro2":kiro(2)
    elif args.action=="collect":collect(args.label)
    elif args.action=="repair":repair()

if __name__=="__main__":
    try: main()
    except (LabError,KeyError,ValueError,OSError) as exc:
        print("STOP:",exc,file=sys.stderr);sys.exit(1)
