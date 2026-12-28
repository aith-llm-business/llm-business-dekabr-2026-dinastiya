import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from benchmark.run import CASES, MODELS, Budget, run_one, usage_fields, mock_call
from benchmark.analyze import quantile, summarize, server_calc
from src.script_pipeline import make_messages, parse_result, validate_result

NOVA="amazon/nova-micro-v1"
OSS="openai/gpt-oss-20b"

class Checkpoint3Tests(unittest.TestCase):
    def test_existing_original_queries_preserved(self):
        from evaluate import TEST_CASES
        self.assertEqual([x["query"] for x in CASES[:5]], [x["query"] for x in TEST_CASES])
    def test_context_and_advert_modes(self):
        for c in CASES:
            msgs,ids=make_messages(c)
            self.assertIn("blogger_profile.md",ids)
            self.assertIn("content_rules.md",ids)
            self.assertTrue(set(c["sources"]).issubset(ids))
        self.assertIn("Бриф отсутствует",make_messages(CASES[6])[0][1]["content"])
        self.assertIn("producer_brief",make_messages(CASES[7])[1])
    def test_valid_draft_and_clarification(self):
        for c in CASES:
            msgs,ids=make_messages(c)
            obj=parse_result(mock_call(NOVA,msgs,c)["choices"][0]["message"]["content"])
            self.assertEqual(validate_result(obj,c,ids),[])
    def test_reject_invented_source(self):
        c=CASES[0]; msgs,ids=make_messages(c)
        obj=parse_result(mock_call(NOVA,msgs,c)["choices"][0]["message"]["content"])
        obj["sources"].append("fake.md")
        self.assertIn("invalid_source",validate_result(obj,c,ids))
    def test_reject_short_script(self):
        c=CASES[0]; msgs,ids=make_messages(c)
        obj=parse_result(mock_call(NOVA,msgs,c)["choices"][0]["message"]["content"])
        obj["spoken_text"]="Too short."
        self.assertIn("spoken_word_count",validate_result(obj,c,ids))
    def test_clarify_not_script(self):
        c=CASES[6]; _,ids=make_messages(c)
        self.assertIn("unexpected_status",validate_result({"status":"draft"},c,ids))
    def test_fenced_json(self):
        self.assertEqual(parse_result('```json\n{"status":"clarify"}\n```'),{"status":"clarify"})
    def test_usage_dont_double_count_reasoning(self):
        u=usage_fields({"usage":{"prompt_tokens":50,"completion_tokens":30,"total_tokens":80,"prompt_tokens_details":{"cached_tokens":10},"completion_tokens_details":{"reasoning_tokens":8},"cost":0.001}})
        self.assertEqual(u["input_tokens"]+u["output_tokens"],80)
        self.assertEqual(u["reasoning_tokens"],8)
    def test_missing_usage_is_null(self):
        self.assertIsNone(usage_fields({})["cost_usd"])
        self.assertIsNone(usage_fields({})["input_tokens"])
    def test_budget_reservations_atomic(self):
        b=Budget(1,.1)
        self.assertTrue(b.reserve(.8))
        self.assertFalse(b.reserve(.2))
        b.settle(.8,.3)
        self.assertAlmostEqual(b.spent,.4)
        self.assertTrue(b.reserve(.5))
        b.settle(.5,None)
        self.assertAlmostEqual(b.spent,.9)
    def test_mock_run_is_labelled(self):
        r=run_one(CASES[0],NOVA,1,base="",key="",budget=Budget(1),max_tokens=650,timeout=10,retries=1,mock=True)
        self.assertEqual((r["mode"],r["status"],r["n_calls"]),("mock","solved",1))
    @patch("benchmark.run.time.sleep",return_value=None)
    @patch("benchmark.run.call_api")
    def test_retry_trace_retains_unknown_cost(self,api,_):
        c=CASES[0]; msgs,_=make_messages(c)
        response=mock_call(NOVA,msgs,c);response["usage"]["cost"]=0.01
        api.side_effect=[HTTPError("https://disputa.ru",503,"error",{},None),response]
        r=run_one(c,NOVA,1,base="",key="",budget=Budget(1),max_tokens=650,timeout=10,retries=1)
        self.assertEqual((r["status"],r["n_calls"]),("solved",2))
        self.assertEqual(r["known_cost_usd"],.01)
        self.assertIsNone(r["cost_usd"])
        self.assertIsNone(r["total_tokens"])
    def test_quantile_r7(self):
        self.assertEqual(quantile([1,2,3,None,4],.5),2.5)
        self.assertAlmostEqual(quantile([1,2,3,4],.95),3.85)
        self.assertIsNone(quantile([None],.5))
    def test_cost_all_runs_divided_by_success(self):
        r=run_one(CASES[0],OSS,1,base="",key="",budget=Budget(1),max_tokens=650,timeout=10,retries=0,mock=True)
        r.update({"known_cost_usd":.1,"cost_usd":.1});r["calls"][0]["cost_usd"]=.1
        fail=json.loads(json.dumps(r));fail["status"]="invalid_response"
        stats,_=summarize([r,fail],None)
        self.assertAlmostEqual(stats[OSS]["cost_per_solved_usd"],.2)
        self.assertGreater(server_calc([r,fail],stats)["capacity_solved_month"],0)
    def test_no_success_no_cost_per_solution(self):
        r=run_one(CASES[0],NOVA,1,base="",key="",budget=Budget(1),max_tokens=650,timeout=10,retries=0,mock=True)
        r["status"]="invalid_response"
        self.assertIsNone(summarize([r],None)[0][NOVA]["cost_per_solved_usd"])

if __name__=="__main__":unittest.main()
