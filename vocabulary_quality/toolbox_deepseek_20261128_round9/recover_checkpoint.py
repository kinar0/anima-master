"""Recover a successful reply rejected for a numeric-only alias, without re-paying."""
import json
from pathlib import Path
import shutil
import sys
import time
BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
sys.path.insert(0, str(ROOT))
from noun_translation_batch import parse_translation, save_checkpoint

manifest = BATCH / 'checkpoint_recovery.json'
assert not manifest.exists()
path = ROOT / 'data/toolbox/review/translated.json'
before = json.loads(path.read_text(encoding='utf-8'))
planned = json.loads((BATCH / 'baseline.json').read_text(encoding='utf-8'))['planned_tags']
frozen = json.loads((BATCH / 'current.json').read_text(encoding='utf-8'))
next_tags = [t for t in planned if t not in {r['tag'] for r in before}][:25]
source = ROOT / 'data/toolbox/review/transcripts/1795882556177803600.json'
raw = json.loads(source.read_text(encoding='utf-8'))
rows = json.loads(raw['response'])
assert [r['tag'] for r in rows] == next_tags
assert [r for r in rows if '404' in r['aliases']] == [{'tag': "404_(girls'_frontline)", 'aliases': ['404小队', '404']}]
for row in rows:
    if row['tag'] == "404_(girls'_frontline)":
        row['aliases'].remove('404')
effective = json.dumps(rows, ensure_ascii=False)
parsed = parse_translation(effective, [{**frozen[t], 'current_aliases': frozen[t]['aliases']} for t in next_tags], alias_limit=8, allow_latin_aliases=True)
shutil.copyfile(path, BATCH / 'before-checkpoint-recovery.json')
assert json.loads(path.read_text(encoding='utf-8')) == before
for attempt in range(10):
    try:
        save_checkpoint(path, before + parsed)
        break
    except PermissionError:
        if attempt == 9:
            raise
        time.sleep(.1 * (attempt + 1))
assert json.loads(path.read_text(encoding='utf-8')) == before + parsed
manifest.write_text(json.dumps({'source': str(source), 'reason': '模型已回复；404纯数字别名被既有格式规则拒绝。仅省略此提案，保留404小队；旧词库不变。', 'omitted': {'tag': "404_(girls'_frontline)", 'alias': '404'}, 'effective_response': rows, 'saved_before': len(before), 'saved_after': len(before) + 25, 'raw_response_changed': False, 'new_model_calls': 0}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'recovered': 25, 'in_batch': sum(t in {r['tag'] for r in before + parsed} for t in planned), 'new_model_calls': 0}))
