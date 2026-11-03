"""Lettering appears once per occurrence, in its assigned native Text tail."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_tools.comfyui_workflows import custom_t2i_workflow
from generation_task import insert_manual_prompt_suffix
from nai_text import NaiTextRequest, split_nai_text_tail
from test_prompt_direct_writer import plan, run, semantic_character
from test_prompt_strategy import _pipeline


def _region(index, owner, placement, *, kind="speech"):
    return dict(id=index, kind=kind, character_index=owner, panel="", placement=placement)


def _assert_native_payload(prompt, payload):
    visual, actual = split_nai_text_tail(prompt)
    assert actual == payload
    assert "NAILITERAL" not in prompt
    for passage in set(payload.split("\n\n")):
        assert passage not in visual
    return visual


@pytest.mark.parametrize("source,payload,prompt,placement", [
    (
        '角色甲说着“来接吻吧～”。',
        "来接吻吧～",
        'girl, leaning_forward, 角色甲按住角色乙，身体前倾，说着"来接吻吧～"。'
        'NAILITERAL0000TOKEN，NAILITERAL0000TOKEN',
        '角色甲说着“来接吻吧～”，在嘴边的对话气泡中。NAILITERAL0000TOKEN',
    ),
    (
        'Alice says "Stay close!".',
        "Stay close!",
        'girl, leaning forward, Alice leans toward Bob and says "Stay close!". '
        'NAILITERAL0000TOKEN, NAILITERAL0000TOKEN',
        'Alice says "Stay close!" inside a bubble by her mouth: NAILITERAL0000TOKEN.',
    ),
])
def test_one_occurrence_is_not_repeated_by_writer_prompt_and_placement(source, payload, prompt, placement):
    request = NaiTextRequest((payload,), source=source)
    characters = [dict(prompt=prompt)]
    result = request.finish_regions("1girl, bedroom", characters, [_region(0, 0, placement)])
    assert split_nai_text_tail(result)[1] is None
    visual = _assert_native_payload(characters[0]["prompt"], payload)
    assert "bubble" in visual if source.startswith("Alice") else "对话气泡" in visual
    assert ("leans toward Bob" if source.startswith("Alice") else "按住角色乙") in visual
    assert characters[0]["prompt"].count(payload) == 1


@pytest.mark.parametrize("english", [False, True])
def test_multiple_passages_use_scope_local_order_and_keep_narration_separate(english):
    source = "Alice speaks. A title appears." if english else "角色甲说话，旁白位于角落。"
    texts = ("标题甲", "台词甲", "台词乙", "标题乙")
    if english:
        texts = ("Title A", "Line A", "Line B", "Title B")
    request = NaiTextRequest(texts, source=source)
    characters = [dict(prompt="girl, NAILITERAL0001TOKEN, NAILITERAL0002TOKEN")]
    regions = [
        _region(0, None, "左上角旁白 NAILITERAL0000TOKEN", kind="narration"),
        _region(1, 0, "左侧气泡 NAILITERAL0001TOKEN"),
        _region(2, 0, "右侧气泡 NAILITERAL0002TOKEN"),
        _region(3, None, "右下角旁白 NAILITERAL0003TOKEN", kind="narration"),
    ]
    base = request.finish_regions("comic, NAILITERAL0000TOKEN, NAILITERAL0003TOKEN", characters, regions)
    base_visual = _assert_native_payload(base, texts[0] + "\n\n" + texts[3])
    visual = _assert_native_payload(characters[0]["prompt"], texts[1] + "\n\n" + texts[2])
    assert "左上角" in base_visual and "右下角" in base_visual
    assert "左侧气泡" in visual and "右侧气泡" in visual
    for scope_visual in (base_visual, visual):
        assert ("text passage 1" if english else "第1段文字") in scope_visual
        assert ("text passage 2" if english else "第2段文字") in scope_visual
        assert ("text passage 3" if english else "第3段文字") not in scope_visual
    assert texts[0] not in characters[0]["prompt"] and texts[1] not in base


@pytest.mark.parametrize("same_owner", [False, True])
def test_identical_requested_occurrences_survive_without_visual_copies(same_owner):
    request = NaiTextRequest(("好。", "好。"), source="两人各说一遍，或同一人连续说两遍。")
    characters = [dict(prompt="girl, speaking, NAILITERAL0000TOKEN")]
    second_owner = 0 if same_owner else 1
    if same_owner:
        characters[0]["prompt"] += ", NAILITERAL0001TOKEN"
    else:
        characters.append(dict(prompt="girl, answering, NAILITERAL0001TOKEN"))
    regions = [_region(0, 0, "上方气泡 NAILITERAL0000TOKEN"),
               _region(1, second_owner, "下方气泡 NAILITERAL0001TOKEN")]
    request.finish_regions("comic", characters, regions)
    for character in characters:
        payload = "好。\n\n好。" if same_owner else "好。"
        _assert_native_payload(character["prompt"], payload)
        assert character["prompt"].count("好。") == (2 if same_owner else 1)


@pytest.mark.parametrize("payload", [
    "Text: Hello, C# (x:1.2), [OK] ::",
    "Line one, C#\nLine two: (x:1.2), [OK] ::",
    "你好，\n第二行：C#（原样） [OK] ::",
])
def test_special_literal_payload_is_opaque_and_has_one_native_copy(payload):
    request = NaiTextRequest((payload,), source="The sign displays the requested passage.")
    regions = [_region(0, None, "The sign displays NAILITERAL0000TOKEN.", kind="surface")]
    result = request.finish_regions("sign, NAILITERAL0000TOKEN, NAILITERAL0000TOKEN", [], regions)
    _assert_native_payload(result, payload)
    assert result.count(payload) == 1


def test_exact_quoted_payload_cleanup_does_not_replace_unquoted_words_or_longer_quotes():
    request = NaiTextRequest(("red",), source='A red-haired girl holds a sign that reads "red".')
    characters = [dict(prompt='girl, red hair, wearing "red velvet", a sign reads "red"; NAILITERAL0000TOKEN')]
    request.finish_regions("1girl", characters,
                           [_region(0, 0, 'The sign reads "red" next to NAILITERAL0000TOKEN.', kind="surface")])
    visual, payload = split_nai_text_tail(characters[0]["prompt"])
    assert payload == "red"
    assert "red hair" in visual and '"red velvet"' in visual
    assert '"red"' not in visual
    assert "NAILITERAL" not in visual


def test_ignored_clothing_candidate_keeps_its_visual_meaning_without_a_text_tail():
    request = NaiTextRequest(("WELCOME", "white dress"), source='sign: "WELCOME"; outfit: "white dress"', optional_ids=(1,))
    characters = [dict(prompt='girl, white dress, wearing "white dress", standing')]
    regions = [_region(0, None, "The sign reads NAILITERAL0000TOKEN.", kind="surface"),
               _region(1, None, "This quoted outfit is a clothing condition.", kind="ignore")]
    base = request.finish_regions("sign, NAILITERAL0000TOKEN", characters, regions)
    _assert_native_payload(base, "WELCOME")
    visual, payload = split_nai_text_tail(characters[0]["prompt"])
    assert payload is None
    assert "white dress" in visual and 'wearing "white dress"' in visual
    assert "所附文字" not in visual and "text passage" not in visual


def test_ignored_candidate_token_is_restored_as_visual_evidence_before_finishing():
    request = NaiTextRequest(("WELCOME", "white dress"), source='sign: "WELCOME"; outfit: "white dress"', optional_ids=(1,))
    regions = [_region(0, None, "The sign reads NAILITERAL0000TOKEN.", kind="surface"),
               _region(1, None, "This describes the garment.", kind="ignore")]
    character, _ = request.remove_misplaced_references(
        "girl, white dress, wearing NAILITERAL0001TOKEN, standing", 0, regions,
    )
    characters = [dict(prompt=character)]
    base = request.finish_regions("sign, NAILITERAL0000TOKEN", characters, regions)
    _assert_native_payload(base, "WELCOME")
    assert 'wearing "white dress"' in characters[0]["prompt"]
    assert split_nai_text_tail(characters[0]["prompt"])[1] is None
    assert "assigned lettering" not in characters[0]["prompt"]


def test_ignored_candidate_sharing_a_literal_with_requested_lettering_keeps_its_meaning():
    request = NaiTextRequest(("white dress", "white dress"),
                             source='sign: "white dress"; outfit: "white dress"', optional_ids=(1,))
    regions = [_region(0, None, "The sign reads NAILITERAL0000TOKEN.", kind="surface"),
               _region(1, None, "This describes the garment.", kind="ignore")]
    character, _ = request.remove_misplaced_references("girl, wearing NAILITERAL0001TOKEN", 0, regions)
    characters = [dict(prompt=character)]
    base = request.finish_regions("sign, NAILITERAL0000TOKEN", characters, regions)
    _assert_native_payload(base, "white dress")
    assert 'wearing "white dress"' in characters[0]["prompt"]
    assert split_nai_text_tail(characters[0]["prompt"])[1] is None


def test_pipeline_and_workflow_receive_only_the_assigned_single_dialogue_payload():
    source = '角色甲按住角色乙并身体前倾，角色甲说着“来接吻吧～”。'
    writer = json.loads(plan([
        ("character_a", 'girl, leaning_forward, 角色甲按住角色乙并靠近，说着"来接吻吧～"。NAILITERAL0000TOKEN', .45),
        ("character_b", "girl, lying, 角色乙躺着看向角色甲。", .55),
    ], "2girls, bed, 角色甲靠近躺着的角色乙。"))
    writer["text_regions"] = [_region(0, 0, '角色甲说着“来接吻吧～”，在嘴边的对话气泡中。NAILITERAL0000TOKEN')]
    config = dict(custom_workflow_enabled=True, custom_workflow_path="nai_api.json", debug_prompt_enabled=True)
    result, calls = run("-r " + source,
                        {"characters": [semantic_character("角色甲"), semantic_character("角色乙")]},
                        json.dumps(writer, ensure_ascii=False), config)
    assert result.final_prompt, result.summary
    assert len(calls) == 2
    characters = result.summary["nai_characters"]
    _assert_native_payload(characters[0]["prompt"], "来接吻吧～")
    assert "来接吻吧～" not in result.final_prompt and "来接吻吧～" not in characters[1]["prompt"]
    assert "按住角色乙" in characters[0]["prompt"]
    graph = custom_t2i_workflow({"custom_workflow_path": "nai_api.json"}, result.final_prompt,
                              "text, lowres", 1024, 1024, 28, 6, 1, nai_characters=characters)
    selector = graph[graph["1"]["inputs"]["characterPrompts"][0]]["inputs"]
    converter_input = graph[selector["character1"][0]]["inputs"]["comfyui_prompt"]
    assert converter_input == characters[0]["prompt"]
    _assert_native_payload(converter_input, "来接吻吧～")


def test_raw_manual_suffix_and_ordinary_writer_keep_their_existing_boundaries():
    config = dict(custom_workflow_enabled=True, custom_workflow_path="nai_api.json")
    raw = 'girl, a sign reads "red", red hair Text: red\nC#'
    result = asyncio.run(_pipeline(config).build(object(), "无优化 " + raw))
    assert result.final_prompt == raw
    assert insert_manual_prompt_suffix('girl Text: HELLO', 'a sign reads "HELLO"') == (
        'girl, a sign reads "HELLO" Text: HELLO'
    )
    writer = ('{Count: 1girl}{Characters: character_a}{Copyright: }'
              '{Identity: character_a has pink hair}{Details: character_a holds a sign}'
              '{Tags: white background}{Nltags: The sign reads NAILITERAL0000TOKEN.}')
    result, calls = run('角色甲举牌，牌子上写着“HELLO”',
                        {"characters": [semantic_character("角色甲")]}, writer, config)
    assert result.final_prompt and len(calls) == 2
    assert result.summary["prompt_output_mode"] == "seven_fields"
    visual, payload = split_nai_text_tail(result.final_prompt)
    assert payload == "HELLO" and '"HELLO"' in visual
    assert "nai_characters" not in result.summary
