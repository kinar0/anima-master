"""Account for every original tag without treating exclusions as completed work."""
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


def main():
    baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_next1000/baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    fingerprints = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                    for name in baseline['original_files_sha256']}
    assert fingerprints == baseline['original_files_sha256'], 'Reconcile source changes before changing the goal scope'
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    scope_path = HERE / 'scope_existing_tags.json'
    if not scope_path.exists():
        assert len(current) == 36893 and not any(row['custom'] for row in current.values())
        scope_path.write_text(json.dumps({'original_files_sha256': fingerprints,
                                         'tags': sorted(current)}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    scope = json.loads(scope_path.read_text(encoding='utf-8'))
    assert scope['original_files_sha256'] == fingerprints
    assert set(scope['tags']) <= set(current), 'An existing tag disappeared'
    notes = service.read(service.review.decisions_path)
    translated = {row['tag'] for row in service.read(service.translated)}
    prior = service.previous_direct_reviews(directory)
    groups = {}
    for tag in scope['tags']:
        row = current[tag]
        state = notes.get(tag, {}).get('state', 'pending')
        if state == 'deferred':
            group = 'deferred_needs_resolution'
        elif state in {'proposed', 'modified'} and not row['modified']:
            group = 'reviewed_change_not_yet_applied'
        elif state != 'pending':
            group = 'has_review_decision_needs_final_audit'
        elif row['modified']:
            group = 'prior_maintenance_needs_expression_review'
        elif tag in prior:
            group = 'prior_direct_review_needs_expression_review'
        elif tag in translated:
            group = 'translated_needs_local_review'
        elif row['deprecated'] or row['disabled']:
            group = 'deprecated_or_disabled_needs_resolution'
        elif not row['definition']:
            group = 'no_definition_needs_initial_translation'
        else:
            group = 'default_queue_needs_initial_translation'
        groups.setdefault(group, []).append(tag)
    assert sum(map(len, groups.values())) == len(scope['tags']) == 36893
    result = {'scope_total': len(scope['tags']), 'revision': revision,
              'counts': {key: len(value) for key, value in groups.items()},
              'groups': groups, 'complete': False,
              'reason': '分类仅用于后续调度；已有审核记录及已维护词仍需最终语义/表达与保存证据对账，不能用排除或单纯计数宣称目标完成。'}
    (HERE / 'scope_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('scope_total', 'counts', 'complete')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
