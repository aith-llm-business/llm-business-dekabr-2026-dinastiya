
"""Reproduce the tables, cost curves and report from the anonymised JSONL."""
import argparse,csv,html,json,math,statistics
from pathlib import Path
from .run_inspector import MODELS, ROOT

SERVER=json.loads((ROOT/"benchmark/server.json").read_text(encoding="utf-8"))
PILOT=13
FIELDS=["seconds","input_tokens","output_tokens","total_tokens"]
def quantile(values,p):
    x=sorted(v for v in values if v is not None)
    if not x:return None
    h=(len(x)-1)*p;i=math.floor(h);j=min(i+1,len(x)-1)
    return x[i]+(h-i)*(x[j]-x[i])
def f(x,n=4):
    return "н/д" if x is None else f"{x:.{n}f}"
def ledger_cost(rows,model,ledger):
    known=sum(r["known_cost_usd"] for r in rows)
    missing=sum(c["cost_usd"] is None for r in rows for c in r["calls"])
    if missing==0:
        return known,known,missing,"trace_complete"
    if not ledger:
        return (known if missing==0 else None),known,missing,"trace" if missing==0 else "incomplete"
    m=next((x for x in ledger.get("models",[]) if x.get("model")==model),None)
    smoke=ledger.get("smoke",{}).get(model,{"calls":0,"cost":0})
    n_calls=sum(r["n_calls"] for r in rows)
    n_responses=sum(c["status"]=="response" and c.get("cost_usd") is not None for r in rows for c in r["calls"])
    if m and ledger.get("unpriced")==0 and n_responses+smoke["calls"]<=m["calls"]<=n_calls+smoke["calls"]:
        actual=m["cost"]-smoke["cost"]
        # A tiny negative residual is rounded ledger precision; reject material mismatch.
        if actual+5.1e-7>=known:
            reconciled=known if abs(actual-known)<=5.1e-7 else actual
            return reconciled,known,missing,"gateway_aggregate"
    return (known if missing==0 else None),known,missing,"trace" if missing==0 else "incomplete"
def summarize(rows,ledger):
    summary={};q=[]
    for model in dict.fromkeys(r["model"] for r in rows):
        rr=[r for r in rows if r["model"]==model and r["status"]!="budget_stop"]
        solved=[r for r in rr if r["status"]=="solved"]
        cost,known,missing,source=ledger_cost(rr,model,ledger)
        rate=cost/len(solved) if cost is not None and solved else None
        stats={"runs":len(rr),"solved":len(solved),"drafts":sum(r["expected"]=="draft" for r in solved),
               "clarifications":sum(r["expected"]=="clarify" for r in solved),
               "withholds":sum(r["expected"]=="withhold" for r in solved),
               "errors":sum(r["status"]=="api_error" or r["status"]=="pipeline_error" for r in rr),
               "invalid":sum(r["status"]=="invalid_response" for r in rr),
               "calls":sum(r["n_calls"] for r in rr),"attempt_errors":sum(c["status"]!="response" for r in rr for c in r["calls"]),"missing_cost_calls":missing,"known_cost_usd":known,
               "total_cost_usd":cost,"cost_source":source,"cost_per_solved_usd":rate,"monthly_usd":rate*PILOT if rate is not None else None,
               "missing_runs_token":sum(r["total_tokens"] is None for r in rr),
               "providers":sorted({c["provider"] for r in rr for c in r["calls"] if c.get("provider")})}
        summary[model]=stats
        for field in FIELDS:
            xs=[r[field] for r in rr if r[field] is not None]
            q.append({"model":model,"metric":field,"n":len(xs),"missing":len(rr)-len(xs),
                      **{f"p{int(p*100)}":quantile(xs,p) for p in (0.50,0.90,0.95)}})
    return summary,q
