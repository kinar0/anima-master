"""Keep semantic counterexamples, including ambiguous alias recall, observable."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
f=HERE/'semantic_probes_04.json';assert not f.exists()
assert json.loads((HERE/'semantic_applied_04.json').read_text('utf-8'))['state']=='applied_verified'
b=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round2/baseline.json').read_text('utf-8'))
library=ToolboxLibrary(ToolboxVocabulary());directory=Path(b['directory'])
cases=[('under_fire','士兵遭到枪火射击。',True),('under_fire','他遭到拳脚攻击。',False),('under_fire','他正遭到攻击。',False),('sky_surfing','她踩着物体在空中冲浪。',True),('sky_surfing','她正在驭器飞行。',False),('armlock','他从腋下扣住对方。',True),('armlock','他正在对敌人施展十字固。',False),('stitching','她正在用针线缝合。',True),('stitching','衣服上已经有缝线痕迹。',False),('place_name','画面写着地名。',True),('place_name','人物正站在街道上。',False)]
rows=[]
for tag,text,expected in cases:
 r=library.probe(directory,text);tags=[c['tag'] for c in r['diagnostics'].get('candidates',[])];rows.append({'target':tag,'text':text,'expected':expected,'retrieved':tag in tags,'candidates':tags})
record={'cases':rows,'count':len(rows),'observed_expected':sum(r['expected']==r['retrieved'] for r in rows),'mismatches':[r for r in rows if r['expected']!=r['retrieved']],'limitation':'候选召回并非整句语义判定。缝线既可作缝纫动作也可作名词，保留合法旧用法而补误读提醒；若仅有成品线迹仍召回，单列检索歧义，不自动删词或改生成解析。无模型、生图调用。'}
f.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps({k:record[k] for k in ['count','observed_expected','mismatches']},ensure_ascii=False))
