"""Generate only exact, existing English color+noun tags using reviewed terms."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

batch=Path(__file__).parent
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
rows,_,_=service.current(ROOT/'data/toolbox/tagdb')
known={r['tag'] for r in service.read(service.translated)}
for path in (ROOT/'vocabulary_quality').glob('*/candidates.tsv'):
    if path.parent.name.startswith('toolbox_direct_20261102_'):continue
    known.update(line.split('\t',1)[0] for line in path.read_text(encoding='utf-8').splitlines()[1:] if line.strip())
spec=json.loads((batch/'color_terms.json').read_text(encoding='utf-8'))
proposals={}
for tag,row in rows.items():
    if row['modified'] or row['disabled'] or row['deprecated'] or tag in known:continue
    for color,forms in spec['colors'].items():
        if not tag.startswith(color+'_'):continue
        noun=spec['nouns'].get(tag[len(color)+1:])
        if not noun:continue
        aliases=[forms[0]+noun[0]]
        if len(forms[1])>1:aliases.append(forms[1]+noun[0])
        elif noun[0]==noun[1] or tag.endswith(('_hair','_boots','_shoes','_socks','_wings')):
            aliases.append(forms[1]+noun[1])
        if noun[0]!=noun[1]:aliases.append(forms[0]+noun[1])
        proposals[tag]=list(dict.fromkeys(aliases))
items=sorted(proposals.items(),key=lambda x:(-rows[x[0]]['count'],x[0]))
(batch/'color_candidates.json').write_text(json.dumps(dict(items),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for index,offset in enumerate(range(0,len(items),400),1):
    destination=ROOT/f'vocabulary_quality/toolbox_direct_20261102_color{index:02d}'
    destination.mkdir(exist_ok=True)
    if (destination/'applied.json').exists():raise ValueError('已有写入记录，不能覆盖本批候选')
    (destination/'candidates.tsv').write_text('tag\taliases\n'+''.join(t+'\t'+'|'.join(a)+'\n' for t,a in items[offset:offset+400]),encoding='utf-8')
print(json.dumps({'exact_color_tags':len(items),'batches':(len(items)+399)//400,'reviewed_nouns':len(spec['nouns'])},ensure_ascii=False))
