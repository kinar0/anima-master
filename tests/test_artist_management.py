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


def test_panel_and_chat_commands_preserve_insertion_order_append_and_delete_shift(tmp_path):
    import asyncio
    import logging
    import artist_gallery
    from artist_gallery import ArtistGallery
    from artist_session_settings import ArtistSessionSettings
    from command_actions import CommandActionHandler
    from config_view import build_config_debug_lines
    from prompt_presets import active_artist_tags, artist_preset_list
    from task_state import TaskRecorder

    config = {
        "artist_presets": [
            "画师组2=artist:two,",
            "zeta=artist:zeta,",
            "alpha=artist:alpha,",
        ],
        "artist_negative_prompts": [
            "zeta=neg zeta",
            "alpha=neg alpha",
        ],
        "artist_cfg_scales": ["alpha=2.5", "zeta=4"],
        "negative_prompt": "global neg",
        "active_artist_preset": "zeta",
    }
    handler = CommandActionHandler(
        config=config,
        task_recorder=TaskRecorder(tmp_path / "last_task.json", logging.getLogger(__name__)),
        reference_context=None,
        is_allowed=lambda event: True,
        run_tool=lambda args: None,
        ensure_ready=lambda event: None,
        send_payload=lambda event, payload: None,
        generate=lambda event, prompt, **kwargs: None,
        event_image_input=lambda event: None,
        build_prompt=lambda event, prompt, **kwargs: None,
        format_spell_payload=lambda payload: "",
        get_bool=lambda key, default: default,
        shorten=lambda text, limit: text[:limit],
    )
    handler.artist_session_settings = ArtistSessionSettings(tmp_path / "sessions.json")

    # 1. Existing non-alphabetical order is preserved everywhere.
    assert [g["name"] for g in snapshot(config)["groups"]] == ["画师组2", "zeta", "alpha"]
    assert [name for name, _ in artist_preset_list(config)] == ["画师组2", "zeta", "alpha"]
    assert [s.label for s in _samples(config, "zeta")] == ["1. 画师组2", "2. zeta（当前）", "3. alpha"]
    assert active_artist_tags(config, 1) == "artist:two,"
    assert active_artist_tags(config, 2) == "artist:zeta,"
    assert active_artist_tags(config, 3) == "artist:alpha,"
    assert "- 画师组2\n- zeta（当前）\n- alpha" in handler.list_artist_presets()
    assert "可用画师组：画师组2, zeta, alpha" in handler.use_artist_preset("missing")
    assert "已保存的画师组：画师组2, zeta, alpha" in "\n".join(
        build_config_debug_lines(config, task_path=tmp_path / "last_task.json", task_exists=False)
    )
    assert "已保存的画师组：画师组2, zeta, alpha" in handler._task_recorder.debug_status_text(config)

    # 2. Panel create appends to the end without changing existing order.
    updates, _ = edit(config, {
        "action": "create", "name": "00_panel_new", "positive": "artist:panel_new,",
        "negative": "neg panel", "revision": snapshot(config)["revision"],
    })
    config.update(updates)
    assert [g["name"] for g in snapshot(config)["groups"]] == [
        "画师组2", "zeta", "alpha", "00_panel_new"
    ]
    assert active_artist_tags(config, 4) == "artist:panel_new,"
    assert active_negative_prompt(config, 4) == "neg panel"

    # 3. Chat command create also appends to the end without changing existing order.
    handler.create_artist_preset("00_cmd_new=@cmd_new")
    assert [name for name, _ in artist_preset_list(config)] == [
        "画师组2", "zeta", "alpha", "00_panel_new", "00_cmd_new"
    ]
    assert active_artist_tags(config, 5) == "@cmd_new"

    # 4. In-place updates (panel update, chat overwrite, chat append) preserve slot position.
    updates, _ = edit(config, {
        "action": "update", "name": "zeta", "positive": "artist:zeta_v2,",
        "negative": "neg zeta v2", "revision": snapshot(config)["revision"],
    })
    config.update(updates)
    handler.create_artist_preset("alpha=@alpha_v2")
    handler.append_artist_tags("画师组2=@two_extra")
    assert [name for name, _ in artist_preset_list(config)] == [
        "画师组2", "zeta", "alpha", "00_panel_new", "00_cmd_new"
    ]
    assert active_artist_tags(config, 1) == "artist:two, @two_extra"
    assert active_artist_tags(config, 2) == "artist:zeta_v2,"
    assert active_artist_tags(config, 3) == "@alpha_v2"

    # 5. Panel delete drops subsequent groups down by 1 and preserves remaining sample hashes.
    alpha_hash_before = next(s.filename for s in _samples(config) if s.name == "alpha")
    updates, removed = edit(config, {
        "action": "delete", "name": "zeta", "revision": snapshot(config)["revision"],
    })
    config.update(updates)
    assert removed == "zeta"
    assert [name for name, _ in artist_preset_list(config)] == [
        "画师组2", "alpha", "00_panel_new", "00_cmd_new"
    ]
    assert active_artist_tags(config, 2) == "@alpha_v2"
    assert active_negative_prompt(config, 2) == "neg alpha"
    assert next(s.filename for s in _samples(config) if s.name == "alpha") == alpha_hash_before

    # 6. Chat command delete also drops subsequent groups down by 1 and cleans negative prompt.
    handler.delete_artist_preset("alpha")
    assert [name for name, _ in artist_preset_list(config)] == [
        "画师组2", "00_panel_new", "00_cmd_new"
    ]
    assert active_artist_tags(config, 2) == "artist:panel_new,"
    assert active_negative_prompt(config, 2) == "neg panel"
    assert active_artist_tags(config, 3) == "@cmd_new"
    assert "alpha" not in str(config.get("artist_negative_prompts"))
    assert config["artist_cfg_scales"] == []

    # 7. ArtistGallery.regenerate and show follow insertion order and shift labels cleanly on delete.
    gallery = ArtistGallery(tmp_path / "gallery", logging.getLogger(__name__))
    delivered = []

    async def render(args):
        Path(args[-1]).write_bytes(b"img")
        return {"ok": True}

    async def send(rows):
        delivered.append(rows)

    orig_pause = artist_gallery.BATCH_PAUSE_SECONDS
    artist_gallery.BATCH_PAUSE_SECONDS = 0
    try:
        async def check_gallery():
            await gallery.regenerate(
                config,
                ensure_ready=lambda: asyncio.sleep(0, result={"ok": True}),
                run_tool=render,
                notify=lambda _msg: asyncio.sleep(0),
            )
            assert await gallery.show("qq:GroupMessage:1", config, "00_panel_new", send) is None
            assert [label for label, path in delivered[-1] if path is not None] == [
                "1. 画师组2", "2. 00_panel_new（当前）", "3. 00_cmd_new"
            ]
            handler.delete_artist_preset("00_panel_new")
            assert await gallery.show("qq:GroupMessage:2", config, "", send) is None
            assert [label for label, path in delivered[-1] if path is not None] == [
                "1. 画师组2", "2. 00_cmd_new"
            ]

        asyncio.run(check_gallery())
    finally:
        artist_gallery.BATCH_PAUSE_SECONDS = orig_pause


