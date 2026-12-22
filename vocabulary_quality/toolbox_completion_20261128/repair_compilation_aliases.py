"""Correct one task-created slash-delimiter error without touching prior aliases."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TASK=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
manifest=TASK/'compilation_alias_repair.json'
if manifest.exists():raise RuntimeError('Already repaired; keep the existing recovery record')
batch=ROOT/'vocabulary_quality/toolbox_deepseek_20261128_round3'
baseline=json.loads((batch/'baseline.json').read_text(encoding='utf-8'))
directory=Path(baseline['directory']);tag='yes-no_pillow'
review=next(r for r in json.loads((batch/'decisions.json').read_text(encoding='utf-8')) if r['tag']==tag)
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
current,_,revision=service.current(directory)
overlay_before=service.read(directory/'local_overrides.json')['entries']
assert current[tag]['aliases']==review['after'], 'Preserve later edits; inspect this item again'
reasons={'YES':'本任务将YES/NO枕误按斜杠拆分，新增了缺少枕头对象的YES。',
 'NO枕':'本任务误拆YES/NO枕形成半个词，不能代表完整的YES/NO枕。'}
assert all(a in review['after'] and a not in review['before'] for a in reasons)
entry={k:current[tag][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
before=dict(entry)
entry['aliases']=[a for a in entry['aliases'] if a not in reasons]
assert entry['aliases']==[a for a in current[tag]['aliases'] if a not in reasons]
uva_tag='uva_academy_school_uniform'
uva_source=ROOT/'vocabulary_quality/toolbox_deepseek_20261128_round4/decisions.json'
uva_review=next(r for r in json.loads(uva_source.read_text(encoding='utf-8')) if r['tag']==uva_tag)
assert current[uva_tag]['aliases']==uva_review['after'], 'Preserve later Uva edits'
uva_before={k:current[uva_tag][k] for k in ('aliases','definition','trap','contrasts','categories','disabled')}
uva_entry={**uva_before,'aliases':[a for a in uva_before['aliases'] if a!='宝石学院制服(宝可梦)']}
assert '宝石学院制服(宝可梦)' in uva_before['aliases']
removal_review={tag:reasons,uva_tag:{'宝石学院制服(宝可梦)':'本批原站定义确认是宝可梦紫的Uva（葡萄）学院，不是宝石学院。'}}
repair_dir=TASK/'alias_repairs';repair_dir.mkdir(exist_ok=True)
(repair_dir/'removal_review.json').write_text(json.dumps(removal_review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
result=service.library.save_many(directory,[{'tag':tag,'entry':entry},{'tag':uva_tag,'entry':uva_entry}],base_revision=revision)
cold=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),service.root)
actual,_,_=cold.current(directory)
assert actual[tag]['aliases']==entry['aliases'] and 'YES/NO枕' in actual[tag]['aliases']
assert actual[uva_tag]['aliases']==uva_entry['aliases']
overlay_after=cold.read(directory/'local_overrides.json')['entries']
assert set(overlay_before)==set(overlay_after)
assert all(overlay_after[t]==v for t,v in overlay_before.items() if t not in {tag,uva_tag})
assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in baseline['original_files_sha256'].items())
manifest.write_text(json.dumps({'state':'applied','tag':tag,'before':before,'after':entry,'removal_review':reasons,
 'source_review':str(batch/'decisions.json'),'history_file':result['history_file'],
 'uva_correction':{'tag':uva_tag,'before':uva_before,'after':uva_entry,'source_review':str(uva_source),'reason':removal_review[uva_tag]},
 'other_entries_unchanged':True,'source_files_unchanged':True,
 'note':'撤回本任务误编译出的两个新增项，保留完整YES/NO枕及旧别名；另依据原站定义删除Uva旧译中的宝石学院误称。原批次证据不改写。'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'repaired':tag,'removed':list(reasons),'aliases':entry['aliases']},ensure_ascii=False))
