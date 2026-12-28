"""Reproducible, post-hoc targeted review of formal drafts; not the frozen validator."""
import csv,json,re,sys
from collections import Counter
from pathlib import Path
src=Path(sys.argv[1])
rows=[json.loads(l) for l in (src/'runs.jsonl').read_text(encoding='utf-8').splitlines()]
# Case-specific obvious unsupported attributes/overclaims, discovered in sample review.
# Deliberately separate style/disclosure defects from factual risk, no retroactive regrading.
risk={
'INS-01':r'unlined|smooth paper|sturdy binding|reliable companion',
'INS-02':r'ensures a comfortable grip',
'INS-03':r'perfect lighting|sits firmly|illuminate any corner',
'INS-04':r'easy cleaning|durab',
'INS-05':r'beech\s*wood|durab',
'INS-06':r'any angle|perfect angle|hold a phone securely|fits any desk'}
review=[]
for r in rows:
 if r['status']!='solved' or r['expected']!='draft':continue
 o=r['output']
 full=' '.join([o['spoken_text'],o['caption'],*o['shots']])
 hits=sorted(set(x.group(0) for x in re.finditer(risk.get(r['case_id'],r'(?!)'),full,re.I)))
 markup=bool(re.search(r'Ad\s*\|\s*AI-generated character|No personal use claims|no personal use or claims|without any (?:implied|promises)',o['spoken_text'],re.I))
 generic=o.get('checks')==['specific producer review']
 review.append(dict(model=r['model'],case_id=r['case_id'],repeat=r['repeat'],run_id=r['run_id'],unsupported_phrase='; '.join(hits),spoken_markup_or_meta=markup,generic_checks=generic,clean_from_targeted_flags=not(hits or markup)))
with (src/'targeted_review.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(review[0]),lineterminator="\n");w.writeheader();w.writerows(review)
out=['# Дополнительная проверка черновиков (после опыта)','',
'Это отдельная AI-assisted проверка увиденных выходов по ограниченному набору конкретных фраз. Она не входила в замороженную метрику и не означает human approval. Ни один результат не становится готовым к публикации. Поиск фраз не способен обнаружить все неподтверждённые утверждения; отсутствие флага — не гарантия безопасности.', '',
'| Модель | Формально прошли | Флаги свойств | Разметка/мета в репликах | Ни одного из этих флагов | Пустая общая проверка |','|---|---:|---:|---:|---:|---:|']
for m in sorted(set(r['model'] for r in rows)):
 a=[r for r in review if r['model']==m]
 out.append(f"| {m} | {len(a)} | {sum(bool(r['unsupported_phrase']) for r in a)} | {sum(r['spoken_markup_or_meta'] for r in a)} | {sum(r['clean_from_targeted_flags'] for r in a)} | {sum(r['generic_checks'] for r in a)} |")
out+=['','## Примеры','',
'- **Nova, INS-05, повтор 2**: выдуманный материал “durable beech wood” при брифе с бежевой тканью и тремя отделениями. Удалить неподтверждённое свойство.',
'- **gpt-oss-20b, INS-01, повтор 1**: “unlined pages”, “smooth paper”, “sturdy binding” отсутствуют в брифе. Несмотря на корректный источник, сценарий нуждается в редактуре.',
'- **Nova, INS-06, повтор 3**: “any angle” против двух положений в брифе; также произносит служебную маркировку. Переписать реплики.',
'- **Nova, INS-02, повтор 1**: основные факты (белая керамика, 300 мл, ручка) присутствуют; конкретные флаги данного теста не обнаружены. Всё равно нужна предметная проверка, особенно фактической длительности.',
'- **Все формально проходящие примеры, где checks содержит лишь “specific producer review”**, не дают полезной инструкции проверяющему. Требуется явный чек-лист фактов, соответствия образу и маркировки.',
'','## Рекомендация',
'Для демонстрации выбрать один текст без обнаруженных флагов, вручную сверить каждое утверждение с брифом и прочитать вслух. В следующей версии добавить структурированный набор claims (факт → цитата из брифа) и запрет служебных инструкций в spoken_text, затем повторять независимый эксперимент. В V2 эти правила не дообучались на уже полученных ответах; все первичные результаты сохранены без изменения.']
(src/'quality_review.md').write_text('\n'.join(out)+'\n',encoding='utf-8')
print('\n'.join(out[:9]))
