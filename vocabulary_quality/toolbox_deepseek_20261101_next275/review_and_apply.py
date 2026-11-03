"""Record the reviewed continuation batch and apply via the shared Toolbox API."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from config_defaults import flatten_config
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def main():
    artifact=Path(__file__).parent
    if (artifact/'applied.json').exists():raise ValueError('本批已应用，不能覆盖原清单')
    core=ROOT.parents[2]
    config_path=core/'data/config/astrbot_plugin_anima_master_config.json'
    config=flatten_config(json.loads(config_path.read_text(encoding='utf-8-sig')))
    directory=Path(config['toolbox_vocabulary_path']).resolve()
    if directory!=(ROOT/'data/toolbox/tagdb').resolve():raise ValueError('本批仅处理插件内已核对副本')
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    translated=service.read(service.translated)
    first=json.loads((artifact.parent/'toolbox_deepseek_20261101/translated.json').read_text(encoding='utf-8'))
    first_tags={r['tag'] for r in first}
    rows=[r for r in translated if r['tag'] not in first_tags]
    if len(rows)!=275 or len(translated)!=325:raise ValueError('本批仅验收这 275 词，不接受变化后的断点')
    verified={r['tag']:r['approved_aliases'] for r in service.read(service.verified)}
    adjustments=json.loads((artifact/'reviewer_adjustments.json').read_text(encoding='utf-8'))
    dispositions=json.loads((artifact/'reviewer_dispositions.json').read_text(encoding='utf-8'))
    assert (set(adjustments)|set(dispositions))<={r['tag'] for r in rows}
    current,_,_=service.current(directory)
    notes={}
    for row in rows:
        tag=row['tag']
        if tag in dispositions:
            notes[tag]={**dispositions[tag],'aliases':[]};continue
        aliases=adjustments.get(tag,verified[tag])
        state='modified' if aliases!=verified[tag] else 'proposed'
        if not aliases:state='deferred'
        elif set(aliases)==set(current[tag]['aliases']):state='keep_current'
        notes[tag]={'state':state,'aliases':aliases if state in {'proposed','modified'} else [],
                    'note':'逐词审查英文与新译文，采用自然常用称呼；准确的英文缩写和专有名词保留。纠正词义、部位、服装层级、人数、动作和程度差异；跨词冲突另行检查，不以模型同意作为验收依据。'}
    (artifact/'reviewer_manifest.json').write_text(json.dumps(notes,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'reviewed':len(notes),'states':dict(Counter(n['state'] for n in notes.values()))},ensure_ascii=False),flush=True)
    if '--apply' not in sys.argv:return
    protected=[config_path,*list((core/'data/plugin_data/astrbot_plugin_anima_master').glob('noun_translation*.json'))]
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    overlay=directory/'local_overrides.json'
    before=json.loads(overlay.read_text(encoding='utf-8'))['entries']
    revision=service.review_snapshot(directory)['revision']
    existing_notes=service.read(service.review.decisions_path)
    for tag,note in notes.items():
        if existing_notes.get(tag)==note:continue
        for attempt in range(5):
            try:
                revision=service.review.decide({'base_revision':revision,'tag':tag,**note})['revision']
                break
            except PermissionError:
                if attempt==4:raise
                time.sleep(.05*(attempt+1))
    records_before=set(service.root.glob('applied-*.json'))
    result=service.apply_reviewed(directory,revision)
    after=json.loads(overlay.read_text(encoding='utf-8'))['entries']
    assert all(after[t]==v for t,v in before.items()),'已有人工维护被覆盖'
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in hashes.items()),'名词配置或断点被修改'
    added=set(after)-set(before)
    assert added<={r['tag'] for r in translated},'出现未审查词条'
    applied_path=next(iter(set(service.root.glob('applied-*.json'))-records_before))
    application=json.loads(applied_path.read_text(encoding='utf-8'))
    shutil.copy2(applied_path,artifact/'application_record.json')
    scope={r['tag'] for r in rows}
    transcripts=[]
    (artifact/'transcripts').mkdir(exist_ok=True)
    for path in sorted((service.root/'transcripts').glob('*.json')):
        t=json.loads(path.read_text(encoding='utf-8'))
        verify='待审核：' in t['prompt']
        inputs=json.loads(t['prompt'].split('待审核：',1)[1] if verify else t['prompt'].split('\n',1)[1])
        if not any(r['tag'] in scope for r in inputs):continue
        assert all(set(r)==({'tag','aliases'} if verify else {'tag'}) for r in inputs)
        shutil.copy2(path,artifact/'transcripts'/path.name);transcripts.append(t)
    for name in ('translated.json','verified.json','catalog.json','decisions.json','latin_alias_restored.json'):
        shutil.copy2(service.root/name,artifact/name)
    report={**result,'reviewed':len(notes),'states':dict(Counter(n['state'] for n in notes.values())),
            'previous_overrides_preserved':len(before),'overrides_after':len(after),
            'blocked_tags':sorted(t for t,n in notes.items() if n['state'] in {'proposed','modified'} and t not in after),
            'protected_file_hashes':hashes,'calls':len(transcripts),
            'seconds':round(sum(t['elapsed_seconds'] for t in transcripts),3),
            'usage':{k:sum(t['usage'][k] for t in transcripts) for k in ('input_other','input_cached','output')}}
    (artifact/'applied.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='protected_file_hashes'},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
