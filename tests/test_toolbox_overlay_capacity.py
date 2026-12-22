"""Full-vocabulary maintenance must remain readable by the generation service."""
import json
from pathlib import Path

import pytest

import toolbox_library
from toolbox_library import ToolboxLibrary
from toolbox_overrides import MAX_OVERLAY_BYTES, MAX_OVERLAY_ENTRIES, read_overlay
from toolbox_vocabulary import ToolboxVocabulary
from test_toolbox_vocabulary import data_dir, packet


def test_save_past_old_count_and_byte_limits_is_cold_readable(tmp_path):
    path = data_dir(tmp_path)
    sources = {p.name: p.read_bytes() for p in path.glob('tag*.json')}
    entries = {
        f'local_{i}': {'aliases': [f'本地词{i}'], 'definition': '词' * 100, 'trap': '辨析' * 30}
        for i in range(10_000)
    }
    raw = (json.dumps({'version': 1, 'entries': entries}, ensure_ascii=False, indent=2) + '\n').encode()
    assert len(raw) > 4_000_000
    (path / 'local_overrides.json').write_bytes(raw)
    lib = ToolboxLibrary(ToolboxVocabulary())
    revision = lib.list(path)['revision']
    result = lib.save(path, {'tag': 'local_10000', 'base_revision': revision,
                            'entry': {'aliases': ['容量扩展测试词'], 'definition': '新增的本地词'}})
    saved, _ = read_overlay(path)
    assert len(saved) == 10_001
    assert saved['local_9999']['definition'] == '词' * 100
    assert result['entry']['aliases'] == ['容量扩展测试词']
    assert 'local_10000' in packet(path, '容量扩展测试词', service=ToolboxVocabulary()).rows
    assert Path(result['history_file']).read_bytes() == raw
    assert all((path / name).read_bytes() == value for name, value in sources.items())


def test_full_document_count_limit_still_rejects_excess_entries(tmp_path):
    path = tmp_path / 'local_overrides.json'
    entries = {f'tag_{i}': {} for i in range(MAX_OVERLAY_ENTRIES)}
    path.write_text(json.dumps({'version': 1, 'entries': entries}), encoding='utf-8')
    assert len(read_overlay(tmp_path)[0]) == MAX_OVERLAY_ENTRIES
    entries['one_too_many'] = {}
    path.write_text(json.dumps({'version': 1, 'entries': entries}), encoding='utf-8')
    with pytest.raises(ValueError, match='格式无效'):
        read_overlay(tmp_path)


def test_oversized_reader_document_is_rejected(tmp_path):
    (tmp_path / 'local_overrides.json').write_bytes(b' ' * (MAX_OVERLAY_BYTES + 1))
    with pytest.raises(ValueError, match='过大'):
        read_overlay(tmp_path)


@pytest.mark.parametrize('limit_name', ['MAX_OVERLAY_ENTRIES', 'MAX_OVERLAY_BYTES'])
def test_writer_limit_failure_keeps_document_and_history_untouched(tmp_path, monkeypatch, limit_name):
    path = data_dir(tmp_path)
    lib = ToolboxLibrary(ToolboxVocabulary())
    revision = lib.list(path)['revision']
    monkeypatch.setattr(toolbox_library, limit_name, 0)
    with pytest.raises(ValueError, match='上限|过大'):
        lib.save(path, {'tag': 'smile', 'base_revision': revision, 'entry': {'aliases': ['新笑容']}})
    assert not (path / 'local_overrides.json').exists()
    assert not (path / 'maintenance_history').exists()
