import hashlib
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from artist_gallery import _generation_file_lock, _samples, SAMPLE_SEED, SAMPLE_SIZE
from config_defaults import flatten_config
from prompt_presets import apply_config_preset

report = Path(__file__).resolve().parent
gallery = root.parents[1] / 'plugin_data/astrbot_plugin_anima_master/artist_gallery'
config_path = root.parents[1] / 'config/astrbot_plugin_anima_master_config.json'
config = apply_config_preset(flatten_config(json.loads(config_path.read_text(encoding='utf-8-sig'))))
batch_id = json.loads((gallery / 'current.json').read_text(encoding='utf-8'))
batch = gallery / batch_id
assert re.fullmatch('[0-9a-f]{32}', batch_id)
bindings_path = gallery / 'bindings.json'
original = json.loads(bindings_path.read_text(encoding='utf-8'))
originals = json.loads((report / 'originals.json').read_text(encoding='utf-8'))
plan = dict(original)
evidence = {}
for sample in _samples(config):
    if sample.name in original and (batch / original[sample.name]).is_file():
        evidence[sample.name] = {'method': 'existing_binding', 'filename': original[sample.name]}
        continue
    matches = []
    for filename, source in originals.items():
        prompt = json.loads(source['metadata'].get('prompt', '{}'))
        if '3' not in prompt or '11' not in prompt:
            continue
        positive = prompt['3']['inputs'].get('text')
        negative = prompt['11']['inputs'].get('text')
        if not isinstance(positive, str) or not isinstance(negative, str):
            continue
        variants = {positive, positive.replace('\\', ''), re.sub(r'\\([():])', r'\1', positive)}
        for value in variants:
            digest = hashlib.sha256(json.dumps(
                [sample.name or '默认', value, negative, SAMPLE_SEED, SAMPLE_SIZE],
                ensure_ascii=False,
            ).encode('utf-8')).hexdigest() + '.png'
            if digest == filename:
                matches.append(filename)
                break
    if not matches and (batch / sample.filename).is_file():
        matches.append(sample.filename)
    if matches:
        selected = max(matches, key=lambda f: (batch / f).stat().st_mtime_ns)
        plan[sample.name] = selected
        evidence[sample.name] = {'method': 'exact_generation_hash', 'filename': selected,
                                 'original': originals.get(selected, {}).get('source'),
                                 'matching_files': matches}
missing = [s.name for s in _samples(config) if s.name not in evidence]
print(json.dumps({'groups': len(_samples(config)), 'already_bound': len(original),
                  'restored': len(evidence) - len(original), 'missing': missing}, ensure_ascii=True))
assert not missing, missing
assert len(set(plan.values())) == len(plan), 'duplicate group assignment'
for filename in plan.values():
    assert re.fullmatch('[0-9a-f]{64}\\.png', filename)
    with (batch / filename).open('rb') as stream:
        assert stream.read(8) == b'\x89PNG\r\n\x1a\n'
    assert (batch / filename).stat().st_size > 1000
if '--apply' not in sys.argv:
    (report / 'bindings.before.json').write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding='utf-8')
    (report / 'bindings.proposed.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    (report / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
else:
    expected = json.loads((report / 'bindings.before.json').read_text(encoding='utf-8'))
    proposed = json.loads((report / 'bindings.proposed.json').read_text(encoding='utf-8'))
    assert original == expected and plan == proposed, 'state changed; review a fresh plan'
    with _generation_file_lock(gallery / 'generation.lock') as acquired:
        assert acquired, 'generation in progress'
        assert json.loads(bindings_path.read_text(encoding='utf-8')) == expected
        assert json.loads((gallery / 'current.json').read_text(encoding='utf-8')) == batch_id
        temporary = gallery / ('bindings.recovery-' + uuid4().hex + '.tmp')
        temporary.write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
        temporary.replace(bindings_path)
    from artist_gallery import ArtistGallery
    import logging
    restored = ArtistGallery(gallery, logging.getLogger('recovery')).available_previews(config)
    assert len(restored) == len(_samples(config))
    assert all(p.is_file() for p in restored.values())
    print('VERIFIED', len(restored), 'groups have cached previews')
