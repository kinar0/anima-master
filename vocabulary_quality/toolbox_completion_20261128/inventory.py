import json
from pathlib import Path
import sys
from collections import Counter
BATCH=Path(__file__).resolve().parent;ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary
directory=Path(json.loads((ROOT/'vocabulary_quality/toolbox_deepseek_20261128_next1000/baseline.json').read_text(encoding='utf-8'))['directory'])
service=ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()),ROOT/'data/toolbox/review')
current,_,revision=service.current(directory); completed,pending=service.candidates(directory)
notes=service.read(service.review.decisions_path)
pending_tags={p['tag'] for p in pending}
result={'total_existing_tags':len(current),'modified':sum(r['modified'] for r in current.values()),
 'disabled':sum(r['disabled'] for r in current.values()),'deprecated':sum(bool(r['deprecated']) for r in current.values()),
 'missing_definition':sum(not r['definition'] for r in current.values()),'remaining_candidates':len(pending),
 'decisions_by_state':dict(Counter(n['state'] for n in notes.values())),
 'unreviewed_outside_candidates':[r['tag'] for r in current.values() if r['tag'] not in pending_tags and r['tag'] not in notes and not r['modified']],
 'grammar_followup':'全量初译后，沿已有英文动作与关系 tag 复查常用语序、自己/他人和被动表达，复用旧提案，不重新计费。'}
path=BATCH/'inventory.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if not isinstance(v,list)},ensure_ascii=False))
for tag in ('skirt_lift','dress_lift','assisted_exposure','clothes_lift','lifting_person'):
 if tag in current: print(json.dumps(current[tag],ensure_ascii=False))
