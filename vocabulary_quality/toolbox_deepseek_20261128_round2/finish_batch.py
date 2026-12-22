from curation import *
baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
applied=json.loads((BATCH/'applied.json').read_text(encoding='utf-8'))
planned=baseline['planned_tags'];directory=Path(baseline['directory'])
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
notes=service.read(service.review.decisions_path)
assert all(t in notes and notes[t]['state']!='pending' for t in planned)
current,_,_=service.current(directory)
decisions=json.loads((BATCH/'decisions.json').read_text(encoding='utf-8'))
assert all(current[r['tag']]['aliases']==r['after'] for r in decisions)
calls=[];usage={'input_other':0,'input_cached':0,'output':0}
for path in (service.root/'transcripts').glob('*.json'):
    if path.stat().st_mtime_ns<(BATCH/'baseline.json').stat().st_mtime_ns: continue
    row=json.loads(path.read_text(encoding='utf-8'));suffix=row['prompt'][row['prompt'].index('['):]
    try: requested=json.loads(suffix)
    except json.JSONDecodeError: requested=json.loads(suffix.replace('\\"','"'))
    tags=[r['tag'] for r in requested]
    if not set(tags)<=set(planned):continue
    shutil.copyfile(path,BATCH/path.name)
    calls.append({'record':path.name,'requested_tags':tags,'seconds':row['elapsed_seconds']})
    for k in usage:usage[k]+=row['usage'].get(k,0)
assert len(calls)==40 and sum(len(c['requested_tags']) for c in calls)==1000
completed,pending=service.candidates(directory)
status={**applied,'model_calls':40,'model_verification_calls':0,'usage':usage,
 'wiki_lookups':sum(len(json.loads(p.read_text(encoding='utf-8'))) for p in BATCH.glob('wiki-*.json')),
 'cumulative_checkpoint_rows':len(completed),'remaining_default_candidates':len(pending),
 'next_tags':[r['tag'] for r in pending[:10]],'pending_in_batch':0,
 'intentional_prior_changes':'已保护本批准备后由用户明确要求新增的skirt_lift、dress_lift、clothes_lift表达，记录在toolbox_completion_20261128/skirt_expression_review.json。',
 'limitation':'逐词查看新旧差异并集中审核疑点；未对全部保留的旧别名作逐项重新验收；本地试查不代表端到端生图验证。'}
(BATCH/'model_usage.json').write_text(json.dumps({'usage':usage,'calls':calls},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(BATCH/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines=['# Toolbox 持续完成目标：第二批1000词','',
 f"已写入 {status['imported']} 词；保持 {status['keep_current']} 词；暂缓 {len(DEFERRED)} 词。新增别名 {status['new_aliases']}，有理由删除 {status['removed_aliases']}。",
 '', '集中审核主动/被动、归属、身体部位及服装限定。补充衣服被别人掀起、把脚踝捆住等自然表达。',
 '原站定义纠正：come_hither 是诱惑邀请眼神，并非招手；on_lap 是膝上动物；enpera 是围巾上蓬出的头发；skirt_tug 是向下拉裙摆遮挡；sideways 是画面侧转而非人面向侧边；3others/6+others 保留角色性别计数含义。',
 '', f"DeepSeek Flash 40次初译，无全批模型复核。实际token用量 {usage}；未换算费用。",
 '', '暂缓项：',*[f'- {tag}：{reason}' for tag,reason in DEFERRED.items()],
 '', '原始回复及用量已保留；before.json和before-*为本批快照，application-1/2.json限定实际变更。恢复需比对后续维护，不能覆盖后续人工编辑。',
 '', status['intentional_prior_changes'], '', status['limitation'],
 '',f"默认队列余 {len(pending)}，下一个 {pending[0]['tag']}；全库目标仍active，还包括无释义和已有动作词表达复查。"]
(BATCH/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
progress_path=ROOT/'vocabulary_quality/toolbox_completion_20261128/progress.json'
progress=json.loads(progress_path.read_text(encoding='utf-8'))
if BATCH.name not in progress['completed_checkpoints']:progress['completed_checkpoints'].append(BATCH.name)
progress.update(current_batch=None,current_batch_scope='第二批1000词保存、冷读、原文件散列核验均完成。继续默认候选队列。',
 remaining_default_candidates=len(pending),next_tag=pending[0]['tag'],manual_entries=applied['manual_after'])
progress_path.write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(status,ensure_ascii=False))
