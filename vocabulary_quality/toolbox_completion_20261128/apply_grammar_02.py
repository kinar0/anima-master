"""Apply reviewed everyday expressions while protecting later maintenance."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_alias_review import merge_aliases
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary

FIELDS = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    plan = json.loads((HERE / 'grammar_review_02.json').read_text(encoding='utf-8'))
    frozen = {row['tag']: row for row in json.loads((HERE / 'grammar_candidates.json').read_text(encoding='utf-8'))}
    checkpoint = ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_round8'
    assert (checkpoint / 'status.json').exists(), 'Finish round8 before changing its protected prior entries'
    round7_before = json.loads((checkpoint / 'current.json').read_text(encoding='utf-8'))
    round7_after = {row['tag']: row['after'] for row in json.loads((checkpoint / 'decisions.json').read_text(encoding='utf-8'))}
    for tag in plan.get('round7_followups', []):
        frozen[tag] = {**round7_before[tag], 'aliases': round7_after[tag]}
    baseline = json.loads((checkpoint / 'baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    manifest = HERE / 'grammar_applied_02.json'
    if manifest.exists():
        raise RuntimeError('Already applied; inspect the existing recovery record')
    lib = ToolboxLibrary(ToolboxVocabulary())
    with lib.service._lock:
        _, data, revision = lib._snapshot(directory)
        current = {entry['tag']: lib._row(data, entry) for entry in data['catalog']}
    hashes = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
              for name in baseline['original_files_sha256']}
    assert hashes == baseline['original_files_sha256']
    changes, before = [], {}
    for tag, additions in plan['additions'].items():
        assert all(current[tag][key] == frozen[tag][key] for key in FIELDS), f'Preserve later edit: {tag}'
        entry = {key: current[tag][key] for key in FIELDS}
        before[tag] = entry
        after = {**entry, 'aliases': merge_aliases(entry['aliases'], additions, plan.get('removals', {}).get(tag))}
        if after != entry:
            changes.append({'tag': tag, 'entry': after})
    print(json.dumps({'reviewed': len(plan['additions']), 'changes': len(changes), 'apply': args.apply}, ensure_ascii=False), flush=True)
    if not args.apply:
        return
    old_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    result = lib.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_cold_verification', 'before': before, 'changes': changes,
              'history_file': result['history_file'], 'base_revision': revision,
              'original_files_sha256': hashes, 'removal_review': plan.get('removals', {})}
    manifest.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    cold = ToolboxLibrary(ToolboxVocabulary())
    for change in changes:
        row = cold.detail(directory, change['tag'])['entry']
        assert all(row[key] == change['entry'][key] for key in FIELDS)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    targets = {change['tag'] for change in changes}
    assert all(new_overlay[tag] == value for tag, value in old_overlay.items() if tag not in targets)
    assert set(new_overlay) == set(old_overlay)
    assert all(hashlib.sha256((directory / name).read_bytes()).hexdigest() == value for name, value in hashes.items())
    probes = {aliases[0]: cold.probe(directory, aliases[0]) for aliases in plan['additions'].values()}
    probes['没有拿着扇子'] = cold.probe(directory, '没有拿着扇子')
    misses = {tag: aliases[0] for tag, aliases in plan['additions'].items() if tag not in {row['tag'] for row in probes[aliases[0]]['diagnostics'].get('candidates', [])}}
    record.update(state='applied_verified', probes=probes, probe_misses=misses,
                  preserved_other_entries=len(old_overlay) - len(targets),
                  limitation='本地候选检索，不等于端到端生图或任意人名插入句法验证。')
    manifest.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'state': record['state'], 'changed': len(targets),
                      'probe_tags': {text: [row['tag'] for row in value['diagnostics'].get('candidates', [])]
                                     for text, value in probes.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
