import json
from pathlib import Path
import sys
BATCH=Path(__file__).resolve().parent
ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from noun_translation_batch import parse_translation,save_checkpoint
from scripts.toolbox_deepseek_batch import discard_invalid_aliases
record=max((ROOT/'data/toolbox/review/transcripts').glob('*.json'),key=lambda p:p.stat().st_mtime_ns)
raw=json.loads(record.read_text(encoding='utf-8'))
assert raw['response'].startswith('[\n  {""tag""')
corrected=raw['response'].replace('""','"')
effective,omitted=discard_invalid_aliases(corrected)
rows=json.loads(effective)
current=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
requested=[t for t in json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))['planned_tags']]
checkpoint=ROOT/'data/toolbox/review/translated.json'
done=json.loads(checkpoint.read_text(encoding='utf-8'))
pending=[t for t in requested if t not in {r['tag'] for r in done}]
assert [r['tag'] for r in rows]==pending[:25]
sources=[{**current[r['tag']],'current_aliases':current[r['tag']]['aliases']} for r in rows]
parsed=parse_translation(effective,sources,alias_limit=8,allow_latin_aliases=True)
save_checkpoint(checkpoint,done+parsed)
(BATCH/'response_recovery.json').write_text(json.dumps({'source':str(record),'correction':'重复双引号恢复为单个 JSON 双引号；内容和顺序不变','omitted_aliases':omitted,'effective_response':effective,'recovered_tags':[r['tag'] for r in parsed],'new_model_calls':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Recovered 25 recorded proposals without a new model call.')
