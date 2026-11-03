"""Recover a recorded reply with one confirmed punctuation-only tag typo."""
import json
from pathlib import Path
import sys
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from noun_translation_batch import parse_translation,save_checkpoint
record=ROOT/'data/toolbox/review/transcripts/1793606729067648500.json'
raw=json.loads(record.read_text(encoding='utf-8'))
requested=json.loads(raw['prompt'].split('\n',1)[1])
rows=json.loads(raw.get('effective_response',raw['response']))
assert len(rows)==len(requested)==25
differences=[(i,a['tag'],b['tag']) for i,(a,b) in enumerate(zip(requested,rows)) if a['tag']!=b['tag']]
assert differences==[(5,'low-braided_long_hair','low_braided_long_hair')]
rows[5]['tag']='low-braided_long_hair'
current=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
sources=[{**current[r['tag']],'current_aliases':current[r['tag']]['aliases']} for r in requested]
parsed=parse_translation(json.dumps(rows,ensure_ascii=False),sources,alias_limit=8,allow_latin_aliases=True)
checkpoint=ROOT/'data/toolbox/review/translated.json'
done=json.loads(checkpoint.read_text(encoding='utf-8'))
assert not {r['tag'] for r in parsed}&{r['tag'] for r in done}
save_checkpoint(checkpoint,done+parsed)
(BATCH/'response_recovery.json').write_text(json.dumps({'source':str(record),'correction':differences,'recovered_tags':[r['tag'] for r in parsed],'new_model_calls':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Recovered 25 recorded proposals; no new model call.')