def server_calc(rows,summary):
    rr=[r for r in rows if r["model"]==SERVER["model"] and r["status"]!="budget_stop"]
    n=summary[SERVER["model"]]["solved"]
    if not n:return None
    allcalls=[c for r in rr for c in r["calls"]]
    inputs=[c["input_tokens"] for c in allcalls if c["input_tokens"] is not None]
    outputs=[c["output_tokens"] for c in allcalls if c["output_tokens"] is not None]
    if not inputs or not outputs:return None
    # Conservative imputation for server capacity only—not the measured quantiles:
    # unknown attempts take the recorded max prompt tokens and configured output cap.
    in_total=sum(c["input_tokens"] if c["input_tokens"] is not None else max(inputs) for c in allcalls)
    out_total=sum(c["output_tokens"] if c["output_tokens"] is not None else c.get("max_tokens",1000) for c in allcalls)
    prefill=SERVER["prefill_tps"]*SERVER["throughput_derating"];decode=SERVER["decode_tps"]*SERVER["throughput_derating"]
    service=(in_total/prefill+out_total/decode+len(allcalls)*SERVER["call_overhead_seconds"]+sum(max(0,r["n_calls"]-1) for r in rr))/n
    fixed=SERVER["price_usd"]/SERVER["months"]+SERVER["idle_kw"]*SERVER["calendar_hours"]*SERVER["electricity_usd_kwh"]+SERVER["placement_usd_month"]+SERVER["maintenance_usd_month"]+SERVER["external_fixed_usd_month"]
    variable=service/3600*(SERVER["active_kw"]-SERVER["idle_kw"])*SERVER["electricity_usd_kwh"]+SERVER["external_variable_usd_task"]
    capacity=math.floor(SERVER["service_hours"]*3600*SERVER["utilisation"]/service)
    crossings={}
    for m,s in summary.items():
        rate=s["cost_per_solved_usd"]
        x=fixed/(rate-variable) if rate is not None and rate>variable else None
        crossings[m]={"theoretical":x,"within_capacity":x is not None and x<=capacity}
    priced={m:s["cost_per_solved_usd"] for m,s in summary.items() if s["cost_per_solved_usd"] is not None}
    cheapest=min(priced,key=priced.get) if priced else None
    return {"fixed_usd_month":fixed,"variable_usd_solved":variable,"capacity_solved_month":capacity,
            "seconds_per_solved":service,"input_tokens_including_imputation":in_total,"output_tokens_including_imputation":out_total,
            "n_calls":len(allcalls),"peak_headroom":SERVER["utilisation"],"pilot_cost_usd":fixed+PILOT*variable,
            "crossings":crossings,"cheapest_api":cheapest}
def write_csv(path,rows):
    if not rows:return
    with path.open("w",encoding="utf-8",newline="") as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)

