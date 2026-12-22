"""Add general natural paraphrases without hard-coding people or parser branches."""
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
    manifest = HERE / 'expression_repair_04.json'
    assert not manifest.exists(), 'Inspect existing recovery record before retrying'
    assert json.loads((HERE / 'nodef_definition_applied_02.json').read_text(encoding='utf-8'))['state'] == 'applied_verified'
    additions = {
        'eyewear_switch': ['互换眼镜戴', '互换着戴眼镜'],
        'alternate_tail': ['尾巴和原设定不同', '尾巴和原设定不一样'],
    }
    reasons = {
        'eyewear_switch': '原站定义包括两角色互戴对方眼镜。互换眼镜戴是通用日常说法，交互性由互换表达，不把别人限定写死；没有将小明或其他人名写进别名，也不泛化为买卖交换眼镜。',
        'alternate_tail': '原词表示与原设定不同的尾巴。新增自然比较句，保留尾巴和原设定的比较关系，不扩成普通多条尾巴。',
    }
    baseline = json.loads((ROOT / 'vocabulary_quality/toolbox_nodef_20261129_round2/baseline.json').read_text(encoding='utf-8'))
    directory = Path(baseline['directory'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    fields = ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')
    before = {t: {k: current[t][k] for k in fields} for t in additions}
    assert all(row['definition'] for row in before.values())
    changes = [{'tag': t, 'entry': {**before[t], 'aliases': merge_aliases(before[t]['aliases'], aliases)}} for t, aliases in additions.items()]
    old_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    result = service.library.save_many(directory, changes, base_revision=revision)
    record = {'state': 'applied_pending_cold_verification', 'before': before, 'changes': changes, 'reasons': reasons, 'history_file': result['history_file']}
    def write():
        manifest.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    write()
    cold = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), service.root)
    after, _, _ = cold.current(directory)
    assert all(all(after[c['tag']][k] == c['entry'][k] for k in fields) for c in changes)
    new_overlay = json.loads((directory / 'local_overrides.json').read_text(encoding='utf-8'))['entries']
    assert set(new_overlay) == set(old_overlay)
    assert all(new_overlay[t] == v for t, v in old_overlay.items() if t not in additions)
    assert all(hashlib.sha256((directory / n).read_bytes()).hexdigest() == h for n, h in baseline['original_files_sha256'].items())
    record.update(state='applied_verified', updated=2, new_aliases=4, preserved_other_entries=len(old_overlay)-2, limitation='别名语义补充；召回复测单列，不宣称通用句法解析。')
    write()
    cold.publish(directory)
    print(json.dumps({'state': record['state'], 'updated': 2, 'new_aliases': 4, 'preserved_other_entries': record['preserved_other_entries']}))


if __name__ == '__main__':
    main()