def test_one_time_migration_freezes_previous_name_order_then_appends_new_groups(tmp_path):
    from prompt_presets import (
        artist_preset_list,
        artist_presets,
        freeze_legacy_sorted_artist_presets_once,
        write_artist_presets_order_marker,
    )

    marker = tmp_path / "artist_presets_order_frozen.json"
    raw = {
        "artist_presets": [
            "画师组1=artist:one,",
            "258n=artist:258n,",
            "test10=artist:t10,",
            "test2=artist:t2,",
        ]
    }

    # First reload without marker: freezes existing groups in their previous sorted order.
    migrated, should_mark = freeze_legacy_sorted_artist_presets_once(raw, marker_path=marker)
    assert should_mark is True
    assert [name for name, _ in artist_preset_list(migrated)] == [
        "258n", "test10", "test2", "画师组1"
    ]
    write_artist_presets_order_marker(marker, len(artist_presets(migrated)))
    assert marker.is_file()

    # Subsequent addition appends to the end (even with a name like "00_first" or "aaa").
    updates, _ = edit(migrated, {
        "action": "create", "name": "00_new", "positive": "artist:new,",
        "negative": "", "revision": snapshot(migrated)["revision"],
    })
    migrated.update(updates)
    assert [name for name, _ in artist_preset_list(migrated)] == [
        "258n", "test10", "test2", "画师组1", "00_new"
    ]

    # Subsequent reloads with marker present keep insertion order untouched.
    reloaded, should_mark_again = freeze_legacy_sorted_artist_presets_once(
        migrated, marker_path=marker
    )
    assert should_mark_again is False
    assert [name for name, _ in artist_preset_list(reloaded)] == [
        "258n", "test10", "test2", "画师组1", "00_new"
    ]
