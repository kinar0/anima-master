"""Save a bounded, manually authored definition plan without changing other fields."""
import argparse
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


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    plan_path = args.plan.resolve()
    assert plan_path.is_relative_to(HERE)
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    assert plan['state'] == 'manually_curated'
    definitions = plan['definitions']
    assert 1 <= len(definitions) <= 500
    assert all(isinstance(s, str) and 1 <= len(s.strip()) <= 100 for s in definitions.values())
    scope = json.loads((HERE / 'scope_existing_tags.json').read_text(encoding='utf-8'))
    assert set(definitions) <= set(scope['tags'])
    baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_nodef_20261129_round2/baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    notes = service.read(service.review.decisions_path)
    assert all(notes.get(t, {}).get('state') in {'modified', 'proposed', 'keep_current'} for t in definitions)
    fields = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
    before = {t: {k: current[t][k] for k in fields} for t in definitions}
    assert all(not r['definition'] and r['aliases'] and not r['disabled'] for r in before.values()), 'Never overwrite later or nonempty definitions'
    changes = [{'tag': t, 'entry': {**before[t], 'definition': meaning}} for t, meaning in definitions.items()]
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in scope['original_files_sha256'].items())
    manifest = plan_path.with_name(plan_path.stem.replace('_plan_', '_applied_') + '.json')
    preview = plan_path.with_name(plan_path.stem + '_preview.json')
    assert not manifest.exists(), 'Inspect existing recovery record; do not reapply'
    write(preview, {'base_revision': revision, 'before': before, 'changes': changes, 'plan': str(plan_path), 'apply': args.apply})
    if not args.apply:
        print(json.dumps({'manually_reviewed': len(changes), 'empty_definitions_only': True, 'apply': False})); return
    overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    backup = plan_path.with_name(plan_path.stem + '_before_overlay.json')
    assert not backup.exists(), 'Inspect existing recovery backup before retrying'
    write(backup, {'entries': overlay, 'revision': revision})
    saved = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_cold_verification', 'before': before, 'changes': changes,
              'history_file': saved['history_file'], 'plan': str(plan_path), 'overlay_backup': str(backup)}
    write(manifest, record)
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    for change in changes:
        assert all(after[change['tag']][k] == change['entry'][k] for k in fields)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert set(new_overlay) == set(overlay) | set(definitions), 'Only reviewed existing tags may acquire overrides'
    assert all(new_overlay[t] == row for t, row in overlay.items() if t not in definitions)
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in scope['original_files_sha256'].items())
    record.update(state='applied_verified', updated=len(changes), manual_after=len(new_overlay),
                  preserved_other_entries=len(set(overlay) - set(definitions)), source_files_unchanged=True,
                  limitation='短释义冷读验证；自然句的参考召回另行实测，非端到端生图。')
    write(manifest, record)
    cold.publish(directory)
    print(json.dumps({k: record[k] for k in ('state', 'updated', 'manual_after', 'preserved_other_entries', 'source_files_unchanged')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
