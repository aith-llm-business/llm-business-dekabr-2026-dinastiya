
"""Measure full user-request runs; raw anonymised JSONL, including every attempt."""
import argparse, concurrent.futures, datetime as dt, hashlib, json, os, random, threading, time, urllib.error, urllib.request, uuid
from pathlib import Path
from src.inspector_pipeline import make_messages, parse_result, validate_result

ROOT=Path(__file__).resolve().parents[1]
MODELS=json.loads((ROOT/"benchmark/models.json").read_text(encoding="utf-8"))
CASES=json.loads((ROOT/"benchmark/inspector_cases.json").read_text(encoding="utf-8"))
MAX_TOKENS=1000
BASE="https://disputa.ru/api/llm/v1"
LOCK=threading.Lock()

def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def number(x): return x if isinstance(x,(int,float)) and not isinstance(x,bool) and x>=0 else None

def usage_fields(response):
    u=response.get("usage") or {}
    p=u.get("prompt_tokens_details") or {}
    c=u.get("completion_tokens_details") or {}
    return {"input_tokens":number(u.get("prompt_tokens")), "output_tokens":number(u.get("completion_tokens")),
            "cached_input_tokens":number(p.get("cached_tokens")), "cache_write_tokens":number(p.get("cache_write_tokens",p.get("cache_creation_tokens"))),
            "reasoning_tokens":number(c.get("reasoning_tokens")), "total_tokens_reported":number(u.get("total_tokens")),
            "cost_usd":number(u.get("cost")), "cost_details":u.get("cost_details"), "usage_available":bool(u)}

class Budget:
    """Conservative per-call reservation; a missing charge keeps the reservation spent."""
    def __init__(self,cap,prior=0):
        self.cap,self.spent,self.inflight=cap,prior,0.0
        self.lock=threading.Lock()
    def reserve(self,amount):
        with self.lock:
            if self.spent+self.inflight+amount>self.cap: return False
            self.inflight+=amount;return True
    def settle(self,amount,actual):
        with self.lock:
            self.inflight-=amount
            self.spent+=amount if actual is None else actual

def upper_cost(model,messages,max_tokens):
    # UTF-8 bytes + generous framing allowance; price ceilings exceed observed public rates.
    n=sum(len(m["content"].encode("utf-8")) for m in messages)+512
    d=MODELS[model]
    return (n*d["guard_input_usd_m"]+max_tokens*d["guard_output_usd_m"])/1e6*1.25

