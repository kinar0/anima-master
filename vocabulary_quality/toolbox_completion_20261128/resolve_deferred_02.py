"""Apply two evidenced corrections and close three proposals without new aliases."""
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


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    manifest = HERE / 'deferred_resolved_02.json'
    assert not manifest.exists(), 'Inspect existing recovery record; do not reapply'
    assert json.loads((HERE / 'grammar_applied_03.json').read_text(encoding='utf-8'))['state'] == 'applied_verified'
    plan = json.loads((HERE / 'deferred_resolution_plan_02.json').read_text(encoding='utf-8'))
    evidence = json.loads((HERE / 'deferred_alias_evidence_01.json').read_text(encoding='utf-8'))
    pairs = {(row['antecedent_name'], row['consequent_name']) for record in evidence for row in record.get('rows', []) if row.get('status') == 'active'}
    assert {('incoming_food', 'feeding_viewer'), ('ship_name', 'pairing_name')} <= pairs
    baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_round9/baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    old_notes = service.read(service.review.decisions_path)
    assert all(old_notes[t]['state'] == 'deferred' for t in plan['notes'])
    fields = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
    before = {t: {k: current[t][k] for k in fields} for t in plan['notes']}
    changes = [{'tag': tag, 'entry': {**before[tag], 'aliases': merge_aliases(before[tag]['aliases'], aliases, plan['removals'].get(tag))}} for tag, aliases in plan['additions'].items()]
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    saved = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_notes_and_verification', 'before': before, 'changes': changes, 'history_file': saved['history_file'], 'plan': plan}
    write(manifest, record)
    review_revision = service.review_snapshot(directory)['revision']
    for tag, note in plan['notes'].items():
        result = service.review.decide({'base_revision': review_revision, 'tag': tag, **note, 'aliases': plan['additions'].get(tag, [])})
        review_revision = result['revision']
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    for change in changes:
        assert all(after[change['tag']][k] == change['entry'][k] for k in fields)
    for tag in set(plan['notes']) - set(plan['additions']):
        assert all(after[tag][k] == before[tag][k] for k in fields)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(new_overlay[t] == value for t, value in overlay.items() if t not in plan['additions'])
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    record.update(state='applied_verified', manual_after=len(new_overlay), preserved_other_entries=len(overlay) - len(set(overlay) & set(plan['additions'])))
    write(manifest, record)
    cold.publish(directory)
    print(json.dumps({'state': record['state'], 'updated': len(changes), 'unchanged': 3, 'manual_after': len(new_overlay)}), flush=True)


if __name__ == '__main__':
    main()
