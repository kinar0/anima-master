"""Archive actual model evidence and verify the complete applied 1,000-tag scope."""
from curation import *

def write(name,value):
    (BATCH/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
applied=json.loads((BATCH/'applied.json').read_text(encoding='utf-8'))
decisions=json.loads((BATCH/'decisions.json').read_text(encoding='utf-8'))
planned=set(baseline['planned_tags']);directory=Path(baseline['directory'])
initial=[];research=[];requested=[]
for path in (ROOT/'data/toolbox/review/transcripts').glob('*.json'):
    row=json.loads(path.read_text(encoding='utf-8'))
    try:items=json.loads(row['prompt'].split('\n',1)[1]);tags={r['tag'] for r in items}
    except (KeyError,ValueError,TypeError):continue
    if tags and tags<=planned:
        assert all(set(r)=={'tag'} for r in items)
        (BATCH/'transcripts').mkdir(exist_ok=True)
        shutil.copyfile(path,BATCH/'transcripts'/path.name)
        initial.append(row);requested.extend(r['tag'] for r in items)
for path in (ROOT/'data/toolbox/review/research').glob('*.json'):
    row=json.loads(path.read_text(encoding='utf-8'))
    if set(row['input_tags'])&planned:
        (BATCH/'research').mkdir(exist_ok=True)
        shutil.copyfile(path,BATCH/'research'/path.name);research.append(row)
assert len(initial)==40 and len(requested)==1000 and set(requested)==planned
assert len(requested)==len(set(requested))
sources=[s for row in research for s in row['sources']]
write('sources.json',sources)
usage={'initial_calls':len(initial),'research_calls':sum(r['model_calls'] for r in research),
       'wiki_lookup_attempts':len(sources),'wiki_definitions_found':sum('body' in r for r in sources),
       'usage':{k:sum(r['usage'].get(k,0) for r in initial+research) for k in ('input_other','input_cached','output')},
       'initial_response_seconds':round(sum(r['elapsed_seconds'] for r in initial),3),
       'research_elapsed_seconds':round(sum(r['elapsed_seconds'] for r in research),3),
       'note':'模型响应/联网耗时不代表端到端耗时；一组tag连字符误写已从原始回复人工校正恢复，无重复翻译调用。'}
write('model_usage.json',usage)

service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
current,_,revision=service.current(directory)
# The original definition incorrectly describes spoken language; the official wiki is about written text.
tag='ranguage'
definition='文字中出现不熟练使用语言造成的拼写或语法错误，不限英语或日语，也不只限L/R混淆。'
if not (BATCH/'metadata_application.json').exists():
    alias_records=[r for part in (1,2) for r in json.loads((BATCH/f'application-{part}.json').read_text(encoding='utf-8'))['changes']]
    expected={r['tag']:r['entry'] for r in alias_records}
    overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert overlay[tag]==expected[tag],f'Preserve later edit: {tag}'
    assert any(s['tag']==tag and s.get('body','').startswith('Written text') for s in sources)
    entry={**overlay[tag],'definition':definition}
    write('metadata_review.json',{'tag':tag,'before':overlay[tag],'after':entry,'basis':'research/ 中的官方 ranguage 定义，明确为 written text。'})
    for attempt in range(8):
        try:
            result=service.library.save_many(directory,[{'tag':tag,'entry':entry}],base_revision=revision);break
        except PermissionError:
            if attempt==7:raise
            time.sleep(.1*(attempt+1))
    write('metadata_application.json',result)

cold=ToolboxLibrary(ToolboxVocabulary())
cold_rows,_,_=ToolboxBatchReview(cold,service.root).current(directory)
frozen=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
for row in decisions:
    entry=cold_rows[row['tag']]
    assert entry['aliases']==row['after']
    for field in ('definition','trap','contrasts','categories','disabled'):
        expected=definition if row['tag']==tag and field=='definition' else frozen[row['tag']][field]
        assert entry[field]==expected
checks={'两条尾巴':'two_tails','多个戒指':'multiple_rings','插在地上':'planted',
        '背部凹沟':'median_furrow','闭眼面对他人':'facing_another','同公司角色联动':'company_connection',
        '声痕':'tacet_mark_(wuthering_waves)','千年科学学园校徽':'millennium_science_school_logo'}
# Use the exact reviewed expression for the back, rather than inventing a new synonym for the check.
checks.pop('背部凹沟');checks['背部中线']='median_furrow'
for query,term in checks.items():assert any(r['tag']==term for r in cold.service.search(directory,query)),(query,term)
rejected={'two_tails':['双马尾'],'multiple_rings':['多个圆环','多重环'],
          'median_furrow':['人中沟','上唇中沟'],'deep_skin':['深肤色','黑皮肤'],
          'no_shirt':['无上衣','光膀子','赤膊'],'deformed':['畸形'],
          'sideways_mouth':['歪嘴','撇嘴'],'tacet_mark_(wuthering_waves)':['休止符标记(鸣潮)']}
for term,aliases in rejected.items():
    saved=cold_rows[term]['aliases']
    assert not set(saved)&set(aliases),(term,saved)
for term,alias in [('erune','Erune'),('game_controller','gamepad'),('alternate_universe','AU'),('netorare','NTR')]:
    assert alias in cold_rows[term]['aliases']
before=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
after=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
assert all(after[t]==entry for t,entry in before.items())
assert set(after)-set(before)=={r['tag'] for r in decisions if r['state']=='modified'}
assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==v for n,v in baseline['original_files_sha256'].items())
status={**applied,'state':'applied','metadata_clarified':['ranguage'],'model_calls':usage['initial_calls']+usage['research_calls'],
        'cold_lookup_checks':checks,'rejected_model_aliases_checked':rejected,'english_tag_only_inputs_verified':True}
