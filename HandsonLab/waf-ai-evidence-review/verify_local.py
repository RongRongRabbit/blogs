import json
from common import ROOT
from src.app import handler
from verify import config_facts
if __name__=="__main__":
    event=json.loads((ROOT/"cases/Q2/scope.json").read_text())["request"]
    result=handler(event)
    assert result["statusCode"]==200 and json.loads(result["body"])["mode"]=="maintenance"
    print("Local handler:",result)
    print("Case | rule matches | associated | action | blocked by static config")
    for case in ("Q1","Q2","Q3","Q4"):
        sources={"src/app.py":(ROOT/"src/app.py").read_text(),**{f:(ROOT/"cases"/case/f).read_text() for f in ("infra.json","scope.json")}}
        facts=config_facts(sources)
        print(case, facts["request_matches_rule"], facts["waf_associated"], facts["action"], facts["request_blocked_by_config"])
    print("Static predictions only. No AWS deployment, WAF runtime test, or model invocation.")
