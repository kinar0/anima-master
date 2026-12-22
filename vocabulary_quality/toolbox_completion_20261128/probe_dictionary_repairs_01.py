"""Exercise ordinary sentences and close contrasts against the actual reference service."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

path=HERE/'dictionary_repair_probes_01.json';assert not path.exists(),'Preserve the prior observations'
assert json.loads((HERE/'propername_applied_02.json').read_text(encoding='utf-8'))['state']=='applied_verified'
base=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round1/baseline.json').read_text(encoding='utf-8'));directory=Path(base['directory']);library=ToolboxLibrary(ToolboxVocabulary())
cases=[
 ('chinese_peony','花瓶里插着芍药花。',True),
 ('chinese_peony','花瓶里插着牡丹花。',False),
 ('head_spikes','怪物头上的尖刺很长。',True),
 ('head_spikes','他留着蓬松的爆炸头。',False),
 ('double_bowtie','他戴着双层领结。',True),
 ('double_bowtie','她头上有双层蝴蝶结。',False),
 ('shirt_slip','她的衬衫滑开了，露出肚脐。',True),
 ('shirt_slip','她的衬衫下摆没塞进裤子。',False),
 ('top_pull','她的上衣被拉扯。',True),
 ('top_pull','她的裤子被拉扯。',False),
 ('open_cockpit','驾驶舱敞开着。',True),
 ('open_cockpit','驾驶舱没有敞开。',False),
 ('detached_horns','她有与头部分离的角。',True),
 ('detached_horns','她没有与头部分离的角。',False),
 ('sticky','桌面摸上去黏糊的。',True),
 ('sticky','桌面没有发黏。',False),
 ('animal_earrings','她戴着动物造型耳环。',True),
 ('animal_ear_earrings','她戴着动物造型耳环。',False),
 ('animal_ear_earrings','她的动物耳朵上戴着耳环。',True),
 ('animal_earrings','她的动物耳朵上戴着耳环。',False),
]
rows=[]
for tag,text,expected in cases:
    probe=library.probe(directory,text);candidates=[r['tag'] for r in probe['diagnostics'].get('candidates',[])]
    rows.append({'tag':tag,'text':text,'expected':expected,'retrieved':tag in candidates,'candidates':candidates})
record={'cases':rows,'observed_expected':sum(r['expected']==r['retrieved'] for r in rows),'count':len(rows),'mismatches':[r for r in rows if r['expected']!=r['retrieved']],'limitation':'20个本地召回及近邻案例，不是通用准确率或端到端生图。语义取舍有独立英文与原站证据，未仅为了让案例通过而改解析器。'}
path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record,ensure_ascii=False))
