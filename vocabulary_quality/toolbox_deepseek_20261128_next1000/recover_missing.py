import json
from pathlib import Path
import sys
BATCH=Path(__file__).resolve().parent; ROOT=BATCH.parents[1]
sys.path.insert(0,str(ROOT))
from noun_translation_batch import parse_translation,save_checkpoint
from scripts.toolbox_deepseek_batch import discard_invalid_aliases
record=max((ROOT/'data/toolbox/review/transcripts').glob('*.json'),key=lambda p:p.stat().st_mtime_ns)
raw=json.loads(record.read_text(encoding='utf-8'))
effective,omitted=discard_invalid_aliases(raw['response']); rows=json.loads(effective)
current=json.loads((BATCH/'current.json').read_text(encoding='utf-8'))
checkpoint=ROOT/'data/toolbox/review/translated.json';done=json.loads(checkpoint.read_text(encoding='utf-8'))
planned=json.loads((BATCH/'baseline.json').read_text(encoding='utf-8'))['planned_tags']
pending=[t for t in planned if t not in {r['tag'] for r in done}][:25]
assert len(rows)==24 and set(pending)-{r['tag'] for r in rows}=={'character_print'}
rows.insert(pending.index('character_print'),{'tag':'character_print','aliases':[]})
assert [r['tag'] for r in rows]==pending
sources=[{**current[t],'current_aliases':current[t]['aliases']} for t in pending]
parsed=parse_translation(json.dumps(rows,ensure_ascii=False),sources,alias_limit=8,allow_latin_aliases=True)
parsed[pending.index('character_print')]['recovery_note']='模型漏项，空提案仅占断点；本地人工编纂，不宣称模型已初译。'
save_checkpoint(checkpoint,done+parsed)
(BATCH/'response_recovery_missing.json').write_text(json.dumps({'source':str(record),'recovered_model_rows':24,'local_empty_placeholder':'character_print','omitted_aliases':omitted,'new_model_calls':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Recovered 24 model rows; character_print queued for local compilation.')
