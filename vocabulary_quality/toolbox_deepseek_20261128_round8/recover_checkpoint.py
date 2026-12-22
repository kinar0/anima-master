"""Recover a completed model reply after Windows denied checkpoint replacement."""
import json
from pathlib import Path
import shutil
import sys
import time
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from noun_translation_batch import parse_translation
from scripts.toolbox_deepseek_batch import discard_invalid_aliases

checkpoint=ROOT/'data/toolbox/review/translated.json'
temporary=checkpoint.with_suffix('.json.tmp')
done=json.loads(checkpoint.read_text(encoding='utf-8'))
pending=json.loads(temporary.read_text(encoding='utf-8'))
assert pending[:len(done)]==done and len(pending)==len(done)+25
record=ROOT/'data/toolbox/review/transcripts/1795880770291894700.json'
raw=json.loads(record.read_text(encoding='utf-8'))
effective,omitted=discard_invalid_aliases(raw['response'])
rows=json.loads(effective)
baseline=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))
current=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
next_tags=[t for t in baseline['planned_tags'] if t not in {r['tag'] for r in done}]
assert [r['tag'] for r in rows]==next_tags[:25]
sources=[{**current[r['tag']],'current_aliases':current[r['tag']]['aliases']} for r in rows]
parsed=parse_translation(effective,sources,alias_limit=8,allow_latin_aliases=True)
assert pending[len(done):]==parsed
shutil.copyfile(checkpoint,BATCH/'before-checkpoint-recovery.json')
shutil.copyfile(temporary,BATCH/'recovered-temp.json')
for attempt in range(15):
    try:
        temporary.replace(checkpoint)
        break
    except PermissionError:
        if attempt==14:raise
        time.sleep(.2*(attempt+1))
assert json.loads(checkpoint.read_text(encoding='utf-8'))==pending
(BATCH/'checkpoint_recovery.json').write_text(json.dumps({
    'source':str(record),'reason':'WinError 5 replacing translated.json after successful reply',
    'saved_before':len(done),'saved_after':len(pending),'recovered_tags':[r['tag'] for r in parsed],
    'omitted_aliases':omitted,'raw_response_changed':False,'new_model_calls':0
},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recovered':len(parsed),'checkpoint':len(pending),'new_model_calls':0}))