def call_api(base,key,model,messages,max_tokens,timeout):
    payload={"model":model,"messages":messages,"stream":False,"max_tokens":max_tokens,**MODELS[model]["settings"]}
    req=urllib.request.Request(base.rstrip("/")+"/chat/completions",data=json.dumps(payload).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        return json.load(response)

def mock_call(model,messages,case):
    # Explicit fixture ONLY; never mix with live measurements.
    if case["expected"]=="withhold":
        result={"status":"withhold","reasons":["Personal testimonial and unverified medical cure claim conflict."],"questions":["Provide verified alternative wording."],"sources":["producer_brief"]}
    elif case["expected"]=="clarify":
        result={"status":"clarify","questions":["Which verified facts should I use?"],"sources":case["sources"]}
    else:
        result={"status":"draft","spoken_text":"Here is a little idea for our next British themed clip. Take a moment to notice the details around you, pick a simple visual, and keep the story grounded in the materials our producer has provided. Shall we give it a go?",
         "duration_seconds":25,"publication_status":"draft","character":"The Inspector","shots":["Grey cat in dark suit","Product facts: "+"; ".join(case["required_terms"])],"caption":"Ad | AI-generated character | A small moment to notice.","sources":case["sources"],"archive_note":"Check previous ideas with producer.","checks":["Producer review required."]}
    return {"model":model,"provider":"MOCK","choices":[{"message":{"content":json.dumps(result)},"finish_reason":"stop"}],
     "usage":{"prompt_tokens":100,"completion_tokens":50,"total_tokens":150,"cost":0,
              "prompt_tokens_details":{"cached_tokens":0,"cache_write_tokens":0},"completion_tokens_details":{"reasoning_tokens":0}}}

def run_one(case,model,repeat, *, base,key,budget,max_tokens,timeout,retries,mock=False):
    started=now(); t0=time.perf_counter(); calls=[]; output=None; issues=[]; status="error"
    try:
        messages,allowed=make_messages(case)
        for attempt in range(retries+1):
            bound=upper_cost(model,messages,max_tokens)
            if not budget.reserve(bound):
                status="budget_stop";issues=["budget_reservation_refused"];break
            c0=time.perf_counter()
            call={"attempt":attempt+1,"started_at":now(),"request_model":model,"settings":MODELS[model]["settings"],"max_tokens":max_tokens}
            response=None
            retry=False
            try:
                response=mock_call(model,messages,case) if mock else call_api(base,key,model,messages,max_tokens,timeout)
                call.update(usage_fields(response))
                call.update({"response_id_sha256":hashlib.sha256(str(response["id"]).encode()).hexdigest() if response.get("id") else None,"response_model":response.get("model"),"provider":response.get("provider"),"status":"response"})
                choice=(response.get("choices") or [{}])[0]
                call["finish_reason"]=choice.get("finish_reason")
                message=choice.get("message") or {}
                raw_response_text=message.get("content")
                # Preserve the exact model output, including malformed or truncated JSON.
                call["raw_response_text"]=raw_response_text
                try:
                    output=parse_result(raw_response_text)
                    issues=validate_result(output,case,allowed)
                    status="solved" if not issues else "invalid_response"
                except (ValueError,TypeError,json.JSONDecodeError):
                    issues=["invalid_or_truncated_json"];status="invalid_response"
                if status=="invalid_response":
                    # No repair retry: same benchmark policy for all models, no hidden extra calls.
                    pass
            except urllib.error.HTTPError as e:
                call.update({"status":"http_error","http_status":e.code})
                # Provider may bill a failed attempt; unknown cost stays unknown.
                status="api_error";issues=["http_"+str(e.code)]
                retry=e.code in (408,429,500,502,503,504)
            except (urllib.error.URLError,TimeoutError,ConnectionError) as e:
                call.update({"status":"transport_error","error_type":type(e).__name__})
                status="api_error";issues=[type(e).__name__];retry=True
            except Exception as e:
                call.update({"status":"response_error","error_type":type(e).__name__})
                status="api_error";issues=[type(e).__name__]
            finally:
                call["seconds"]=time.perf_counter()-c0
                for field in ("input_tokens","output_tokens","cached_input_tokens","cache_write_tokens","reasoning_tokens","total_tokens_reported","cost_usd"):
                    call.setdefault(field,None)
                budget.settle(bound,call["cost_usd"])
                calls.append(call)
            if not retry or attempt==retries: break
            time.sleep(1.0*(attempt+1))
    except Exception as e:
        issues=[type(e).__name__];status="pipeline_error"
    def sum_complete(field):
        vals=[c.get(field) for c in calls]
        return sum(vals) if all(v is not None for v in vals) else None
    it,ot=sum_complete("input_tokens"),sum_complete("output_tokens")
    return {"run_id":str(uuid.uuid4()),"case_id":case["id"],"expected":case["expected"],"model":model,
            "repeat":repeat,"started_at":started,"seconds":time.perf_counter()-t0,"status":status,"issues":issues,
            "n_calls":len(calls),"input_tokens":it,"output_tokens":ot,
            "total_tokens":it+ot if it is not None and ot is not None else None,
            "cost_usd":sum_complete("cost_usd"),"known_cost_usd":sum(c["cost_usd"] or 0 for c in calls),
            "calls":calls,"output":output,"mode":"mock" if mock else "live"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True);p.add_argument("--repeat",type=int,default=3)
    p.add_argument("--models",nargs="+",choices=MODELS,default=list(MODELS))
    p.add_argument("--cap",type=float,default=1);p.add_argument("--prior-spend",type=float,default=0)
    p.add_argument("--timeout",type=float,default=30);p.add_argument("--max-tokens",type=int,default=MAX_TOKENS)
    p.add_argument("--retries",type=int,default=1);p.add_argument("--workers",type=int,default=3)
    p.add_argument("--mock",action="store_true")
    args=p.parse_args()
    if not 1<=args.repeat<=20 or not 1<=args.workers<=3 or not 1<=args.max_tokens<=MAX_TOKENS or not 0<=args.retries<=1 or not 0<args.cap<=1 or not 0<=args.prior_spend<args.cap:
        p.error("Invalid experiment limits")
    key=os.environ.get("DISPUTA_MODEL_API_KEY");base=os.environ.get("DISPUTA_MODEL_BASE_URL",BASE)
    if not args.mock and not key: p.error("Set DISPUTA_MODEL_API_KEY in environment; no keys committed")
    if not args.mock and base!=BASE: p.error("This benchmark uses the official course gateway only")
    out=Path(args.out)
    out.mkdir(parents=True,exist_ok=True)
    path=out/"runs.jsonl"
    if path.exists(): p.error("Refusing to overwrite an existing trace. Choose new output.")
    budget=Budget(args.cap,args.prior_spend)
    meta={"mode":"mock" if args.mock else "live","started_at":now(),"models":args.models,"repeats":args.repeat,"workers":args.workers,
          "timeout":args.timeout,"retries":args.retries,"max_tokens":args.max_tokens,"cap_usd":args.cap,"prior_spend_usd":args.prior_spend,
          "base_url":base,"experiment":"Inspector-v2","seed":20261227,"model_settings":{m:MODELS[m]["settings"] for m in args.models}}
    (out/"metadata.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding="utf-8")
    # Randomise identical cases once for all models. Three lanes (one per model)
    # ever have one user-request in flight per model; pipeline clock excludes queue wait
    # before dispatch, and includes retrieval, API, retry delay and validation.
    jobs=[(c,r) for r in range(1,args.repeat+1) for c in CASES]
    random.Random(20261227).shuffle(jobs)
    def lane(model,f):
        for c,r in jobs:
            row=run_one(c,model,r,base=base,key=key,budget=budget,max_tokens=args.max_tokens,timeout=args.timeout,retries=args.retries,mock=args.mock)
            with LOCK:
                f.write(json.dumps(row,ensure_ascii=False)+"\n");f.flush()
                print(model,c["id"],r,row["status"],round(row["seconds"],2),"cost",row["cost_usd"],"guard_spent",round(budget.spent,6),flush=True)
            if row["status"]=="budget_stop": break
    with path.open("x", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(lane,m,f) for m in args.models]
        for future in futures: future.result()
    meta.update({"finished_at":now(),"guard_consumed_usd":budget.spent})
    (out/"metadata.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding="utf-8")
if __name__=="__main__": main()