write('status.json',status)
service.publish(directory)
esc=lambda s:s.replace('|','\\|').replace('\n',' ')
lines=['# Toolbox 1000 词批量校对','',
       f"处理1000词：更新{status['imported']}条、保留{status['keep_current']}条、暂缓{len(status['deferred'])}条。新增{status['new_aliases']}项别名，移除{status['removed_aliases']}项有明确理由的旧字段。",'',
       f"DeepSeek初译{usage['initial_calls']}次，仅提供英语tag。对少数特殊用法追加{usage['research_calls']}次模型调用及{usage['wiki_lookup_attempts']}次原站查询，取得{usage['wiki_definitions_found']}份精确标题定义。没有全批再次模型复核或重译。",'',
       '准确旧名默认保留；同一tag按NFKC/首尾空白/大小写去重，不同tag共享中文不自动删除。专名和常见缩写保持。删除的逐项依据见removal_review.json；没有把模型批准或查过原站当作正确性保证。',
       '确认并保留 facing_another 的闭眼限定，拒绝 no_shirt 的赤裸上身译法；two_tails 不译双马尾，multiple_rings 不译多重圆环，deep_skin 不译深色皮肤，median_furrow 不译人中。',
       'ranguage 的旧释义误写为说外语，依原站明确改为书面文字拼写/语法错误；其余元数据与分类保持。',
       f"此前{len(before)}条维护逐项保持；累计{len(after)}条本地维护。分两个500词范围通过已有维护服务保存，冷读取本批全部1000词、示例检索和四份源文件散列检查通过。这里只说明本批审查范围，不代表全库已完成。",'',
       '一次模型将low-braided_long_hair的连字符误写为下划线；原始记录保留，确认位置/数量和唯一差异后恢复25词，不重复计费。见response_recovery.json。','',
       '| tag | 状态 | 旧别名 | 审核后 |','| --- | --- | --- | --- |']
for row in decisions:lines.append('| '+row['tag']+' | '+row['state']+' | '+esc('、'.join(row['before']))+' | '+esc('、'.join(row['after']))+' |')
(BATCH/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(status,ensure_ascii=False))
