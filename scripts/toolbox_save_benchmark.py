"""Measure maintenance on an isolated copy; never edit the user's vocabulary."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toolbox_library import ToolboxLibrary
from toolbox_vocabulary import ToolboxVocabulary


def run():
    source = ROOT / 'data/toolbox/tagdb'
    scratch = ROOT / '.task-tmp'
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='toolbox-save-', dir=scratch) as temp:
        directory = Path(temp)
        for name in ('tags_index_v2.json', 'tag_gloss.json', 'tag_browse.json',
                     'tag_deprecated.json', 'local_overrides.json'):
            if (source / name).exists():
                shutil.copyfile(source / name, directory / name)
        lib = ToolboxLibrary(ToolboxVocabulary())
        start = time.perf_counter()
        first = lib.list(directory)
        result = {'entries': first['stats']['total'], 'cold_list_ms': round((time.perf_counter()-start)*1000, 2), 'samples': []}
        tag = 'smile'
        for number in range(3):
            detail = lib.detail(directory, tag)
            entry = {key: detail['entry'][key] for key in
                     ('aliases', 'definition', 'trap', 'contrasts', 'categories', 'disabled')}
            entry['definition'] = f'仅供隔离性能测量的笑容{number}'
            if number == 1:
                entry['aliases'] = ['隔离测试笑容']
            start = time.perf_counter()
            saved = lib.save(directory, {'tag': tag, 'base_revision': detail['revision'], 'entry': entry})
            save_ms = (time.perf_counter()-start)*1000
            start = time.perf_counter()
            lib.list(directory)
            lib.detail(directory, saved['tag'])
            result['samples'].append({'save_ms': round(save_ms, 2), 'list_and_detail_ms': round((time.perf_counter()-start)*1000, 2)})
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    run()
