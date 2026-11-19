from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from artist_gallery import SAMPLE_PROMPT, _samples
from artist_management import edit, snapshot
from config_defaults import flatten_config, persist_flat_config_key
from prompt_presets import active_negative_prompt


def test_edit_named_and_default_groups_preserves_prompt_syntax():
    config = {"artist_presets": ["Alpha=artist:a"], "active_artist_preset": "Alpha"}
    updates, removed = edit(config, {
        "action": "create", "name": "Beta", "positive": "1.2::artist:b::,",
        "negative": "bad hands", "revision": snapshot(config)["revision"],
    })
    config.update(updates)
    assert not removed
    assert config["artist_presets"] == ["Alpha=artist:a", "Beta=1.2::artist:b::,"]
    assert active_negative_prompt(config, 2) == "bad hands"
    updates, _ = edit(config, {
        "action": "update", "name": "", "positive": "artist:default",
        "negative": "", "revision": snapshot(config)["revision"],
    })
    assert updates == {"default_artist_tags": "artist:default", "negative_prompt": ""}


def test_delete_selected_group_removes_its_negative_and_rejects_stale_edits():
    config = {
        "artist_presets": ["Alpha=artist:a"],
        "active_artist_preset": "Alpha",
        "artist_negative_prompts": ["Alpha=bad hands", "Other=bad face"],
    }
    payload = {"action": "delete", "name": "Alpha", "revision": snapshot(config)["revision"]}
    updates, removed = edit(config, payload)
    assert removed == "Alpha"
    assert updates["active_artist_preset"] == ""
    assert updates["artist_negative_prompts"] == ["Other=bad face"]
    config.update(updates)
    with pytest.raises(ValueError, match="刷新"):
        edit(config, payload)


def test_shared_sample_prompt_roundtrips_and_invalidates_only_gallery_samples():
    config = {
        "artist_presets": ["Alpha=artist:a", "Beta=artist:b"],
        "artist_negative_prompts": ["Beta=bad hands"],
        "quality_prefix": "high quality,",
        "style_tags": "fallback style",
        "active_style_preset": "Ink",
        "style_presets": ["Ink=1.2::ink, wash::,"],
    }
    before = _samples(config)
    original = snapshot(config)
    assert original["sample_prompt"] == SAMPLE_PROMPT
    payload = {"action": "sample_prompt", "sample_prompt": " studio lighting, portrait ",
               "revision": original["revision"]}
    updates, removed = edit(config, payload)
    assert updates == {"artist_sample_prompt": "studio lighting, portrait"}
    assert not removed
    schema = Path(__file__).resolve().parents[1] / "_conf_schema.json"
    persist_flat_config_key(config, schema, "artist_sample_prompt", updates["artist_sample_prompt"])
    config = flatten_config(config)
    after = _samples(config)
    assert [sample.positive for sample in after] == [
        "high quality, artist:a, 1.2::ink, wash::, studio lighting, portrait",
        "high quality, artist:b, 1.2::ink, wash::, studio lighting, portrait",
    ]
    assert [sample.negative for sample in before] == [sample.negative for sample in after]
    assert {sample.filename for sample in before}.isdisjoint(sample.filename for sample in after)
    with pytest.raises(ValueError, match="刷新"):
        edit(config, payload)
    payload.update(revision=snapshot(config)["revision"], sample_prompt="  ")
    updates, _ = edit(config, payload)
    assert _samples(dict(config, **updates)) == before


def test_samples_respect_disabled_quality_and_explicit_empty_global_negative():
    samples = _samples({
        "artist_presets": ["Alpha=artist:a", "Beta=artist:b"],
        "artist_negative_prompts": ["Beta=bad hands"],
        "preset_suppress_quality": True,
        "quality_prefix": "do not use",
        "style_tags": "configured style",
        "artist_sample_prompt": "cityscape",
        "negative_prompt": "",
    })
    assert [(sample.positive, sample.negative) for sample in samples] == [
        ("artist:a, configured style, cityscape", ""),
        ("artist:b, configured style, cityscape", "bad hands"),
    ]
