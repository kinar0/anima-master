"""Resolve two no-definition proposals from archived primary text evidence."""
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


def main():
    batch = ROOT / 'vocabulary_quality/toolbox_nodef_20261129_round1'
    manifest = HERE / 'nodef_resolved_01.json'
    assert not manifest.exists(), 'Inspect existing recovery record before reapplying'
    assert (batch / 'status.json').exists()
    refs = json.loads((batch / 'deferred_references_02.json').read_text(encoding='utf-8'))
    bodies = {r['title']: r['body'] for q in refs for r in q['rows']}
    assert '[[hobble]]' in bodies['tag_group:sex_objects']
    assert 'mighty sailor' in bodies['justice_nova_(idolmaster)'].lower()
    additions = {
        'hobble': ['限步脚带', '束脚带'],
        'mighty_sailor': ['Mighty Sailor服装', 'Mighty Sailor战斗服（偶像大师）'],
    }
    notes = {
        'hobble': '原站tag_group:sex_objects在BDSM束缚用具的cuffs子项列出hobble，结合已归档公开标注语境，取限制迈步的束脚带义；不采纳跛行、窄裙或普通脚镣泛称。分类与词义结合属于本地推断，没有独立精确Wiki。',
        'mighty_sailor': '原站idol_heroes_(idolmaster)列出Mighty Sailors，justice_nova_(idolmaster)明确说明其为mighty sailor costume的变体；按专有服装名保留英语，不编造中文官方名称，不泛译为强大水手。',
    }
    baseline = json.loads((batch / 'baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    previous_notes = service.read(service.review.decisions_path)
    assert all(previous_notes[t]['state'] == 'deferred' for t in additions)
    fields = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
    before = {t: {k: current[t][k] for k in fields} for t in additions}
    assert all(not r['aliases'] for r in before.values())
    changes = [{'tag': t, 'entry': {**before[t], 'aliases': merge_aliases(before[t]['aliases'], aliases)}} for t, aliases in additions.items()]
    overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    saved = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_notes_and_verification', 'before': before, 'changes': changes, 'history_file': saved['history_file'], 'evidence': str(batch / 'deferred_references_02.json'), 'notes': notes}
    def write():
        manifest.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    write()
    review_revision = service.review_snapshot(directory)['revision']
    for tag, aliases in additions.items():
        result = service.review.decide({'base_revision': review_revision, 'tag': tag, 'state': 'modified', 'aliases': aliases, 'note': notes[tag]})
        review_revision = result['revision']
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    assert all(all(after[c['tag']][k] == c['entry'][k] for k in fields) for c in changes)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(new_overlay[t] == row for t, row in overlay.items())
    assert set(new_overlay) - set(overlay) == set(additions)
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    record.update(state='applied_verified', manual_after=len(new_overlay), preserved_other_entries=len(overlay), remaining_deferred=4)
    write()
    cold.publish(directory)
    print(json.dumps({'state': record['state'], 'updated': 2, 'remaining_deferred': 4, 'manual_after': len(new_overlay)}))


if __name__ == '__main__':
    main()
