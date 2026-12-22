"""Resolve evidenced proposals, preserving unrelated entries and source files."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

FIELDS = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
ADDITIONS = {
    'shoes': ['包脚低帮鞋', '闭口低帮鞋'],
    'sword': ['刀剑', '剑类武器'],
    'frown': ['面露不悦', '不悦的表情'],
    'lifted_by_tail': ['尾巴把衣服掀起来', '裙摆被尾巴顶起', '衣服被尾巴撩起'],
    'arms_across_body': ['双臂向相反侧横伸且不交叉'],
    'mating_press': ['种付位']
}
REMOVALS = {
    'arms_across_body': {
        '双臂展开（向两侧伸展）': '原站指双臂横过身体、向相反侧伸展而不交叉，不是普通向外张开双臂。',
        '双臂展开': '普通张开双臂没有双臂横过身体的姿势限定。'
    },
    'mating_press': {'种付けプレス': '日文混写，保留已有中文名称。'}
}
AMBIGUOUS = [
    'skirt_hold', 'presenting', 'fur', 'grinding', 'pot', 'spirit', 'visor',
    'leg_hold', 'holding_person', 'blue_visor', 'yellow_visor', 'pilot_suit',
    'pouty_lips', 'indian_clothes', 'hands_on_own_breasts', 'texture',
    'hand_on_breast', 'washing', 'gleam', 'hoop', 'hand_gesture'
]
RATIONALE = {
    'shoes': '原站限定闭口、不到脚踝的鞋；新增说法保留范围，不使用靴子、拖鞋、凉鞋泛称。',
    'sword': '原站包括直或弯、单或双刃的剑类兵器，列出katana、saber和dao；不是仅西式长剑，也不是厨刀。',
    'frown': '原站定义是不悦、不赞同、烦恼等负面表情，通常伴皱眉，但不等于仅有眉头皱起。',
    'lifted_by_tail': '原站明确是尾巴掀起裙子或其他衣物，受事是衣物；拒绝拎尾巴提人的新译。',
    'arms_across_body': '原站要求双臂分别横过身体、向相反侧伸展且不交叉；常近似平行，可处于头顶、胸前、腰前等高度。',
    'mating_press': '仅按原站体位类别保留既有中文术语，删除日文混写，不新增场景或提示词。'
}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    manifest = HERE / 'deferred_resolved_01.json'
    assert not manifest.exists(), 'Already applied; inspect the recovery record'
    assert json.loads((HERE / 'grammar_applied_02.json').read_text(encoding='utf-8'))['state'] == 'applied_verified'
    baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_round8/baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    notes = service.read(service.review.decisions_path)
    targets = set(ADDITIONS) | set(AMBIGUOUS)
    assert all(notes[t]['state'] == 'deferred' for t in targets), 'Preserve later decisions'
    evidence = {}
    for path in sorted((ROOT / 'vocabulary_quality').glob('toolbox_deepseek_*/wiki-*.json')):
        for row in json.loads(path.read_text(encoding='utf-8')):
            if row['tag'] in targets and row.get('body'):
                evidence[row['tag']] = {**row, 'record': str(path.relative_to(ROOT))}
    assert set(evidence) == targets
    for tag in AMBIGUOUS:
        assert ('ambiguous' in evidence[tag]['body'].lower() or tag in {'pilot_suit', 'indian_clothes', 'gleam'})
    hashes = {n: hashlib.sha256((directory / n).read_bytes()).hexdigest() for n in baseline['original_files_sha256']}
    assert hashes == baseline['original_files_sha256']
    before = {t: {k: current[t][k] for k in FIELDS} for t in targets}
    changes = []
    for tag, aliases in ADDITIONS.items():
        entry = {**before[tag], 'aliases': merge_aliases(before[tag]['aliases'], aliases, REMOVALS.get(tag))}
        if tag == 'arms_across_body':
            entry['definition'] = '双臂分别横过身体向相反侧伸展，但彼此不交叉；通常近似平行，可位于头顶、胸前或腰前等高度。'
        if entry != before[tag]:
            changes.append({'tag': tag, 'entry': entry})
    write(HERE / 'deferred_resolution_plan_01.json', {'changes': changes, 'reject_new_proposals': AMBIGUOUS, 'evidence': evidence, 'before': before, 'removals': REMOVALS, 'rationale': RATIONALE})
    print(json.dumps({'reviewed': len(targets), 'changes': len(changes), 'rejected_new_proposals': len(AMBIGUOUS), 'apply': args.apply}), flush=True)
    if not args.apply:
        return
    overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    result = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_notes_and_verification', 'before': before, 'changes': changes, 'history_file': result['history_file'], 'original_files_sha256': hashes, 'removals': REMOVALS, 'rejected_new_proposals': AMBIGUOUS}
    write(manifest, record)
    review_revision = service.review_snapshot(directory)['revision']
    for tag in sorted(targets):
        state = 'rejected' if tag in AMBIGUOUS else 'modified'
        note = ('原站明确为歧义或分流页；拒绝本轮泛称新译，保留现有数据，不擅自迁移canonical。见deferred_resolution_plan_01.json原站证据。' if tag in AMBIGUOUS else RATIONALE[tag])
        saved = service.review.decide({'base_revision': review_revision, 'tag': tag, 'state': state, 'aliases': [] if tag in AMBIGUOUS else ADDITIONS[tag], 'note': note})
        review_revision = saved['revision']
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    for change in changes:
        assert all(after[change['tag']][k] == change['entry'][k] for k in FIELDS)
    for tag in AMBIGUOUS:
        assert all(after[tag][k] == before[tag][k] for k in FIELDS)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    modified = {r['tag'] for r in changes}
    assert all(new_overlay[tag] == value for tag, value in overlay.items() if tag not in modified)
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == v for n, v in hashes.items())
    record.update(state='applied_verified', preserved_other_entries=len(overlay) - len(set(overlay) & modified), manual_after=len(new_overlay), limitation='拒绝新提案不表示歧义旧别名已全部重新验收；未自动禁用或迁移旧标签。')
    write(manifest, record)
    cold.publish(directory)
    print(json.dumps({k: record[k] for k in ('state', 'manual_after', 'preserved_other_entries')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
