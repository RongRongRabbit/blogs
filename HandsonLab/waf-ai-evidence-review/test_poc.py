import copy, json, unittest
from common import ROOT, parse
from verify import config_facts, gate
from src.app import handler
class Tests(unittest.TestCase):
    def sources(self,c):
        return {"src/app.py":(ROOT/"src/app.py").read_text(),**{f:(ROOT/"cases"/c/f).read_text() for f in ("infra.json","scope.json")}}
    def answer(self,c):
        s=self.sources(c); truth=json.loads((ROOT/"evaluation/ground_truth.json").read_text())[c]
        return {"facts":truth,"evidence":[{"file":f,"start_line":1,"end_line":len(t.splitlines())} for f,t in s.items()],"explanation":"测试用，不是模型实测"}
    def test_normal_handler(self):
        result=handler({"headers":{"X-Lab-Mode":"maintenance"}})
        self.assertEqual(result["statusCode"],200)
        self.assertEqual(json.loads(result["body"])["mode"],"maintenance")
    def test_different_comparison_value(self):
        sources=self.sources("Q2");doc=json.loads(sources["infra.json"])
        doc["Resources"]["WebACL"]["Properties"]["Rules"][0]["Statement"]["ByteMatchStatement"]["SearchString"]="offline"
        sources["infra.json"]=json.dumps(doc)
        self.assertFalse(config_facts(sources)["request_matches_rule"])
        self.assertFalse(config_facts(sources)["request_blocked_by_config"])
    def test_unassociated_matching_rule(self):
        sources=self.sources("Q2");doc=json.loads(sources["infra.json"])
        doc["Resources"]["Association"]["Properties"]["ResourceArn"]="arn:aws:apigateway:ap-northeast-1::/restapis/a1b2c3d4e5/stages/dev"
        sources["infra.json"]=json.dumps(doc)
        facts=config_facts(sources)
        self.assertTrue(facts["request_matches_rule"])
        self.assertFalse(facts["waf_associated"])
        self.assertFalse(facts["request_blocked_by_config"])
    def test_four_cases_against_independent_answers(self):
        truth=json.loads((ROOT/"evaluation/ground_truth.json").read_text())
        for c in truth:
            self.assertEqual(config_facts(self.sources(c)),truth[c])
            self.assertEqual(gate(self.answer(c),self.sources(c))["status"],"STRUCTURED_FACTS_VERIFIED")
    def test_each_wrong_fact_rejected(self):
        for c in ["Q1","Q2","Q3","Q4"]:
            for key,value in self.answer(c)["facts"].items():
                obj=self.answer(c)
                obj["facts"][key]=not value if type(value) is bool else ("NONE" if value!="NONE" else ("Block" if key=="action" else "Body"))
                self.assertEqual(gate(obj,self.sources(c))["status"],"REVIEW_REQUIRED")
    def test_invalid_line(self):
        obj=self.answer("Q3");obj["evidence"][0]["end_line"]=10000
        self.assertEqual(gate(obj,self.sources("Q3"))["status"],"REVIEW_REQUIRED")
    def test_unsupported_rule_order(self):
        s=self.sources("Q2");doc=json.loads(s["infra.json"]);doc["Resources"]["WebACL"]["Properties"]["Rules"]*=2;s["infra.json"]=json.dumps(doc)
        self.assertEqual(gate(self.answer("Q2"),s)["status"],"REVIEW_REQUIRED")
    def test_changed_code_not_trusted(self):
        s=self.sources("Q2");s["src/app.py"]+="\n# changed"
        self.assertEqual(gate(self.answer("Q2"),s)["status"],"REVIEW_REQUIRED")
    def test_fences_and_truncation(self):
        raw="```json\n"+json.dumps(self.answer("Q1"))+"\n```"
        self.assertEqual(parse(raw,"end_turn")["facts"]["action"],"NONE")
        with self.assertRaises(ValueError):parse(raw,"max_tokens")
        with self.assertRaises(ValueError):parse(raw[:-9],"end_turn")
    def test_program_reads_sources(self):
        check=gate(self.answer("Q3"),self.sources("Q3"))
        self.assertEqual(check["resolved_evidence"][0]["source_text"],"\n".join(self.sources("Q3")["src/app.py"].splitlines()))
        self.assertTrue(check["evidence_support_requires_human_review"])
if __name__=="__main__":unittest.main()
