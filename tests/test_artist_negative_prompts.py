from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artist_session_settings import ArtistSessionSettings
from generation_task import GenerationTaskRunner
from multi_person_prompt import MULTI_PERSON_NEGATIVE_TAGS
from prompt_pipeline import PromptPipeline
from prompt_presets import DEFAULT_NEGATIVE_PROMPT, active_negative_prompt


def config():
    return dict(
        artist_presets=["alpha=@alpha", "beta=@beta"],
        active_artist_preset="alpha", default_artist_tags="@default",
        artist_negative_prompts=["alpha=alpha negative", "beta=beta negative"],
        negative_prompt="default negative",
    )


@pytest.mark.parametrize("updates,index,expected", [
    ({}, None, "alpha negative"),
    ({}, 1, "default negative"),
    ({}, 3, "beta negative"),
    ({"active_artist_preset": "deleted"}, None, "default negative"),
    ({"artist_negative_prompts": []}, None, "default negative"),
    ({"artist_negative_prompts": ["alpha=  "]}, None, "default negative"),
    ({"artist_negative_prompts": {"alpha": "weighted::bad::"}}, None, "weighted::bad::"),
    ({"default_artist_tags": "  "}, 1, "alpha negative"),
])
def test_negative_selection(updates, index, expected):
    original = config() | updates
    before = dict(original)
    assert active_negative_prompt(original, index) == expected
    assert original == before


def test_old_config_and_empty_global_negative():
    assert active_negative_prompt({}) == DEFAULT_NEGATIVE_PROMPT
    assert active_negative_prompt({"negative_prompt": ""}) == ""


@pytest.mark.parametrize("nai", [False, True])
def test_optimized_writer_keeps_negative_selection(nai):
    from test_prompt_direct_writer import plan, run, semantic_character

    writer = (
        plan([("character_a", "girl, pink hair, standing", .5)], "1girl")
        if nai else
        "Count: 1girl\nCharacters: character_a\nCopyright: \n"
        "Identity: character_a has pink hair\nDetails: character_a is standing\n"
        "Tags: standing\nNltags: "
    )
    prompt = "-s3 " + ("-r " if nai else "") + "角色甲站立"
    result, calls = run(
        prompt, {"characters": [semantic_character("角色甲")]}, writer, config(),
    )
    assert result.final_prompt, result.summary
    assert result.summary["negative_prompt"] == "beta negative"
    if nai:
        assert len(calls) == 2


def test_selected_negative_reaches_anima_workflow():
    from agent_tools.comfyui_workflows import anima_t2i_workflow

    cfg = config()
    graph = anima_t2i_workflow(
        cfg, "1girl", active_negative_prompt(cfg, 3), 1024, 1024, 28, 5.0, 123,
    )
    assert graph["12"]["inputs"]["text"] == "beta negative"


@pytest.mark.parametrize("optimized,prompt", [(False, "少女"), (True, "原样 1girl")])
def test_pipeline_selects_session_and_request_negatives(tmp_path, optimized, prompt):
    settings = ArtistSessionSettings(tmp_path / "artists.json")
    settings.set("group", "beta")
    cfg = config() | {"prompt_optimize_enabled": optimized, "artist_cfg_scales": ["alpha=3", "beta=0"]}
    pipeline = PromptPipeline(
        context=Mock(), config=cfg, logger=Mock(), danbooru_resolver=Mock(),
        researcher=Mock(), get_bool=lambda k, d: cfg.get(k, d),
        get_int=lambda k, d: cfg.get(k, d), get_float=lambda k, d: cfg.get(k, d),
        get_str=lambda k, d: cfg.get(k, d), shorten=lambda t, n=600: t[:n],
    )
    pipeline.artist_session_settings = settings
    event = SimpleNamespace(unified_msg_origin="group")
    result = asyncio.run(pipeline.build(event, prompt))
    assert result.summary["negative_prompt"] == "beta negative"
    assert result.summary["artist_cfg"] == 0
    result = asyncio.run(pipeline.build(event, "-s2 " + prompt))
    assert result.summary["negative_prompt"] == "alpha negative"
    assert result.summary["artist_cfg"] == 3
    assert settings.get("group") == "beta"
    other = asyncio.run(pipeline.build(SimpleNamespace(unified_msg_origin="other"), prompt))
    assert other.summary["negative_prompt"] == "alpha negative"


@pytest.mark.parametrize("explicit,multi,expected", [
    (None, False, "group negative"),
    ("explicit negative", False, "explicit negative"),
    ("", False, ""),
    (None, True, "group negative"),
])
def test_runner_passes_selected_negative_to_helper_and_prepared_retry(explicit, multi, expected):
    submitted = AsyncMock(return_value={"ok": True, "outputs": []})
    recorder = Mock()
    recorder.build_generation_start.return_value = {"task_id": "test"}
    runner = GenerationTaskRunner(
        task_recorder=recorder, image_inputs=Mock(), reference_context=Mock(),
        is_allowed=lambda _: True, ensure_ready=AsyncMock(return_value={"ok": True}),
        wants_reference_image=lambda _: False,
        augment_reference_image=AsyncMock(return_value="少女"),
        augment_quoted_spell=lambda _, p: p,
        build_prompt=AsyncMock(return_value="1girl"),
        prompt_summary=lambda: {"negative_prompt": "group negative"},
        run_tool=submitted, get_bool=lambda _, d: d, get_int=lambda _, d: d,
        get_float=lambda _, d: d, get_str=lambda _, d: d, shorten=lambda t, n: t[:n],
    )
    for prepared in (False, True):
        kwargs = dict(prepared_prompt="1girl", prepared_prompt_summary={"negative_prompt": "group negative"}) if prepared else {}
        result = asyncio.run(runner.generate_payload(
            object(), "少女", negative_prompt=explicit, multi_person=multi, **kwargs,
        ))
        assert result["ok"]
        args = submitted.call_args.args[0]
        negative = args[args.index("--negative-prompt") + 1]
        if multi:
            assert negative.startswith(expected)
            assert all(tag in negative for tag in MULTI_PERSON_NEGATIVE_TAGS)
            assert "default negative" not in negative
        else:
            assert negative == expected
