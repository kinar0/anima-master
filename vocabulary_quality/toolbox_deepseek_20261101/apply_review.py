"""Apply this explicitly reviewed batch via the existing review and Toolbox services."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from config_defaults import flatten_config
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    artifact=Path(__file__).parent
    if args.apply and (artifact/'applied.json').exists():
        raise ValueError('本批已应用，保留原验收清单；后续请另建批次，不覆盖本批报告')
    core=ROOT.parents[2]
    config_path=core/'data/config/astrbot_plugin_anima_master_config.json'
    config=flatten_config(json.loads(config_path.read_text(encoding='utf-8-sig')))
    directory=Path(config['toolbox_vocabulary_path']).resolve()
    if directory!=(ROOT/'data/toolbox/tagdb').resolve():
        raise ValueError('本批仅适用于已核对的插件内 Toolbox 副本')
    service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
    rows=service.read(service.translated)
    decisions=json.loads((artifact/'reviewer_decisions.json').read_text(encoding='utf-8'))
    keep={'long_sleeves','ribbon','white_shirt','collarbone','short_sleeves'}
    expected=set(decisions)|keep|{'shoes'}
    if {r['tag'] for r in rows}!=expected:
        raise ValueError('断点已变化，本批只验收首 50 词')
    approved={r['tag']:r['approved_aliases'] for r in service.read(service.verified)}
    current,_,_=service.current(directory)
    # The checkpoint is fixed; existing hand edits remain protected by apply_reviewed.
    notes={}
    for row in rows:
        tag=row['tag']
        if tag in keep:
            notes[tag]={'state':'keep_current','aliases':[], 'note':'现有常用中文准确，新提案无需替换当前别名，无需新增覆盖。'}
        elif tag=='shoes':
            notes[tag]={'state':'deferred','aliases':[], 'note':'来源限定低帮闭合鞋，泛称鞋子范围更广；暂缓，需另核实标签边界。'}
        else:
            aliases=decisions[tag]
            notes[tag]={'state':'proposed' if aliases==approved[tag] else 'modified','aliases':aliases,
                'note':'逐词对照英文、原释义与近邻概念；保留数量/构图/颜色/对象限定，移除日语写法、日式字形、泛称和歧义短词。模型同意不等于最终语义验收。'}
    print(json.dumps({'reviewed':len(notes),'states':dict(Counter(n['state'] for n in notes.values()))},ensure_ascii=False))
    if not args.apply:return
    overlay=directory/'local_overrides.json'
    before=json.loads(overlay.read_text(encoding='utf-8'))['entries']
    # Reading these hashes ensures the workflow does not accidentally alter noun configuration/checkpoints.
    protected=[config_path,*list((core/'data/plugin_data/astrbot_plugin_anima_master').glob('noun_translation*.json'))]
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    revision=service.review_snapshot(directory)['revision']
    for tag,note in notes.items():
        revision=service.review.decide({'base_revision':revision,'tag':tag,**note})['revision']
    result=service.apply_reviewed(directory,revision)
    after=json.loads(overlay.read_text(encoding='utf-8'))['entries']
    assert all(after[tag]==entry for tag,entry in before.items()), '已有维护被改动'
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in hashes.items())
    for name in ('translated.json','verified.json','catalog.json','decisions.json','last_run.json'):
        shutil.copy2(service.root/name,artifact/name)
    (artifact/'transcripts').mkdir(exist_ok=True)
    transcripts=[]
    for path in sorted((service.root/'transcripts').glob('*.json')):
        shutil.copy2(path,artifact/'transcripts'/path.name)
        transcripts.append(json.loads(path.read_text(encoding='utf-8')))
    report={**result,'reviewed':len(notes),'states':dict(Counter(n['state'] for n in notes.values())),
            'previous_overrides_preserved':len(before),'overrides_after':len(after),'protected_file_hashes':hashes,
            'calls':len(transcripts),'seconds':round(sum(t['elapsed_seconds'] for t in transcripts),3),
            'usage':{k:sum(t['usage'][k] for t in transcripts) for k in ('input_other','input_cached','output')}}
    (artifact/'applied.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
