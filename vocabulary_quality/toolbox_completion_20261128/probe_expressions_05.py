"""Observe actual local reference retrieval; preserve misses without parser edits."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
path=HERE/'expression_probes_05.json';assert not path.exists()
assert json.loads((HERE/'expression_applied_05.json').read_text('utf-8'))['state']=='applied_verified'
b=json.loads((ROOT/'vocabulary_quality/toolbox_nodef_20261129_round2/baseline.json').read_text('utf-8'))
library=ToolboxLibrary(ToolboxVocabulary());directory=Path(b['directory'])
cases=[
('licking_leg','腿被舔着。','他用手拍着腿。'),
('blood_on_shoulder','肩膀上沾着血。','手掌上沾着血。'),
('bug_bite','她被虫子咬了。','她戴着虫子造型的发卡。'),
('frog_on_head','头上有青蛙。','青蛙在地上。'),
('wash_cloth','她拿着洗脸巾。','她拿着擦桌子的抹布。'),
('drinking_blood','吸血鬼正在饮用血液。','吸血鬼嘴角沾着血。'),
('snake_wrapped_around_neck','脖子被蛇缠住。','蛇缠绕在树枝上。'),
('spitting_on_another','他被别人吐口水。','他向地上吐口水。'),
('holding_feet','她用手抓住脚。','她用手抓住帽子。'),
('holding_own_hand','她自己的双手握在一起。','她握着另一个人的手。'),
('pinky_to_mouth','小指靠近自己的嘴唇。','小指靠近别人的嘴唇。'),
('sailor_moon_pose','她摆出水手月亮变身姿势。','她摆出我要代替月亮惩罚你的登场姿势。'),
('heart_bikini','她穿着心形罩杯比基尼。','她穿着带心形印花的比基尼。'),
('giving_flower','他把花递给别人。','他正在浇花。'),
('holding_gag','她手里拿着口塞。','她嘴里戴着口塞。'),
('headband_around_neck','她脖子上套着头带。','她把头带戴在额头上。'),
('food_on_legs','腿上放着食物。','桌上放着食物。'),
]
rows=[]
for tag,positive,negative in cases:
 for sentence,expected in [(positive,True),(negative,False)]:
  result=library.probe(directory,sentence);tags=[r['tag'] for r in result['diagnostics'].get('candidates',[])]
  rows.append({'target':tag,'text':sentence,'expected':expected,'retrieved':tag in tags,'candidates':tags})
record={'cases':rows,'count':len(rows),'observed_expected':sum(r['expected']==r['retrieved'] for r in rows),'mismatches':[r for r in rows if r['expected']!=r['retrieved']],'limitation':'仅17组本地自然句及近邻反例；额外候选也留存。不是整体准确率、任意人名插入或端到端生图验证。未为了匹配用例修改解析器。'}
path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps({k:record[k] for k in ['count','observed_expected','mismatches']},ensure_ascii=False))
