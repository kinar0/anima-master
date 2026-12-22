"""Apply reviewed data in two bounded scopes through the existing review service."""
from curation import *

FIELDS=('aliases','definition','trap','contrasts','categories','disabled')
def write(name,value):
    (BATCH/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
    directory=Path(baseline['directory']);planned=baseline['planned_tags']
    frozen=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
    proposals=json.loads((BATCH/'translated.json').read_text(encoding='utf-8'))
    assert len(planned)==len(proposals)==1000 and [r['tag'] for r in proposals]==planned
    assert set(OVERRIDES)<=set(planned) and set(REMOVALS)<=set(planned) and set(DEFERRED)<=set(planned)
    decisions=[]
    for row in proposals:
        tag=row['tag'];old=frozen[tag]['aliases'];aliases=OVERRIDES.get(tag,row['aliases'])
        if tag in DEFERRED:
            decisions.append({'tag':tag,'state':'deferred','aliases':[],'before':old,'after':old,'note':DEFERRED[tag]})
            continue
        removals=REMOVALS.get(tag,{})
        after=merge_aliases(old,aliases,removals)
        state='modified' if old!=after else 'keep_current'
        note='集中核对英文词义和新旧差异；保留准确旧别名，共有中文不作全局唯一过滤。'
        if tag in OVERRIDES:note+=' 模型提案已按词义或原站资料修订。'
        if removals:note+=' 删除仅限本批逐项记录的明确错误/语言或拼接字段问题。'
        decisions.append({'tag':tag,'state':state,'aliases':aliases,'before':old,'after':after,
                          'initial_aliases':row['aliases'],'removals':removals,'note':note})
    changes=[r for r in decisions if r['state']=='modified']
    summary={'target':'toolbox','reviewed':len(decisions),'planned_changes':len(changes),
             'keep_current':sum(r['state']=='keep_current' for r in decisions),
             'deferred':list(DEFERRED),'new_aliases':sum(len(set(r['after'])-set(r['before'])) for r in changes),
             'removed_aliases':sum(len(set(r['before'])-set(r['after'])) for r in changes),'applied':False}
    write('decisions.json',decisions);write('removal_review.json',REMOVALS);write('preview.json',summary)
    if not args.apply:
        print(json.dumps(summary,ensure_ascii=False));return
    if (BATCH/'applied.json').exists():raise RuntimeError('Already applied; retain the original recovery record')
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    before=json.loads((BATCH/'before.json').read_text(encoding='utf-8'))['entries']
    # The user explicitly requested these three grammar additions after this
    # batch's baseline. Permit only the exact already-recorded edits.
    expected_prior=dict(before)
    grammar_path=ROOT/'vocabulary_quality/toolbox_completion_20261128/skirt_expression_review.json'
    grammar=json.loads(grammar_path.read_text(encoding='utf-8'))
    for change in grammar['changes']:
        tag=change['tag']
        assert tag not in planned and before[tag]==grammar['before'][tag]
        expected_prior[tag]=change['entry']
    current,_,_=service.current(directory)
    for tag in planned:
        if not (BATCH/('application-1.json' if tag in planned[:500] else 'application-2.json')).exists():
            assert all(current[tag][k]==frozen[tag][k] for k in FIELDS),f'Preserve later edit: {tag}'
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==v for n,v in baseline['original_files_sha256'].items())
    overlay=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(overlay[tag]==entry for tag,entry in expected_prior.items())
    removals_path=service.root/'removal_review.json'
    saved=json.loads(removals_path.read_text(encoding='utf-8')) if removals_path.exists() else {}
    for tag,values in REMOVALS.items():saved.setdefault(tag,{}).update(values)
    removals_path.write_text(json.dumps(saved,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    revision=service.review_snapshot(directory)['revision']
    existing=service.read(service.review.decisions_path)
    for i,row in enumerate(decisions):
        note={k:row[k] for k in ('state','aliases','note')}
        if note['state']=='keep_current': note['aliases']=[]
        if existing.get(row['tag'])!=note:
            for attempt in range(8):
                try:
                    result=service.review.decide({'base_revision':revision,'tag':row['tag'],**note})
                    revision=result['revision'];break
                except PermissionError:
                    if attempt==7:raise
                    time.sleep(.1*(attempt+1))
        if (i+1)%200==0:print(json.dumps({'review_notes_saved':i+1}),flush=True)
    for part,scope in enumerate((planned[:500],planned[500:]),1):
        path=BATCH/f'application-{part}.json'
        if path.exists():continue
        current,_,_=service.current(directory)
        actual_plan=[r for r in service.reviewed_changes(current,service.read(service.review.decisions_path)) if r['tag'] in scope]
        expected={r['tag'] for r in changes if r['tag'] in scope}
        assert {r['tag'] for r in actual_plan}==expected
        write(f'pending-{part}.json',actual_plan)
        result=service.apply_reviewed(directory,revision,tags=scope)
        assert result['imported']==len(expected)
        record=max(service.root.glob('applied-*.json'),key=lambda p:p.stat().st_mtime_ns)
        shutil.copyfile(record,path)
        print(json.dumps({'saved_part':part,**result},ensure_ascii=False),flush=True)
    cold=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),service.root)
    current,_,_=cold.current(directory)
    for row in decisions:
        assert current[row['tag']]['aliases']==row['after']
        assert all(current[row['tag']][k]==frozen[row['tag']][k] for k in FIELDS if k!='aliases')
    after=json.loads((directory/'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(after[tag]==entry for tag,entry in expected_prior.items())
    assert set(after)-set(before)=={r['tag'] for r in changes}
    assert all(hashlib.sha256((directory/n).read_bytes()).hexdigest()==v for n,v in baseline['original_files_sha256'].items())
    summary.update(applied=True,imported=len(changes),manual_after=len(after),preserved_prior_manual=len(before),source_files_unchanged=True,cold_read_all_1000=True)
    write('applied.json',summary)
    cold.publish(directory)
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
