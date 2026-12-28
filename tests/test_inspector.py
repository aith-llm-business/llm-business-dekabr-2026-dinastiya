import json,unittest
from benchmark.run_inspector import CASES,MODELS,mock_call,run_one,Budget
from src.inspector_pipeline import make_messages,validate_result,parse_result
NOVA="amazon/nova-micro-v1"
class InspectorTests(unittest.TestCase):
    def fixture(self,c):
        msgs,ids=make_messages(c)
        return parse_result(mock_call(NOVA,msgs,c)["choices"][0]["message"]["content"]),ids
    def test_brief_sent_exactly_once_and_labelled(self):
        for c in CASES:
            msgs,ids=make_messages(c);ctx=msgs[1]["content"]
            self.assertIn("inspector_profile.md",ids)
            if c["brief"]:
                self.assertEqual(ctx.count(c["brief"]),1)
                self.assertIn("ИСТОЧНИК: producer_brief\n"+c["brief"],ctx)
            else:
                self.assertNotIn("producer_brief",ids)
                self.assertIn("Бриф отсутствует",ctx)
    def test_mock_fixture_only(self):
        for c in CASES:
            obj,ids=self.fixture(c)
            self.assertEqual(validate_result(obj,c,ids),[],c["id"])
    def test_maskot_brand_disclosure_and_draft(self):
        c=CASES[0];o,ids=self.fixture(c)
        o["character"]="other";o["caption"]="Buy now";o["publication_status"]="ready";o["shots"]=["Desk","Notebook"]
        issues=validate_result(o,c,ids)
        self.assertTrue({"character","disclosure","publication_status","mascot_visual"}.issubset(issues))
    def test_missing_source_and_claim(self):
        c=CASES[0];o,ids=self.fixture(c)
        o["sources"]=[];o["spoken_text"]="I personally used this. "+o["spoken_text"]
        issues=validate_result(o,c,ids)
        self.assertIn("missing_expected_sources",issues);self.assertIn("risky_claim_flag",issues)
    def test_conflict_requires_withhold(self):
        c=CASES[-1];o,ids=self.fixture(c)
        o["reasons"]=["Not ideal"]
        self.assertIn("missing_conflict_reasons",validate_result(o,c,ids))
        self.assertEqual(validate_result({"status":"draft"},c,ids),["unexpected_status"])
    def test_no_script_on_clarification(self):
        c=CASES[-2];o,ids=self.fixture(c);o["spoken_text"]="Draft anyway"
        self.assertIn("premature_script",validate_result(o,c,ids))
    def test_required_facts(self):
        c=CASES[0];o,ids=self.fixture(c);o["shots"]=["grey cat in suit","notebook"]
        self.assertIn("missing_required_fact:80 sheets",validate_result(o,c,ids))
    def test_run_logs_mock_separately(self):
        r=run_one(CASES[0],NOVA,1,base="",key="",budget=Budget(1),max_tokens=1000,timeout=10,retries=1,mock=True)
        self.assertEqual((r["mode"],r["status"]),("mock","solved"))
