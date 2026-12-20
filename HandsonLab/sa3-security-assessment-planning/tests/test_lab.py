import json, pathlib, subprocess, sys, tempfile, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import lab

class TestSingleAccount(unittest.TestCase):
    def setUp(self):
        lab.C={"region":"ap-northeast-1","account_id":"100000000001","deploy_profile":"d","operator_profile":"o","organization_id":"o-abcdefghij","trusted_principal_arn":"arn:aws:iam::100000000001:role/test"}
    def mock_response(self,code=0,out="",err=""):
        return subprocess.CompletedProcess([],code,out,err)
    def test_absent_hub(self):
        with patch.object(lab,"aws",return_value=self.mock_response(1,err="InvalidAccessException: Account is not subscribed to AWS Security Hub")):
            self.assertEqual(lab.hub_status("d")["state"],"NOT_SUBSCRIBED")
    def test_denied_unknown(self):
        with patch.object(lab,"aws",return_value=self.mock_response(1,err="AccessDeniedException")):
            self.assertEqual(lab.hub_status("d")["state"],"UNKNOWN")
    def test_enabled(self):
        with patch.object(lab,"aws",return_value=self.mock_response(out='{"HubArn":"example"}')):
            self.assertEqual(lab.hub_status("d")["state"],"ENABLED")
    def test_invalidaccess_not_absent(self):
        with patch.object(lab,"aws",return_value=self.mock_response(1,err="InvalidAccessException: not authorized")):
            self.assertEqual(lab.hub_status("d")["state"],"UNKNOWN")
    def test_wrong_account(self):
        with patch.object(lab,"data",return_value={"Account":"999999999999","Arn":"wrong"}):
            with self.assertRaises(lab.LabError):lab.identity("deploy")
    def test_root_refused(self):
        with patch.object(lab,"data",return_value={"Account":lab.C["account_id"],"Arn":"arn:aws:iam::100000000001:root"}):
            with self.assertRaises(lab.LabError):lab.identity("deploy")
    def test_wrong_operator_role(self):
        with patch.object(lab,"data",return_value={"Account":lab.C["account_id"],"Arn":"arn:aws:sts::100000000001:assumed-role/Admin/user"}):
            with self.assertRaises(lab.LabError):lab.identity("operator")
    def test_assumed_operator(self):
        expected={"Account":lab.C["account_id"],"Arn":"arn:aws:sts::100000000001:assumed-role/SraAgentOperatorRole/user"}
        with patch.object(lab,"data",return_value=expected):
            self.assertEqual(lab.identity("operator"),expected)
    def test_nonlab_stack_refused(self):
        with patch.object(lab,"stack",return_value={"Tags":[]}):
            with self.assertRaises(lab.LabError):lab.owned("d",lab.OP)
    def org_data(self):
        return {"Organization":{"Id":lab.C["organization_id"],"MasterAccountId":lab.C["account_id"],"FeatureSet":"ALL"}}
    def test_one_account(self):
        with tempfile.TemporaryDirectory() as d,patch.object(lab,"EVID",pathlib.Path(d)),patch.object(lab,"identity",return_value={}),patch.object(lab,"data",side_effect=[self.org_data(),{"Accounts":[{"Id":lab.C["account_id"],"State":"ACTIVE"}]}]):
            lab.preflight()
            self.assertTrue((pathlib.Path(d)/"preflight.json").is_file())
    def test_extra_member_refused(self):
        with patch.object(lab,"identity",return_value={}),patch.object(lab,"data",side_effect=[self.org_data(),{"Accounts":[{"Id":lab.C["account_id"],"State":"ACTIVE"},{"Id":"999999999999","State":"ACTIVE"}]}]):
            with self.assertRaises(lab.LabError):lab.preflight()
    def test_member_refused(self):
        o=self.org_data();o["Organization"]["MasterAccountId"]="999999999999"
        with patch.object(lab,"identity",return_value={}),patch.object(lab,"data",return_value=o):
            with self.assertRaises(lab.LabError):lab.preflight()
    def test_management_param_omitted(self):
        self.assertNotIn("pManagementAccountId",lab.operator_params())
    def baseline(self,e,with_plan=True):
        (e/"before").mkdir()
        (e/"before"/"aws-facts.json").write_text(json.dumps({"account":lab.C["account_id"],"region":lab.C["region"],"hub":{"state":"NOT_SUBSCRIBED"}}))
        if with_plan:
            p=e/"tier2_before"/"sa3"
            p.mkdir(parents=True)
            for f in ("findings.json","user-stories.json"):(p/f).write_text("{}")
    def test_existing_hub_not_repaired(self):
        with tempfile.TemporaryDirectory() as d:
            e=pathlib.Path(d);self.baseline(e)
            with patch.object(lab,"EVID",e),patch.object(lab,"hub_status",return_value={"state":"ENABLED"}),patch.object(lab,"deploy") as deploy:
                with self.assertRaises(lab.LabError):lab.repair()
                deploy.assert_not_called()
    def test_no_plan_no_repair(self):
        with tempfile.TemporaryDirectory() as d:
            e=pathlib.Path(d);self.baseline(e,False)
            with patch.object(lab,"EVID",e),patch.object(lab,"deploy") as deploy:
                with self.assertRaises(lab.LabError):lab.repair()
                deploy.assert_not_called()
    def test_missing_baseline(self):
        with tempfile.TemporaryDirectory() as d,patch.object(lab,"EVID",pathlib.Path(d)),patch.object(lab,"deploy") as deploy:
            with self.assertRaises(lab.LabError):lab.repair()
            deploy.assert_not_called()
    def test_compare(self):
        with tempfile.TemporaryDirectory() as d,patch.object(lab,"EVID",pathlib.Path(d)):
            for phase,state in [("before","NOT_SUBSCRIBED"),("after","ENABLED")]:
                lab.write_json(pathlib.Path(d)/phase/"aws-facts.json",{"account":lab.C["account_id"],"region":lab.C["region"],"timestamp":phase,"hub":{"state":state}})
            lab.compare()
            report=json.loads((pathlib.Path(d)/"facts-diff.json").read_text())
            self.assertEqual(report["hub_after"],"ENABLED")
            self.assertIn("hub",report["changed_fields"])
    def test_tier1_kiro_no_management_skip(self):
        with tempfile.TemporaryDirectory() as d,patch.object(lab,"WORK",pathlib.Path(d)),patch.object(lab,"identity"),patch.object(lab,"server_path",return_value=pathlib.Path("/tmp/sra-agent-mcp")):
            lab.kiro(1)
            cfg=json.loads((pathlib.Path(d)/".kiro/settings/mcp.json").read_text())
            env=cfg["mcpServers"]["sra-agent"]["env"]
            self.assertNotIn("SRA_AGENT_MANAGEMENT_ROLE",env)
            self.assertNotIn("SRA_KNOWLEDGE_BASE_ID",env)
    def kb_outputs(self):
        return {"SraKnowledgeBaseId":"kb-example","SraGuardrailId":"guardrail-example",
                "SraGuardrailKeyId":"key-example","SraProvenanceParameterName":"/sra/example/corpus-provenance"}
    def test_tier2_upload_has_crt_and_deploy_profile(self):
        with tempfile.TemporaryDirectory() as d, patch.object(lab,"EVID",pathlib.Path(d)), patch.object(lab,"verify_upstream"), patch.object(lab,"outputs",side_effect=[{},self.kb_outputs()]), patch.object(lab,"deploy"), patch.object(lab,"data",return_value={"StackResourceSummaries":[]}), patch.object(lab,"run") as run:
            lab.tier2()
            args=run.call_args.args[0]
            self.assertEqual(args,["uv","run","--with","botocore[crt]","scripts/upload_corpus.py","--stack-name",lab.KB,"--region",lab.C["region"]])
            self.assertEqual(run.call_args.kwargs["env"]["AWS_PROFILE"],lab.C["deploy_profile"])
            self.assertEqual(run.call_args.kwargs["env"]["AWS_REGION"],lab.C["region"])
            self.assertEqual(run.call_args.kwargs["cwd"],lab.UP)
            self.assertTrue((pathlib.Path(d)/"kb-resources.json").is_file())
    def test_tier2_upload_failure_keeps_cleanup_evidence(self):
        with tempfile.TemporaryDirectory() as d, patch.object(lab,"EVID",pathlib.Path(d)), patch.object(lab,"verify_upstream"), patch.object(lab,"outputs",side_effect=[{},self.kb_outputs()]), patch.object(lab,"deploy"), patch.object(lab,"data",return_value={"StackResourceSummaries":[]}), patch.object(lab,"run",side_effect=lab.LabError("Command failed: 1")):
            with self.assertRaisesRegex(lab.LabError,"charges may continue"):
                lab.tier2()
            self.assertTrue((pathlib.Path(d)/"tier2-outputs.json").is_file())
            self.assertTrue((pathlib.Path(d)/"kb-resources.json").is_file())
    def test_tier2_operator_failure_keeps_cleanup_evidence(self):
        with tempfile.TemporaryDirectory() as d, patch.object(lab,"EVID",pathlib.Path(d)), patch.object(lab,"verify_upstream"), patch.object(lab,"outputs",side_effect=[{},self.kb_outputs()]), patch.object(lab,"deploy",side_effect=[None,lab.LabError("Operator update failed")]), patch.object(lab,"data",return_value={"StackResourceSummaries":[]}), patch.object(lab,"run") as run:
            with self.assertRaisesRegex(lab.LabError,"Operator update failed"):
                lab.tier2()
            run.assert_not_called()
            self.assertTrue((pathlib.Path(d)/"tier2-outputs.json").is_file())
            self.assertTrue((pathlib.Path(d)/"kb-resources.json").is_file())
    def test_archive_missing_findings_can_retry(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            work=root/"agent-workspace"
            state=work/".sra"
            state.mkdir(parents=True)
            with patch.object(lab,"WORK",work),patch.object(lab,"EVID",root/"evidence"):
                with self.assertRaisesRegex(lab.LabError,"findings.json missing"):
                    lab.archive("tier1")
                self.assertFalse((root/"evidence"/"tier1"/"sa3").exists())
                (state/"findings.json").write_text("{}")
                (work/"sra-reassessment.md").write_text("# example")
                lab.archive("tier1")
                self.assertTrue((root/"evidence"/"tier1"/"sa3"/"findings.json").is_file())
                self.assertTrue((root/"evidence"/"tier1"/"sa3"/"sra-reassessment.md").is_file())
                with self.assertRaisesRegex(lab.LabError,"Archive exists"):
                    lab.archive("tier1")
if __name__=="__main__":unittest.main()
