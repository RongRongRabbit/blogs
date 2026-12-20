import argparse, hashlib, json, os, random, shlex, shutil
from datetime import datetime, timezone
from common import ROOT, COMMON, parse, ResponseStopped

def load_env():
    existing=[p for p in (ROOT/"env",ROOT/".env") if p.is_file()]
    if len(existing)>1: raise ValueError("env と .env はどちらか一方だけ使用してください")
    if not existing: return
    for line in existing[0].read_text().splitlines():
        line=line.strip()
        if not line or line.startswith("#"): continue
        if line.startswith("export "): line=line[7:]
        key,sep,value=line.partition("="); key=key.strip(); parsed=shlex.split(value,comments=True)
        if not sep or key not in {"MODEL_ID","AWS_PROFILE","AWS_REGION"} or len(parsed)!=1: raise ValueError("env の形式が正しくありません")
        os.environ.setdefault(key,parsed[0])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--groups",nargs="+",choices=list("AB"),default=list("AB"))
    p.add_argument("--cases",nargs="+",choices=["Q1","Q2","Q3","Q4"],default=["Q4"])
    p.add_argument("--repeats",type=int,default=1)
    p.add_argument("--max-tokens",type=int,default=4096)
    p.add_argument("--temperature",type=float,default=0.0)
    p.add_argument("--omit-temperature",action="store_true")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--dry-run",action="store_true")
    args=p.parse_args()
    if args.repeats<1 or args.max_tokens<1 or len(set(args.groups))!=len(args.groups) or len(set(args.cases))!=len(args.cases): p.error("回数は正の値とし、グループ・ケースを重複させないでください")
    try: load_env()
    except ValueError as e: p.error(str(e))
    model=os.environ.get("MODEL_ID","")
    if not args.dry_run and not model: p.error("env に MODEL_ID を設定してください")
    config={"maxTokens":args.max_tokens}
    if not args.omit_temperature: config["temperature"]=args.temperature
    order=[(g,c,n) for g in args.groups for c in args.cases for n in range(1,args.repeats+1)]
    random.Random(args.seed).shuffle(order)
    out=ROOT/"results-stage"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ");out.mkdir(parents=True)
    manifest={"experiment":"waf-stage-association-v1","dryRun":args.dry_run,"modelId":model,"region":os.environ.get("AWS_REGION","us-east-1"),"inferenceConfig":config,"runOrder":order,"seed":args.seed}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    shutil.copyfile(ROOT/"evaluation/ground_truth.json",out/"ground_truth.json")
    requests=[]
    for g,c,n in order:
        sources={"src/app.py":(ROOT/"src/app.py").read_text(),**{f:(ROOT/"cases"/c/f).read_text() for f in ("infra.json","scope.json")}}
        material="\n\n".join("FILE "+f+"\n"+"\n".join(f"{i}: {s}" for i,s in enumerate(t.splitlines(),1)) for f,t in sources.items())
        request={"modelId":model,"system":[{"text":COMMON+"\n"+(ROOT/"prompts"/(g+".md")).read_text()}],"messages":[{"role":"user","content":[{"text":material}]}],"inferenceConfig":config}
        prefix=out/f"{g}-{c}-{n}"
        prefix.with_suffix(".sources.json").write_text(json.dumps(sources,ensure_ascii=False,indent=2))
        prefix.with_suffix(".request.json").write_text(json.dumps(request,ensure_ascii=False,indent=2))
        prefix.with_suffix(".hashes.json").write_text(json.dumps({f:hashlib.sha256(t.encode()).hexdigest() for f,t in sources.items()},indent=2))
        requests.append((prefix,request))
    print(f"結果ディレクトリ: {out}\n予定呼び出し回数: {len(order)}; dryRun: {args.dry_run}",flush=True)
    if args.dry_run: return
    import boto3, botocore
    from botocore.config import Config
    manifest.update(boto3Version=boto3.__version__,botocoreVersion=botocore.__version__)
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    client=boto3.client("bedrock-runtime",region_name=manifest["region"],config=Config(retries={"total_max_attempts":1},read_timeout=300))
    for prefix,request in requests:
        try: response=client.converse(**request)
        except Exception as e:
            prefix.with_suffix(".api-error.txt").write_text(str(e)); print("APIエラーのため後続の呼び出しを中止します",flush=True); raise
        prefix.with_suffix(".response.json").write_text(json.dumps(response,ensure_ascii=False,indent=2,default=str))
        raw="\n".join(b["text"] for b in response.get("output",{}).get("message",{}).get("content",[]) if "text" in b)
        prefix.with_suffix(".txt").write_text(raw)
        try:
            obj=parse(raw,response.get("stopReason")); prefix.with_suffix(".parsed.json").write_text(json.dumps(obj,ensure_ascii=False,indent=2)); status="JSON OK"
        except ResponseStopped as e:
            prefix.with_suffix(".stop-error.txt").write_text(str(e))
            status={"content_filtered":"CONTENT_FILTERED: コンテンツフィルタリング", "max_tokens":"TRUNCATED: 出力打ち切り", "guardrail_intervened":"GUARDRAIL_INTERVENED"}.get(e.reason,"STOPPED: "+str(e.reason))
        except (ValueError,TypeError) as e:
            prefix.with_suffix(".format-error.txt").write_text(str(e)); status="JSON_FORMAT_ERROR: "+str(e)
        print(prefix.name+": "+status,flush=True)
    print(f"python3 evaluate.py {out}")
if __name__=="__main__": main()
