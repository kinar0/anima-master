"""Freeze existing no-definition tags without bypassing prior review or write limits."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CORE = ROOT.parents[2]
sys.path.insert(0, str(ROOT))
from config_defaults import flatten_config
from toolbox_batch_review import ToolboxBatchReview
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True, help='vocabulary_quality下的toolbox_nodef_批次目录名')
    args = parser.parse_args()
    batch = (ROOT / 'vocabulary_quality' / args.batch).resolve()
    if batch.parent != (ROOT / 'vocabulary_quality').resolve() or not batch.name.startswith('toolbox_nodef_'):
        raise ValueError('无效批次目录')
    if (batch / 'baseline.json').exists():
        raise RuntimeError('已有快照不可覆盖；先沿原断点恢复')
    config = flatten_config(json.loads((CORE / 'data/config/astrbot_plugin_anima_master_config.json').read_text(encoding='utf-8-sig')))
    directory = Path(config['toolbox_vocabulary_path'])
    service = ToolboxBatchReview(ToolboxLibrary(ToolboxVocabulary()), ROOT / 'data/toolbox/review')
    current, _, revision = service.current(directory)
    completed = service.read(service.translated)
    done = {row['tag'] for row in completed}
    done.update(tag for tag, row in service.read(service.review.decisions_path).items() if row['state'] != 'pending')
    done.update(service.previous_direct_reviews(directory))
    scope = json.loads((HERE / 'scope_existing_tags.json').read_text(encoding='utf-8'))
    hashes = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in scope['original_files_sha256']}
    assert hashes == scope['original_files_sha256']
    pending = [current[tag] for tag in scope['tags'] if tag not in done and not current[tag]['definition'] and not current[tag]['modified'] and not current[tag]['disabled'] and not current[tag]['deprecated']]
    pending.sort(key=lambda row: (-row['count'], row['tag']))
    planned = pending[:1000]
    assert len(planned) == 1000, '剩余不足1000时另行准备明确的小批次，不偷偷扩展范围'
    batch.mkdir(exist_ok=True)
    shutil.copyfile(directory / 'local_overrides.json', batch / 'before.json')
    for name in ('translated.json', 'verified.json', 'decisions.json', 'removal_review.json'):
        if (service.root / name).exists():
            shutil.copyfile(service.root / name, batch / ('before-' + name))
    overlay = json.loads((batch / 'before.json').read_text(encoding='utf-8'))['entries']
    baseline = {'state': 'prepared', 'scope_reason': 'no_definition', 'target': 'toolbox', 'directory': str(directory), 'base_revision': revision, 'manual_before': len(overlay), 'original_files_sha256': hashes, 'completed_tags': [row['tag'] for row in completed], 'planned_tags': [row['tag'] for row in planned]}
    write(batch / 'current.json', {row['tag']: row for row in planned})
    write(batch / 'baseline.json', baseline)
    template = ROOT / 'vocabulary_quality/toolbox_deepseek_20261128_round10'
    for name in ('show_diff.py', 'research.py', 'apply_batch.py'):
        shutil.copyfile(template / name, batch / name)
    (batch / 'curation.py').write_text((template / 'curation.py').read_text(encoding='utf-8').split("choose('''", 1)[0], encoding='utf-8')
    print(json.dumps({'prepared': len(planned), 'scope_reason': 'no_definition', 'eligible_before': len(pending), 'manual_before': len(overlay), 'completed_before': len(completed), 'first': planned[0]['tag'], 'last': planned[-1]['tag']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
