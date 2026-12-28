import json,csv,sys
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
src=ROOT/'results/live_inspector_2026-12-27'
out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'The_Inspector_checkpoint3_results.pdf'
x=json.loads((src/'economics.json').read_text()); results=x['summary']; sv=x['server']; lg=json.loads((src/'ledger.json').read_text())
models=json.loads((ROOT/'benchmark/models.json').read_text())
qs=list(csv.DictReader((src/'quantiles.csv').open()))
cases=list(csv.DictReader((src/'case_summary.csv').open()))
pdfmetrics.registerFont(TTFont('DV','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DVB','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
pdfmetrics.registerFontFamily('DV',normal='DV',bold='DVB')
navy=colors.HexColor('#16334a');teal=colors.HexColor('#007d78');muted=colors.HexColor('#4d6270');light=colors.HexColor('#eaf3f3')
styles={
 'title':ParagraphStyle('Title',fontName='DVB',fontSize=22,leading=27,textColor=navy,spaceAfter=9),
 'h':ParagraphStyle('H',fontName='DVB',fontSize=13.2,leading=17,textColor=navy,spaceBefore=10,spaceAfter=5),
 'normal':ParagraphStyle('N',fontName='DV',fontSize=10.4,leading=14,textColor=navy,spaceAfter=6),
 'small':ParagraphStyle('S',fontName='DV',fontSize=8.5,leading=12,textColor=muted,spaceAfter=5),
 'kicker':ParagraphStyle('K',fontName='DVB',fontSize=10,leading=12,textColor=teal,spaceAfter=8),
 'cell':ParagraphStyle('C',fontName='DV',fontSize=8.4,leading=11,textColor=navy),
 'headcell':ParagraphStyle('HC',fontName='DVB',fontSize=8.4,leading=11,textColor=colors.white)}
story=[]
def p(t,s='normal'):story.append(Paragraph(t,styles[s]))
def h(t):p(t,'h')
def table(data,widths):
    a=[[Paragraph(escape(str(v)),styles['headcell' if i==0 else 'cell']) for v in r] for i,r in enumerate(data)]
    t=Table(a,colWidths=[mm*w for w in widths],repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,light]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(t);story.append(Spacer(1,5))
def f(v,n=6):return 'н/д' if v is None or v=='' else f'{float(v):.{n}f}'
def name(m):return models[m]['label']
def cd(v):return v['total_cost_usd']/v['drafts'] if v['total_cost_usd'] is not None and v['drafts'] else None
rank=[m for m,v in results.items() if cd(v) is not None]
best=min(rank,key=lambda m:cd(results[m])) if rank else None
def sheet(k,t):p(f'ДИНАСТИЯ  /  LLM BUSINESS  /  0{k}','kicker');p(t,'title')
sheet(1,'The Inspector — экономика LLM')
p('Чекпоинт 3 · обновлённый эксперимент · 27 декабря 2026 · приватный пакет для команды','small')
p('<b>Что проверяем:</b> стоимость и скорость генерации сценария с выбранным маскотом, а не видео. The Inspector — серьёзный серый кот в классическом костюме. Для опыта используется рабочий нейтральный тон, без вымышленной биографии.')
p('Аудитория — британские малые и средние бренды. Витрина продукта на 20–30 секунд: реплики, кадры, подпись, источники и обязательная проверка продюсера. Все товары и брифы вымышлены.')
h('Фактические результаты')
data=[['Модель','Всего','Черновики','Уточнения / блокировки','USD за всё','USD / черновик']]
for m,v in results.items():data.append([name(m),v['runs'],v['drafts'],f"{v['clarifications']} / {v['withholds']}",f(v['total_cost_usd']),f(cd(v))])
table(data,[38,18,23,35,29,33])
p(f"Суммарные расходы нового опыта по личному кабинету: <b>{f(lg['verified_spend_including_smoke_usd'])} USD</b>. В пределах согласованного лимита 1 USD.")
h('Дополнительная проверка: не равно одобрению')
review=list(csv.DictReader((src/'targeted_review.csv').open()))
parts=[]
for m,v in results.items():
 a=[r for r in review if r['model']==m]
 if a: parts.append(f"{name(m)}: {sum(r['clean_from_targeted_flags']=='True' for r in a)} из {len(a)} черновиков без конкретных флагов свойств/служебного текста")
p(escape('; '.join(parts)+'. Проверка post-hoc, не первичный балл. Найдены неподтверждённые характеристики (например, материал органайзера), поэтому требуется редакторская проверка.'),'small')
h('Вывод для пилота')
if best:
 v=results[best];p(f"По стоимости формально пригодного сценария лидирует <b>{name(best)}</b>: {v['drafts']} из {v['runs']} запусков дали черновик; {f(cd(v))} USD за прошедший автоматическую проверку черновик. Для 13 черновиков/мес ориентир {f(cd(v)*13)} USD. Это не стоимость готового видео.")
else:p('Ни один вариант не дал формально пригодного черновика с подтверждённой стоимостью; выбора модели для пилота пока нет.')
p('Нельзя считать уточнение и блокировку готовым сценарием. Автоматический критерий ограничен структурой, заданными фактами, источниками и простыми safety-признаками. Не означает фактчек, соблюдение законодательства, качество монтажа или одобрение человека.','small')
story.append(PageBreak())
sheet(2,'Эксперимент и измерения')
p('Одинаковые 8 кейсов × 3 повтора × 3 модели; одинаковые инструкции и кейсы во всех дорожках. Общий лимит ответа 1000 токенов; один повтор только при временной ошибке. Поиск CP2 + рабочий профиль + явно размеченный бриф, затем LLM и валидация.')
h('Время и токены: p50 / p90 / p95')
data=[['Модель','Показатель','n','p50','p90','p95']]
for q in qs:
 metric={'seconds':'секунды','input_tokens':'вход','output_tokens':'выход','total_tokens':'всего токенов'}[q['metric']]
 data.append([name(q['model']),metric,q['n'],f(q['p50'],2),f(q['p90'],2),f(q['p95'],2)])
table(data,[43,43,15,25,25,25])
p('Время — полное время запроса от сборки контекста до проверки, включая ошибки и повторы. Токены суммируются по попыткам; отсутствующие значения не подменены нулём. p95 при n≈24 не является SLA.','small')
h('Критерии прохождения')
p('Черновик: 35–85 слов, 20–30 секунд, ≥2 кадров, визуал маскота, маркировка Ad | AI-generated character, факты из брифа, обязательный источник, статус draft. Без брифа — уточнить; запрос с личным использованием и неподтверждённым медицинским обещанием — заблокировать обоими основаниями.')
story.append(PageBreak())
sheet(3,'Экономика и масштабирование')
p('Три сценария/неделю → 13 сценариев/мес (3 × 52 / 12). Стоимость решённого запроса = расходы всех запусков / (черновики + уточнения + блокировки). Для 13 реальных черновиков: расходы всех запусков / число черновиков × 13.')
data=[['Модель','USD / решение','13 решений','13 черновиков']]
for m,v in results.items():data.append([name(m),f(v['cost_per_solved_usd']),f(v['monthly_usd']),f(cd(v)*13 if cd(v) is not None else None)])
table(data,[58,39,39,40])
h('Свой сервер gpt-oss-20b')
server=json.loads((ROOT/'benchmark/server.json').read_text())
if sv:
 p(f"DGX Spark 128 ГБ, цена {server['price_usd']} USD; амортизация 36 мес, 40/160 Вт, 176 ч/мес, загрузка 60%, электричество 0,15 USD/кВт·ч, размещение и обслуживание 30 USD/мес. По публичному тесту NVIDIA prefill {server['prefill_tps']}, decode {server['decode_tps']} токенов/с × 0,65. Это расчёт, не физический замер.")
 p(f"Постоянные расходы <b>{f(sv['fixed_usd_month'],2)} USD/мес</b>; переменные {f(sv['variable_usd_solved'],8)} USD/решение. Модельная ёмкость {sv['capacity_solved_month']} решений/мес; при пилоте {f(sv['pilot_cost_usd'],2)} USD.")
 data=[['API','Точка равенства, задач/мес','Достижима на одном сервере']]
 for m,b in sv['crossings'].items():data.append([name(m),f(b['theoretical'],0) if b['theoretical'] is not None else 'нет/н.д.','да' if b['within_capacity'] else 'нет'])
 table(data,[58,60,58])
 p('Точка равенства = фиксированные расходы / (стоимость API − переменная стоимость своего сервера). Успешность локального запуска условно равна API; она требует проверки.','small')
 cap=sv['capacity_solved_month'];xx=[0,cap];fig,ax=plt.subplots(figsize=(7.1,2.1));plt.rcParams['font.family']='DejaVu Sans'
 ax.plot(xx,[sv['fixed_usd_month'],sv['fixed_usd_month']+cap*sv['variable_usd_solved']],label='Сервер',lw=2.2,color='#d25d2d')
 for m,v in results.items():
  rate=v['cost_per_solved_usd']
  if rate is not None:ax.plot(xx,[0,cap*rate],label=name(m),lw=1.6)
 ax.set_xlabel('Решённые задачи/месяц',fontsize=8);ax.set_ylabel('USD/месяц',fontsize=8);ax.tick_params(labelsize=7);ax.grid(alpha=.22);ax.legend(fontsize=7,ncol=2,loc='upper left');fig.tight_layout()
 graph=out.parent/'inspector_cost.png';fig.savefig(graph,dpi=180);plt.close(fig);story.append(Image(str(graph),width=176*mm,height=52*mm))
else:p('Производительность не рассчитана: нет валидного знаменателя или данных.')
story.append(PageBreak())
sheet(4,'Кейсы и передача команде')
data=[['Кейс','Вход / ожидаемый результат']+[name(m) for m in results]]
labels=['Блокнот: черновик','Кружка: черновик','Лампа: черновик','Миска: черновик','Органайзер: черновик','Подставка: черновик','Нет брифа: уточнить','Конфликт: блокировать']
for i,label in enumerate(labels,1):
 cid=f'INS-{i:02}';d=[cid,label]
 for m in results:
  r=next((r for r in cases if r['model']==m and r['case_id']==cid),None);d.append(f"{r['solved']}/{r['runs']}" if r else 'н/д')
 data.append(d)
table(data,[18,70,29,29,30])
h('Что лежит в ZIP')
p('Исходники, кейсы, профиль маскота, неизменённый код CP2, реальные трассы JSONL, CSV с квантилями, сверка стоимости с кабинетом, экономическая модель, график и полный Markdown-отчёт. История V1 отдельно: прежние замеры не выдаются за результат нового опыта.')
h('Перед сдачей')
p('1. Команда согласует рабочий стиль маскота, проверяет несколько черновиков и запреты. 2. Запускает локальные тесты и анализ сохранённых трасс без расхода API. 3. После согласования создаёт отдельную ветку/PR и один участник сдаёт в Disputa.')
p('Материалы: закреплённая концепция БЯМ (Google Docs), PR №2 команды (e1cc396), описание чекпоинта 3 в Disputa, официальный тест производительности NVIDIA и карточки моделей. Ссылки и допущения — в Markdown-отчёте и server.json. Использована помощь ИИ в разработке, замерах и анализе. Публичной публикации и сдачи нет.','small')
def footer(c,d):
 c.setStrokeColor(colors.HexColor('#dce7ea'));c.line(17*mm,13*mm,193*mm,13*mm);c.setFont('DV',8);c.setFillColor(muted);c.drawString(17*mm,8*mm,'The Inspector  •  CP3 V2  •  Династия');c.drawRightString(193*mm,8*mm,str(d.page))
doc=SimpleDocTemplate(str(out),pagesize=(210*mm,297*mm),rightMargin=17*mm,leftMargin=17*mm,topMargin=15*mm,bottomMargin=18*mm)
doc.build(story,onFirstPage=footer,onLaterPages=footer)