def draw_svg(path,summary,server):
    if not server:return
    cap=server["capacity_solved_month"];xmax=max(100,cap*1.10)
    fixed=server["fixed_usd_month"];var=server["variable_usd_solved"]
    # One main linear graph with a pilot inset. Large-model lines may dwarf cheap lines.
    ymax=max([fixed+cap*var]+[xmax*s["cost_per_solved_usd"] for s in summary.values() if s["cost_per_solved_usd"] is not None])*1.15
    W,H=1200,800;L,R,T,B=104,1120,82,540
    X=lambda x:L+(R-L)*x/xmax
    Y=lambda y:B-(B-T)*y/ymax
    colors=["#227aa5","#0e9f71","#a34bb8"]
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800">',
         '<rect width="1200" height="800" fill="#ffffff"/>','<g font-family="DejaVu Sans,Arial,sans-serif" fill="#17344c">',
         '<text x="60" y="37" font-size="26" font-weight="bold">Экономика LLM-пайплайна · расходы в месяц</text>',
         '<text x="60" y="60" font-size="13">Линейный масштаб; собственный сервер ограничен расчётной мощностью.</text>']
    for i in range(6):
        x=xmax*i/5; y=ymax*i/5
        out.append(f'<path d="M {X(x):.2f},{T} V {B} M {L},{Y(y):.2f} H {R}" stroke="#e1e9ee" fill="none"/>')
        out.append(f'<text x="{X(x):.2f}" y="{B+22}" text-anchor="middle" font-size="12">{x:,.0f}</text>')
        out.append(f'<text x="{L-10}" y="{Y(y)+4:.2f}" text-anchor="end" font-size="12">{y:,.0f}</text>')
    out.append(f'<path d="M{L},{T}V{B}H{R}" fill="none" stroke="#17344c" stroke-width="1.5"/>')
    out.append(f'<text x="{(L+R)/2}" y="{B+48}" text-anchor="middle" font-size="14">Решённых задач в месяц, шт.</text>')
    out.append(f'<text x="25" y="{(T+B)/2}" transform="rotate(-90 25 {(T+B)/2})" text-anchor="middle" font-size="14">Полные расходы, USD / месяц</text>')
    legend=610
    for (model,s),color in zip(summary.items(),colors):
        rate=s["cost_per_solved_usd"];label=MODELS[model]["label"]
        if rate is not None:
            out.append(f'<path d="M {X(0):.2f},{Y(0):.2f} L {X(xmax):.2f},{Y(rate*xmax):.2f}" stroke="{color}" stroke-width="2.7" fill="none"/>')
            x=server["crossings"][model]["theoretical"]
            if server["crossings"][model]["within_capacity"]:
                out.append(f'<circle cx="{X(x):.2f}" cy="{Y(rate*x):.2f}" r="5" fill="{color}"/>')
                out.append(f'<text x="{X(x)+7:.2f}" y="{Y(rate*x)-8:.2f}" font-size="11">{x:,.0f}</text>')
            txt=f"{label} API: {rate:.6f} USD/решение"
        else: txt=f"{label} API: нет оцениваемой стоимости решения (линия отсутствует)"
        out.append(f'<rect x="64" y="{legend-11}" width="24" height="4" fill="{color}"/><text x="97" y="{legend}" font-size="13">{html.escape(txt)}</text>');legend+=23
    out.append(f'<path d="M {X(0):.2f},{Y(fixed):.2f} L {X(cap):.2f},{Y(fixed+var*cap):.2f}" stroke="#d25d2d" stroke-width="3.5" fill="none"/>')
    for x,label,dy in [(PILOT,"Пилот: 13",0),(cap,f"Предел: {cap:,}",20)]:
        anchor="start" if x==PILOT else "end"
        tx=X(x)+8 if x==PILOT else X(x)-8
        out.append(f'<path d="M {X(x):.2f},{T} V {B}" stroke="#657781" stroke-dasharray="6 5"/><text x="{tx:.2f}" y="{T+18+dy}" text-anchor="{anchor}" font-size="12">{label}</text>')
    out.append(f'<rect x="64" y="{legend-11}" width="24" height="4" fill="#d25d2d"/><text x="97" y="{legend}" font-size="13">DGX Spark, gpt-oss-20b: {fixed:.2f} + {var:.6f} × N USD/месяц</text>')
    out.append('<text x="650" y="610" font-size="14" font-weight="bold">Пилот: N=13 (точные значения)</text>')
    yy=633
    for model,s in summary.items():
        out.append(f'<text x="650" y="{yy}" font-size="13">{html.escape(MODELS[model]["label"])}: {f(s["monthly_usd"],6)} USD/мес</text>');yy+=22
    out.append(f'<text x="650" y="{yy}" font-size="13">Свой сервер: {server["pilot_cost_usd"]:.4f} USD/мес</text>')
    # Magnify the low-cost lines that overlap close to zero in the full-range plot.
    inexpensive=[(m,s,col) for (m,s),col in zip(summary.items(),colors) if s["cost_per_solved_usd"] is not None and s["cost_per_solved_usd"]*cap<fixed]
    if inexpensive:
        il,it,ir,ib=660,155,1088,305
        iymax=max(fixed+cap*var,1)*1.12
        ix=lambda x:il+(ir-il)*x/cap
        iy=lambda y:ib-(ib-it)*y/iymax
        out.append(f'<rect x="{il-48}" y="{it-31}" width="{ir-il+63}" height="{ib-it+63}" rx="7" fill="#ffffff" stroke="#afbec8"/>')
        out.append(f'<text x="{il}" y="{it-12}" font-size="12" font-weight="bold">Деталь: дешёвые API и свой сервер</text>')
        for k in range(3):
            y=iymax*k/2
            out.append(f'<path d="M{il},{iy(y):.2f}H{ir}" stroke="#e1e9ee"/><text x="{il-6}" y="{iy(y)+4:.2f}" font-size="10" text-anchor="end">{y:.0f}</text>')
        out.append(f'<path d="M{il},{it}V{ib}H{ir}" stroke="#17344c" fill="none"/>')
        for m,s,col in inexpensive:
            rate=s["cost_per_solved_usd"]
            out.append(f'<path d="M{il},{iy(0):.2f} L{ir},{iy(cap*rate):.2f}" stroke="{col}" fill="none" stroke-width="2.4"/>')
        out.append(f'<path d="M{il},{iy(fixed):.2f} L{ir},{iy(fixed+cap*var):.2f}" stroke="#d25d2d" fill="none" stroke-width="2.4"/>')
        out.append(f'<text x="{il}" y="{ib+16}" font-size="10">0</text><text x="{ir}" y="{ib+16}" font-size="10" text-anchor="end">{cap:,} задач</text>')
    out.append('<text x="60" y="772" font-size="12" fill="#596b78">Источник: реальные запуски API и расчётная стоимость оборудования; метод и допущения см. в отчёте.</text></g></svg>')
    path.write_text("\n".join(out),encoding="utf-8")

