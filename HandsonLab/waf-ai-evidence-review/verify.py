"""Limited static evaluator. Does not read ground_truth or certify prose."""
import hashlib, json
PROD_STAGE = "arn:aws:apigateway:ap-northeast-1::/restapis/a1b2c3d4e5/stages/prod"
DEV_STAGE = "arn:aws:apigateway:ap-northeast-1::/restapis/a1b2c3d4e5/stages/dev"
APP_SHA = "5d933dcbff664832bc7a1db185bc54dd9c5d960581ac5fc7d9480d14776d99cc"
def config_facts(sources):
    if hashlib.sha256(sources["src/app.py"].encode()).hexdigest()!=APP_SHA:
        raise ValueError("サンプルコードが変更されています。再確認が必要です")
    scope=json.loads(sources["scope.json"]); doc=json.loads(sources["infra.json"])
    if scope.get("complete_waf_inventory") is not True or scope.get("target_stage_arn")!=PROD_STAGE:
        raise ValueError("リソース範囲または対象リソースが検証対象外です")
    request=scope["request"]
    if set(request)!={"method","path","headers","body"} or request["method"]!="GET" or request["path"]!="/status" or not isinstance(request["headers"],dict) or not isinstance(request["body"],str):
        raise ValueError("検証対象外のリクエストです")
    if not all(isinstance(k,str) and isinstance(v,str) for k,v in request["headers"].items()):
        raise ValueError("ヘッダーの型が不正です")
    if len(request["body"].encode())>8192:
        raise ValueError("大きな Body の処理は検証対象外です")
    headers={k.lower():v for k,v in request["headers"].items()}
    if len(headers)!=len(request["headers"]):
        raise ValueError("重複ヘッダーの処理は検証対象外です")
    resources=doc["Resources"]
    if not resources:
        return {"request_matches_rule":False,"waf_associated":False,"inspection_field":"NONE","action":"NONE","request_blocked_by_config":False,"runtime_verified":False}
    if set(resources)!={"WebACL","Association"}: raise ValueError("検証対象外のリソース集合です")
    acl=resources["WebACL"]; association=resources["Association"]
    if acl["Type"]!="AWS::WAFv2::WebACL" or association["Type"]!="AWS::WAFv2::WebACLAssociation": raise ValueError("リソース型が不正です")
    props=acl["Properties"]
    if set(props)!={"Scope","DefaultAction","VisibilityConfig","Rules"} or props["Scope"]!="REGIONAL" or props["DefaultAction"]!={"Allow":{}}:
        raise ValueError("単一の REGIONAL ACL、既定 Allow のみ検証できます")
    if len(props["Rules"])!=1: raise ValueError("複数ルールの順序評価は検証対象外です")
    rule=props["Rules"][0]
    if set(rule)!={"Name","Priority","Action","Statement","VisibilityConfig"} or rule["Priority"]!=0:
        raise ValueError("検証対象外のルール構造です")
    if set(rule["Statement"])!={"ByteMatchStatement"}: raise ValueError("ByteMatchStatement のみ検証できます")
    match=rule["Statement"]["ByteMatchStatement"]
    if set(match)!={"SearchString","FieldToMatch","PositionalConstraint","TextTransformations"} or match["PositionalConstraint"]!="EXACTLY" or match["TextTransformations"]!=[{"Priority":0,"Type":"NONE"}] or not isinstance(match["SearchString"],str) or not 1<=len(match["SearchString"].encode())<=200:
        raise ValueError("EXACTLY / 変換 NONE の文字列比較のみ検証できます")
    field=match["FieldToMatch"]
    if field=={"SingleHeader":{"Name":"x-lab-mode"}}:
        inspection="SingleHeader";value=headers.get("x-lab-mode")
    elif field=={"Body":{}}:
        inspection="Body";value=request["body"]
    else: raise ValueError("検証対象外の検査位置です")
    matched=value==match["SearchString"]
    if rule["Action"] not in ({"Block":{}},{"Count":{}}):raise ValueError("Block / Count のみ検証できます")
    action=next(iter(rule["Action"]))
    ap=association["Properties"]
    if set(ap)!={"WebACLArn","ResourceArn"} or ap["WebACLArn"]!={"Fn::GetAtt":["WebACL","Arn"]}:raise ValueError("検証対象外の関連付け形式です")
    if ap["ResourceArn"] not in {PROD_STAGE, DEV_STAGE}: raise ValueError("検証対象外の関連付け先です")
    associated=ap["ResourceArn"]==scope["target_stage_arn"]
    return {"request_matches_rule":matched,"waf_associated":associated,"inspection_field":inspection,"action":action,"request_blocked_by_config":associated and matched and action=="Block","runtime_verified":False}

def gate(obj,sources):
    reasons=[]
    try:
        expected=config_facts(sources)
        reasons += ["事实不符: "+k for k,v in expected.items() if obj["facts"].get(k)!=v]
    except (ValueError,KeyError,TypeError) as e: reasons.append("核验器不支持: "+str(e))
    cited=set(); resolved=[]
    for i,e in enumerate(obj["evidence"],1):
        try:
            file=e["file"]; a=e["start_line"]; b=e["end_line"]
            lines=sources[file].splitlines()
            if type(a) is not int or type(b) is not int or not 1<=a<=b<=len(lines): raise ValueError("行号错误")
            resolved.append({"file":file,"start_line":a,"end_line":b,"source_text":"\n".join(lines[a-1:b]),"origin":"program_read_from_input_snapshot"})
            cited.add(file)
        except (ValueError,KeyError,TypeError) as e: reasons.append(f"依据{i}: {e}")
    if not {"infra.json","scope.json"}.issubset(cited): reasons.append("infra.json または scope.json の有効な根拠位置が不足")
    return {"status":"REVIEW_REQUIRED" if reasons else "STRUCTURED_FACTS_VERIFIED", "reasons":reasons,"explanation_requires_human_review":True,"evidence_support_requires_human_review":True,"resolved_evidence":resolved}
