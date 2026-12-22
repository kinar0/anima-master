"""Reconcile the 419 maintained action/relation candidates and expression evidence."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

frozen = json.loads((HERE / 'grammar_candidates.json').read_text(encoding='utf-8'))
assert len(frozen) == 419
baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_round9/baseline.json').read_text(encoding='utf-8'))
directory = Path(baseline['directory'])
service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
current, _, revision = service.current(directory)
targets = {}
probes = []
for suffix in ('01', '02', '03'):
    plan = json.loads((HERE / f'grammar_review_{suffix}.json').read_text(encoding='utf-8'))
    applied = json.loads((HERE / f'grammar_applied_{suffix}.json').read_text(encoding='utf-8'))
    assert applied['state'] == 'applied_verified'
    for tag, aliases in plan['additions'].items():
        assert set(aliases) <= set(current[tag]['aliases']), tag
        targets[tag] = f'grammar_applied_{suffix}.json'
        phrase = aliases[0]
        result = applied['probes'][phrase]['diagnostics'].get('candidates', [])
        probes.append({'tag': tag, 'phrase': phrase, 'matched': tag in {r['tag'] for r in result}, 'record': targets[tag]})
rows = []
for row in frozen:
    tag = row['tag']
    assert all(current[tag][key] == row[key] for key in ('definition', 'trap', 'contrasts', 'categories', 'disabled')), tag
    assert set(row['aliases']) <= set(current[tag]['aliases']), tag
    if tag in targets:
        state, record = 'expression_added', targets[tag]
    elif tag in {'skirt_lift', 'dress_lift', 'clothes_lift'}:
        state, record = 'prior_skirt_expression_reviewed', 'skirt_expression_review.json'
    elif tag == 'holding_legs':
        state, record = 'ambiguous_preserved', 'grammar_review_03.json'
    elif tag == 'implied_ass_grab':
        state, record = 'evidence_missing_preserved', 'grammar_review_03.json'
    else:
        state, record = 'existing_natural_aliases_retained', 'grammar_candidates.json'
    rows.append({'tag': tag, 'state': state, 'record': record})
assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
result = {'scope': 'grammar_candidates.json的419个既有维护动作/关系词，不等于全库所有动作词', 'revision': revision, 'reviewed': len(rows), 'counts': dict(Counter(row['state'] for row in rows)), 'rows': rows, 'probes_tested': len(probes), 'probe_hits': sum(row['matched'] for row in probes), 'probe_misses': [row for row in probes if not row['matched']], 'limitations': '检索缺口仍保留，不改变解析链路；未执行端到端生图，不宣称任意人名插入、否定或句法均已支持。原旧别名保留不等于全部重新验收。'}
(HERE / 'grammar_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result[key] for key in ('reviewed', 'counts', 'probes_tested', 'probe_hits')}, ensure_ascii=False))