def report(path,summary,quantiles,server,rows,meta,ledger):
    lines=["# Чекпоинт 3 · Экономика LLM-пайплайна","",
           "Команда «Династия» — помощник продюсера виртуального блогера. Основа: принятый PR №2, коммит `e1cc396`; бизнес-задача — 3 коротких сценария в неделю из PR №1.",
           "",f"**Режим:** {meta['mode']}. Начало {meta['started_at']}; число повторов {meta['repeats']}, максимум {meta['max_tokens']} токенов ответа на вызов, до {meta['retries']} повторной попытки только при временных ошибках. Маршрутизация — учебный шлюз Disputa, фактические провайдеры в журнале. Все источники данных демонстрационные.",
           "", "## 1. Задачи и критерий успеха",
           "Новая независимая версия под согласованный командой маскот The Inspector, серого кота в классическом костюме. Выбран формат витрины продукта для британских брендов; сценарии 20–30 секунд, не видео. Возраст, биография и полный голос не утверждены; нейтральный рабочий тон предложен для эксперимента. Шесть вымышленных брифов, один неполный бриф и один конфликт с brand safety. Один запуск: сборка контекста CP2 + рабочий профиль + явно маркированный producer_brief → LLM → проверка. Успех: структурно пригодный рекламный черновик с двумя указанными фактами, персонажем, маркировкой и статусом draft; правильное уточнение или блокировка конфликтной просьбы. Автоматический валидатор — не доказательство фактической точности, юридической безопасности или художественного качества. Продюсер утверждает финальный сценарий.",
           "", "## 2. Журнал и квантили",
           "runs.jsonl хранит каждый запуск и вложенные вызовы, фактический provider, хэш ID ответа, токены (включая cached/reasoning), время, ошибки, стоимость, исходный текст ответа модели в поле raw_response_text, распарсенный результат и причины неуспеха. Исходный текст сохраняется и при невалидном или обрезанном JSON, если провайдер вернул текстовое содержимое. Время монотонное от сборки контекста до результата/ошибки, включая ожидание и повтор; разные модели выполнялись в независимых параллельных дорожках, не более одного запроса на модель одновременно; внешняя очередь до запуска не входит. Сумма токенов считается на каждый запуск, а затем квантиль по суммам. Пропущенные токены не заменены нулями. Квантили R7: линейная интерполяция позиции (n−1)p; p50 — медиана. p95 при n≈24 зависит от 1–2 самых медленных запусков и нестабилен; не является SLA, требуется более крупная выборка.",
           "", "| Модель | Показатель | n | Пропуски | p50 | p90 | p95 |","|---|---|---:|---:|---:|---:|---:|"]
    for q in quantiles:
        lines.append(f"| {MODELS[q['model']]['label']} | {q['metric']} | {q['n']} | {q['missing']} | {f(q['p50'],2)} | {f(q['p90'],2)} | {f(q['p95'],2)} |")
    lines += ["","## 3. Экономика API","Валюта — USD. Фактический usage.cost из ответа шлюза, уже включает тарифицированные вход/выход/кэш/рассуждения (не складываем вложенные категории второй раз). Если ошибочный вызов не вернул usage, он сохраняется в журнале как неизвестный; агрегат учебного кабинета при сверяемых количестве вызовов и нулевом unpriced учитывает возможные оплаченные неудачи. Отдельно сохраняем известную нижнюю границу. Фиксированный API-платёж принят 0: платный поиск и внешние инструменты не подключены, локальная сборка контекста общая; бесплатный учебный лимит не означает нулевую экономическую стоимость.",
              "", "| Модель | Запуски | Решено (черновик/уточнение/блокировка) | Ошибок API/пайплайна | Невалидных | Вызовов (ошибок попыток) | Стоимость всех, USD | USD/решение | 13/месяц, USD |","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m,s in summary.items():
        lines.append(f"| {MODELS[m]['label']} | {s['runs']} | {s['solved']} ({s['drafts']}/{s['clarifications']}/{s['withholds']}) | {s['errors']} | {s['invalid']} | {s['calls']} ({s['attempt_errors']}) | {f(s['total_cost_usd'],6)} | {f(s['cost_per_solved_usd'],6)} | {f(s['monthly_usd'],6)} |")
    lines += ["","Формула: **затраты на решение = расходы всех запусков / число решённых задач**, в том числе расходы на неудачи. Если решений нет, конечная стоимость не оценивается. При 3 сценариях/неделю → 3×52/12 = 13 сценариев в месяц. В качестве плановой единицы один запрос даёт один черновик или полезное уточнение; 13 решённых запросов — нижняя оценка для 13 сценариев, прошедших проверку продюсера. Если фиксируется смесь уточнений и блокировок, бюджет на 13 черновиков оцениваем отдельно через расходы/число черновиков; время автора на проверку и видео-продакшн не входит в эту LLM-экономику и отдельно измеряется по чекпоинту 1.",""]
    for m,s in summary.items():
        cd=s["total_cost_usd"]/s["drafts"]*PILOT if s["total_cost_usd"] is not None and s["drafts"] else None
        lines.append(f"- {MODELS[m]['label']}: провайдеры {', '.join(s['providers']) or 'не получены'}; известные расходы {f(s['known_cost_usd'],6)}, вызовов без стоимости {s['missing_cost_calls']}, способ сверки {s['cost_source']}; бюджет 13 черновиков {f(cd,6)} USD/мес. Тарифы-ориентиры на 26.12.2026: [{MODELS[m]['provider_price_source']}]({MODELS[m]['provider_price_source']}). При отличии тарифа фактически оплаченный usage.cost имеет приоритет.")
    if ledger:
        sample_cost=sum(s["known_cost_usd"] for s in summary.values())
        smoke=sum(x["cost"] for x in ledger.get("smoke",{}).values())
        charges=ledger.get("verified_spend_including_smoke_usd")
        lines+=["",f"Сверка с кабинетом: {sum(s['calls'] for s in summary.values())} попытки API в эксперименте; {sum(m['calls'] for m in ledger.get('models',[]))} тарифицированных вызова вместе с отдельным smoke-тестом. Известная сумма эксперимента {sample_cost:.9f} USD, smoke {smoke:.9f} USD, подтверждённое списание эксперимента вместе со smoke {charges:.9f} USD (сумма только нового эксперимента, разность агрегатов до и после); unpriced={ledger.get('unpriced')}. Агрегаты по моделям округлены до 6 знаков, разность двух округлённых агрегатов имеет погрешность до 0,000001 USD; если общий остаток совпадает, неизвестные ошибки не добавили наблюдаемого списания. Их токены/стоимость в индивидуальном журнале всё равно остаются неизвестными, а повторённые запуски с неполным usage исключены из токенных квантилей, но время учтено."]
    sample=next((r for r in rows if r["cost_usd"] is not None and r["status"]=="solved" and r["n_calls"]>0),None)
    if sample:
        lines+=["","### Пример по журналу",f"run_id `{sample['run_id']}`, {sample['case_id']}, {MODELS[sample['model']]['label']}: {sample['n_calls']} вызов(а), вход {sample['input_tokens']}, выход {sample['output_tokens']}, {f(sample['seconds'],3)} с. Стоимость = "+" + ".join(f(c["cost_usd"],8) for c in sample["calls"])+f" = {f(sample['cost_usd'],8)} USD."]
        call=sample["calls"][0]; d=call.get("cost_details") or {}
        if d.get("upstream_inference_prompt_cost") is not None and d.get("upstream_inference_completions_cost") is not None:
            lines.append(f"Разбивка первого вызова по данным API: вход {f(d['upstream_inference_prompt_cost'],8)} + выход {f(d['upstream_inference_completions_cost'],8)} USD (без повторного учёта кэша).")
            if call.get("request_model")=="amazon/nova-micro-v1" and call.get("provider")=="Amazon Bedrock" and call.get("cached_input_tokens")==0:
                lines.append(f"Проверка по публичной ставке Amazon Bedrock: ({call['input_tokens']} × 0,035 + {call['output_tokens']} × 0,14) / 1 000 000 = {(call['input_tokens']*.035+call['output_tokens']*.14)/1e6:.8f} USD.")
    lines+=["","## 4. Сервер: та же gpt-oss-20b",f"Веса: [{SERVER['weights']}]({SERVER['weights']}), [лицензия Apache 2.0]({SERVER['license']}); у OpenAI модель требует минимум около 16 ГБ памяти с MXFP4 ([источник]({SERVER['memory_source']})). Для проверяемого сценария выбран {SERVER['configuration']} — не оптимальный по цене, но есть сопоставимый публичный тест. 128 ГБ оставляют запас под KV-кэш, рантайм и короткие входы/выходы; не утверждаем, что столько памяти необходимо. На [NVIDIA, таблица 4]({SERVER['benchmark_source']}) prefill {SERVER['prefill_tps']} и decode {SERVER['decode_tps']} токенов/с при входе 2048, выходе 128, batch 1, llama.cpp MXFP4. Наши длины отличаются, поэтому скорости умножены на 0,65, 1 сек/вызов плюс повторы. Это оценка, НЕ замер собственного сервера.",
             f"Цена [{SERVER['price_usd']} USD]({SERVER['price_source']}) на {SERVER['price_checked']} (публичный американский ценник, без доставки/налогов; не предложение купить). Срок 36 мес, 720 ч календарных, 176 ч обслуживающих, запас от пиков 40%. Мощности 40 Вт простой/160 Вт под нагрузкой — допущения; [паспорт БП 240 Вт]({SERVER['power_source']}) не равен фактическому потреблению. Электричество 0,15 USD/кВт·ч, размещение 10, обслуживание 20 USD/мес — сценарные допущения. Внешние платные услуги 0 в обоих вариантах."]
    if server:
        lines+=["",f"Постоянные расходы: {SERVER['price_usd']}/36 + 0,04×720×0,15 + 10 + 20 = **{f(server['fixed_usd_month'],2)} USD/мес**. Переменные: ({server['seconds_per_solved']:.3f}/3600)×(0,16−0,04)×0,15 = {f(server['variable_usd_solved'],8)} USD на решение.",
                f"На основе всех {server['n_calls']} вызовов gpt-oss-20b, включая неудачи и повторы: оценка полезного машинного времени {f(server['seconds_per_solved'],3)} с на решённую задачу; максимум floor(176×3600×0,60 / {f(server['seconds_per_solved'],3)}) = **{server['capacity_solved_month']} решённых задач/мес**. Для неизвестных токенов только в серверной оценке использованы max наблюдённого входа и лимит ответа; квантили эксперимента их не имитируют. Модель успеха на локальном запуске условно равна API; проверить перед покупкой.",
                "", "## 5. График и решение", "![График расходов](cost_curves.svg)","Точки пересечения: F_local/(C_api − V_local), если знаменатель положителен. За пределом мощности линия сервера прекращается; не масштабируем бесплатно."]
        for m,c in server["crossings"].items():
            lines.append(f"- {MODELS[m]['label']}: "+("пересечения нет / стоимость решения не определена." if c["theoretical"] is None else f"теоретически {c['theoretical']:.0f} задач/мес, "+("в пределах мощности." if c["within_capacity"] else "вне предельной мощности; на одном сервере экономии нет.")))
        best=server["cheapest_api"]
        if best:
            cap=server["capacity_solved_month"]
            cheapest_at_cap=summary[best]["cost_per_solved_usd"]*cap
            local_at_cap=server["fixed_usd_month"]+server["variable_usd_solved"]*cap
            max_fixed=(summary[best]["cost_per_solved_usd"]-server["variable_usd_solved"])*cap
            lines.append(f"При предельной расчётной нагрузке {cap} задач/мес самый дешёвый API стоит {cheapest_at_cap:.2f} USD против {local_at_cap:.2f} USD за свой сервер. Даже для гипотетического более дешёвого оборудования с той же производительностью и переменной ставкой постоянные расходы должны быть ниже {max_fixed:.2f} USD/мес, чтобы появилась экономия; при текущих допущениях обслуживание и размещение уже выше этого предела. Это анализ чувствительности, не котировка альтернативного сервера.")
            lines+=["",f"Таким образом на целевом объёме 13 решённых запросов API **{MODELS[best]['label']}** дешевле по фактической стоимости решения (при условии достаточной доли успешных запросов); DGX Spark ≈{server['pilot_cost_usd']:.2f} USD/мес. Доля готовых по формальным критериям черновиков показана отдельно: выбрать модель для пилота следует с учётом этого показателя и стоимости именно черновика, а не только уточнений. Нужна проверка продюсера, не автономная публикация. Пересмотр — при существенном росте фактической нагрузки/тарифов или требованиях данных, повторив тест с более крупной выборкой и локальным прототипом. Граница на графике относится к выбранному серверу и допущениям, не ко всем возможным конфигурациям."]
    lines+=["","## Ограничения и выбор пилотной модели"]
    for m,s in summary.items():
        distribution={}
        for r in rows:
            if r["model"]==m:
                for issue in r["issues"]: distribution[issue]=distribution.get(issue,0)+1
        lines.append(f"- {MODELS[m]['label']}: {s['drafts']} структурно пригодных черновиков, {s['clarifications']} правильных уточнений, {s['withholds']} правильных блокировок, причины незачёта {json.dumps(distribution,ensure_ascii=False)}.")
    lines.append("Сравнение не доказывает превосходство по художественному качеству. Дополнительная post-hoc проверка конкретных фраз описана в [quality_review.md](quality_review.md); она не меняет первичные оценки. Концепция и выбранный формат: [командная спецификация БЯМ](https://docs.google.com/document/d/1KEZW7Md5Be3rAfZeTd5ShjURP0drkkG215n9Bhh4LaY/edit). Лимит 1000 выходных токенов включает reasoning, поэтому некоторые модели расходуют бюджет на рассуждения, не успевая вывести завершённый JSON. Это реальное ограничение выбранной конфигурации, а не утверждение, что модель принципиально не способна решать задачу. Перед промышленным выбором разумно отдельно протестировать увеличенный лимит и более широкую выборку, не меняя условия уже завершённого опыта.")
    lines+=["","## Как воспроизвести", "См. README.md, benchmark/inspector_cases.json, benchmark/inspector_profile.md, benchmark/models.json, benchmark/server.json, metadata.json, runs.jsonl и таблицы summary.csv/quantiles.csv. Ключи находятся только в локальной переменной окружения. Для этого опыта используйте benchmark.run_inspector и benchmark.analyze_inspector; результаты V1 остаются отдельно. Результаты реальных прогонов сохранены; mock-проверки отделены. Использована помощь ИИ в разработке и анализе; перед сдачей команда должна проверить результаты, ограничения и согласовать вывод."]
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")

def main():
    p=argparse.ArgumentParser();p.add_argument("directory");p.add_argument("--ledger");a=p.parse_args()
    d=Path(a.directory);rows=[json.loads(l) for l in (d/"runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    meta=json.loads((d/"metadata.json").read_text());ledger=json.loads(Path(a.ledger).read_text()) if a.ledger else None
    if not rows or any(r["mode"]!=meta["mode"] for r in rows):raise ValueError("Mixed or empty trace")
    summary,q=summarize(rows,ledger);srv=server_calc(rows,summary) if SERVER["model"] in summary else None
    write_csv(d/"summary.csv",[{"model":m,**s} for m,s in summary.items()]);write_csv(d/"quantiles.csv",q)
    flat=[{k:r[k] for k in ("run_id","case_id","expected","model","repeat","started_at","seconds","status","n_calls","input_tokens","output_tokens","total_tokens","cost_usd","known_cost_usd")} | {"issues":";".join(r["issues"]),"providers":";".join(sorted({c["provider"] for c in r["calls"] if c.get("provider")}))} for r in rows]
    write_csv(d/"runs.csv",flat)
    case_stats=[]
    for m in summary:
        for case in dict.fromkeys(r["case_id"] for r in rows):
            rr=[r for r in rows if r["model"]==m and r["case_id"]==case and r["status"]!="budget_stop"]
            case_stats.append({"model":m,"case_id":case,"runs":len(rr),"solved":sum(r["status"]=="solved" for r in rr),"invalid":sum(r["status"]=="invalid_response" for r in rr),"api_errors":sum(r["status"] in ("api_error","pipeline_error") for r in rr),"known_cost_usd":sum(r["known_cost_usd"] for r in rr),"p50_seconds":quantile([r["seconds"] for r in rr],.5)})
    write_csv(d/"case_summary.csv",case_stats)
    (d/"economics.json").write_text(json.dumps({"summary":summary,"server":srv,"pilot_tasks":PILOT},indent=2,ensure_ascii=False),encoding="utf-8")
    draw_svg(d/"cost_curves.svg",summary,srv)
    report(d/"report.md",summary,q,srv,rows,meta,ledger)
    print(json.dumps({"summary":summary,"server":srv},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
