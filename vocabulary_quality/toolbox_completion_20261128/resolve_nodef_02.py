"""Apply five evidence-bound names and close three explicitly ambiguous proposals."""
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
    manifest = HERE / 'nodef_resolved_02.json'
    assert not manifest.exists(), 'Inspect existing recovery record before reapplying'
    batch = ROOT / 'vocabulary_quality/toolbox_nodef_20261129_round2'
    assert (batch / 'status.json').exists(), 'Finish checkpoint before revising entries'
    plan = json.loads((HERE / 'nodef_resolution_plan_02.json').read_text(encoding='utf-8'))
    for name in plan['evidence']:
        assert (ROOT / 'vocabulary_quality' / name).exists(), name
    baseline = json.loads((batch / 'baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    notes = service.read(service.review.decisions_path)
    assert all(notes[t]['state'] == 'deferred' for t in plan['notes'])
    fields = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
    before = {t: {k: current[t][k] for k in fields} for t in plan['notes']}
    assert all(not r['aliases'] for r in before.values())
    changes = [{'tag': t, 'entry': {**before[t], 'aliases': merge_aliases(before[t]['aliases'], aliases)}} for t, aliases in plan['additions'].items()]
    assert len(changes) <= 500
    overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    saved = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_notes_and_verification', 'before': before, 'changes': changes, 'history_file': saved['history_file'], 'plan': plan}
    write(manifest, record)
    review_revision = service.review_snapshot(directory)['revision']
    for t, note in plan['notes'].items():
        result = service.review.decide({'base_revision': review_revision, 'tag': t, **note, 'aliases': plan['additions'].get(t, [])})
        review_revision = result['revision']
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    for c in changes:
        assert all(after[c['tag']][k] == c['entry'][k] for k in fields)
    for t in set(plan['notes']) - set(plan['additions']):
        assert all(after[t][k] == before[t][k] for k in fields)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(new_overlay[t] == r for t, r in overlay.items())
    assert set(new_overlay) - set(overlay) == set(plan['additions'])
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    pending = [t for t, note in cold.read(cold.review.decisions_path).items() if note['state'] == 'deferred']
    record.update(state='applied_verified', manual_after=len(new_overlay), preserved_other_entries=len(overlay), remaining_deferred=pending)
    write(manifest, record)
    cold.publish(directory)
    print(json.dumps({'state': record['state'], 'updated': len(changes), 'rejected_new_proposals': 3, 'remaining_deferred': pending, 'manual_after': len(new_overlay)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
