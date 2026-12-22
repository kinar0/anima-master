"""Cold-read verification and compact recovery/accounting record."""
from curation import *

baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
planned=baseline['planned_tags']; directory=Path(baseline['directory'])
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
notes=service.read(service.review.decisions_path)
assert all(t in notes and notes[t]['state']!='pending' for t in planned)
current,_,_=service.current(directory)
decisions=json.loads((BATCH/'decisions.json').read_text(encoding='utf-8'))
assert all(current[r['tag']]['aliases']==r['after'] for r in decisions)
transcripts=[]; usage={'input_other':0,'input_cached':0,'output':0}
for path in (service.root/'transcripts').glob('*.json'):
    if path.stat().st_mtime_ns < (BATCH/'baseline.json').stat().st_mtime_ns: continue
    r=json.loads(path.read_text(encoding='utf-8'))
    # Exact taskbook suffix begins with the English-tag-only request list.
    prompt=r['prompt']; suffix=prompt[prompt.index('['):]
    try: requested=json.loads(suffix)
    except json.JSONDecodeError: requested=json.loads(suffix.replace('\\"','"'))
    tags=[v['tag'] for v in requested]
    if not set(tags)<=set(planned): continue
    shutil.copyfile(path,BATCH/path.name)
    transcripts.append({'record':path.name,'requested_tags':tags,'seconds':r['elapsed_seconds']})
    for k in usage: usage[k]+=r['usage'].get(k,0)
assert len(transcripts)==40 and sum(len(t['requested_tags']) for t in transcripts)==1000
completed,pending=service.candidates(directory)
status={**json.loads((BATCH/'applied.json').read_text(encoding='utf-8')),
 'batch':'2026-11-28 next1000','initial_model_calls':len(transcripts),'model_requested_tags':1000,
 'model_returned_tags':999,'locally_compiled_missing_tag':'character_print',
 'model_verification_calls':0,'wiki_definitions_read':sum(len(json.loads(p.read_text(encoding='utf-8'))) for p in BATCH.glob('wiki-*.json')),
 'usage':usage,'cumulative_checkpoint_rows':len(completed),'remaining_candidates':len(pending),
 'pending_in_scope':0,'next_tags':[r['tag'] for r in pending[:10]],
 'limits':'逐词查看初译差异，集中修订疑点；保留的旧别名并非全部经过单独语义验收。费用未换算，usage 为实际记录 token。',
 'restore':'before.json 为写入前 local_overrides 完整快照；恢复时必须对照 application-1/2 仅撤回本批差异，保护后续编辑。审核断点的 before-* 与原始模型回复均已保留。'}
(BATCH/'model_usage.json').write_text(json.dumps({'usage':usage,'calls':transcripts},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(BATCH/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines=['# Toolbox 词库续译记录（2026-11-28）','',
 f"处理 1000 词：更新 {status['imported']}，保留 {status['keep_current']}，暂缓 {len(DEFERRED)}。",
 f"新增 {status['new_aliases']} 个别名，删除 {status['removed_aliases']} 个明确错误或语言问题别名；逐项理由见 removal_review.json。",
 f"DeepSeek Flash 初译 40 次，25 词/次；999 个返回项，character_print 漏项由本地编纂。整批模型复核 0 次。",
 f"实际用量：{usage}。原站定义读取 {status['wiki_definitions_read']} 项，英文原文见 wiki-*.json。",
 '', '重点取舍：v_over_eye 保留手势语义；reverse_outfit 为遮盖部位反转；people 为背景人物；two-sided_jacket 为内外异色/异纹；cropped_shoulders 为肩颈以下省略留白；upturned_eyes 为向上瞟而非翻白眼；lowleg 为低腿口；sleeves_pushed_up 为撸袖。',
 '', '原始回复有重复引号和漏项两处异常，恢复记录见 response_recovery*.json，没有为成功项重新计费。',
 '', '保存经现有审核服务及 revision 校验分两批应用，scope_tags 限定本轮。冷读逐项对照全部 1000 词；此前 2790 条本地维护和四份原始词库散列保持不变。',
 '', '暂缓：', *[f'- {t}：{reason}' for t,reason in DEFERRED.items()],
 '', status['limits'], '', status['restore'], '',f"剩余候选 {len(pending)}；下一词 {pending[0]['tag']}。"]
(BATCH/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(status,ensure_ascii=False))
