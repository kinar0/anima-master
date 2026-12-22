"""Verify a completed scoped batch, account actual calls and advance the goal ledger."""
import hashlib,json,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
BATCH=ROOT/'vocabulary_quality'/sys.argv[1]
assert BATCH.resolve().parent==(ROOT/'vocabulary_quality').resolve()
baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
applied=json.loads((BATCH/'applied.json').read_text(encoding='utf-8'))
decisions=json.loads((BATCH/'decisions.json').read_text(encoding='utf-8'))
planned=baseline['planned_tags']; directory=Path(baseline['directory'])
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
notes=service.read(service.review.decisions_path);current,_,_=service.current(directory)
assert all(t in notes and notes[t]['state']!='pending' for t in planned)
assert all(current[r['tag']]['aliases']==r['after'] for r in decisions)
assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==h for n,h in baseline['original_files_sha256'].items())
before=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
after=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
assert all(after[tag]==entry for tag,entry in before.items())
calls=[];usage={'input_other':0,'input_cached':0,'output':0};requested_tags=[]
folder=BATCH/'transcripts';folder.mkdir(exist_ok=True)
for path in (service.root/'transcripts').glob('*.json'):
    if path.stat().st_mtime_ns<(BATCH/'baseline.json').stat().st_mtime_ns:continue
    row=json.loads(path.read_text(encoding='utf-8'));suffix=row['prompt'][row['prompt'].index('['):]
    try: requested=json.loads(suffix)
    except json.JSONDecodeError:requested=json.loads(suffix.replace('\\"','"'))
    tags=[r['tag'] for r in requested]
    if not set(tags)<=set(planned):continue
    shutil.copyfile(path,folder/path.name);requested_tags.extend(tags)
    calls.append({'record':path.name,'tags':tags,'seconds':row['elapsed_seconds']})
    for k in usage:usage[k]+=row['usage'].get(k,0)
assert set(requested_tags)==set(planned)
completed,pending=service.candidates(directory)
status={**applied,'model_calls':len(calls),'model_verification_calls':0,'usage':usage,
 'wiki_lookups':sum(len(json.loads(p.read_text(encoding='utf-8'))) for p in BATCH.glob('wiki-*.json')),
 'cumulative_checkpoint_rows':len(completed),'remaining_default_candidates':len(pending),
 'next_tags':[r['tag'] for r in pending[:10]],'pending_in_batch':0,
 'limitation':'逐词查看新旧差异，集中修订疑点；保留的旧别名不代表已全部重新验收。仅本地维护，非端到端生图验证。'}
(BATCH/'model_usage.json').write_text(json.dumps({'usage':usage,'calls':calls},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(BATCH/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines=['# Toolbox 全库完成目标检查点','',
 f"本批 {len(planned)} 词：更新 {applied['imported']}，保留 {applied['keep_current']}，暂缓 {len(applied['deferred'])}。新增别名 {applied['new_aliases']}；逐项有理由删除 {applied['removed_aliases']}。",
 f"模型初译 {len(calls)} 次、整批复核0次；实际记录token {usage}，未换算费用。",
 '', '按原站定义和自然中文核对动作/状态、主客体、颜色、数量、部位、方向和日常表达。具体取舍见curation.py、decisions.json、removal_review.json及wiki-*.json。',
 '', '保存采用原审核服务、revision和scope_tags范围校验，两批最多500词；冷读核对全部本批词条，四份原始词库散列和之前人工维护不变。',
 '', '恢复参考before.json、before-*与application-1/2.json。恢复前逐项比较后续编辑，不可直接覆盖后续维护。',
 '',status['limitation'],'',f"默认候选余 {len(pending)}；全库目标仍active，还需处理无释义、既有动作词表达及暂缓项。"]
(BATCH/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
progress_path=ROOT/'vocabulary_quality/toolbox_completion_20261128/progress.json'
progress=json.loads(progress_path.read_text(encoding='utf-8'))
if BATCH.name not in progress['completed_checkpoints']:progress['completed_checkpoints'].append(BATCH.name)
progress.update(current_batch=None,current_batch_scope='本批已保存、冷读核验、完成实际模型用量记录。继续下一个检查点。',
 remaining_default_candidates=len(pending),next_tag=pending[0]['tag'] if pending else None,manual_entries=len(after))
progress_path.write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(status,ensure_ascii=False))
