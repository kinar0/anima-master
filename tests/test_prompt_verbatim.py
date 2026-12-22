from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from artist_management import edit, snapshot
from agent_tools.comfyui_workflows import custom_t2i_workflow
from generation_task import insert_manual_prompt_suffix
from nai_character_mode import parse_nai_character_plan
from prompt_builder import build_final_prompt
from prompt_presets import active_artist_tags, merge_tag_text
from tag_cleaner import clean_content_tags, join_prompt_parts


STRINGS = [
    "::,artist:alpha_(scope),::,",
    "1.2::artist:alpha_(scope)::,  artist:alpha_(scope), artist:alpha_(scope)",
    "(artist:alpha:0.7), (artist:alpha:1.3), [style], literal\\:name",
    "<artist>\n  .5::artist:alpha,  artist:beta::,\n</artist>",
    "detail_one,detail_one,  detail_one\n  detail_two::,",
]


@pytest.mark.parametrize("text", STRINGS)
@pytest.mark.parametrize("structured", [False, True])
def test_artist_ui_to_final_prompt_preserves_exact_string(text, structured):
    config = {"quality_prefix": "quality,", "artist_presets": []}
    updates, _ = edit(config, {
        "revision": snapshot(config)["revision"], "action": "create",
        "name": "test", "positive": text, "negative": text,
    })
    config.update(updates, active_artist_preset="test")
    assert active_artist_tags(config) == text
    assert snapshot(config)["groups"][0]["positive"] == text
    assert snapshot(config)["groups"][0]["negative"] == text
    built = build_final_prompt(user_prompt="girl", llm_content="standing",
                               config=config, preserve_structured_order=structured)
    assert text in built.final_prompt
    assert built.final_prompt.count(text) == 1
    assert join_prompt_parts([text]) == text
    assert merge_tag_text(text, text).count(text) == 2


@pytest.mark.parametrize("text", STRINGS)
def test_raw_and_manual_suffix_preserve_syntax(text):
    built = build_final_prompt(user_prompt="raw " + text, llm_content="",
                               config={"quality_prefix": "quality"})
    assert built.final_prompt == text
    assert text in insert_manual_prompt_suffix("1girl, Nltags: a girl", text)


def test_content_filter_keeps_whitespace_and_repetition_when_no_semantic_removal():
    text = "detail_one,detail_one,  detail_one\n  detail_two::,"
    assert clean_content_tags(text, trusted_structured=True) == text
    weighted = "(soft light:0.7), (soft light:1.3), soft light,soft light"
    assert clean_content_tags(weighted, strip_character_tags=False) == weighted


@pytest.mark.parametrize("text", STRINGS)
def test_nai_workflow_receives_exact_positive_and_negative_text(text):
    graph = custom_t2i_workflow(
        {"custom_workflow_path": str(Path(__file__).resolve().parents[1] / "nai_api.json")},
        text, text, 832, 1216, 28, 6, 123,
    )
    assert graph["3"]["inputs"]["text"] == text
    assert graph["11"]["inputs"]["text"] == text


def test_nai_parser_preserves_format_while_removing_misplaced_role_tags():
    global_text = "simple_background,  simple_background::,\n  landscape"
    character_text = "girl,  blue_hair,blue_hair,\n  standing::,"
    parsed = parse_nai_character_plan(json.dumps({
        "composition_analysis": {"viewpoint": "front", "layout": "center", "relations": "solo"},
        "global_prompt": global_text + ", blue_hair",
        "characters": [{"name": "girl", "prompt": character_text,
                        "x": 0.5, "y": 0.5, "position_reason": "center"}],
    }))
    assert parsed["global_prompt"] == global_text
    assert parsed["characters"][0]["prompt"] == character_text
    assert "blue_hair" in parsed["dropped_global_character_tags"]


@pytest.mark.parametrize("nai", [False, True])
def test_two_stage_pipeline_inserts_verbatim_artist_block_once(nai):
    from test_prompt_direct_writer import run, semantic_character, plan

    artists = "::,artist:alpha_(scope),  (artist:alpha:0.7),\n(artist:alpha:1.3),::,"
    writer = plan([("character_a", "girl, standing", .5)], "1girl, white background") if nai else (
        "{Count: 1girl}{Characters: character_a}{Copyright: }"
        "{Identity: character_a is a girl}{Details: character_a stands}"
        "{Tags: white background}{Nltags: }"
    )
    result, calls = run(
        ("-r " if nai else "") + "角色甲站立",
        {"characters": [semantic_character("角色甲")]}, writer,
        {"artist_presets": ["verbatim=" + artists], "active_artist_preset": "verbatim"},
    )
    assert result.final_prompt, result.summary
    assert len(calls) == 2
    assert result.final_prompt.count(artists) == 1
