"""Directions belong to actions, never to a character's scene-wide role.

Scripted outputs verify contract delivery and transport, not model semantics.
"""
import json

import pytest

from test_prompt_direct_writer import plan, run, semantic_character
from agent_tools.comfyui_workflows import custom_t2i_workflow


@pytest.mark.parametrize("repair", [False, True])
@pytest.mark.parametrize("scene,actions,roles", [
    ("角色甲坐在角色乙腿上，角色乙揉角色甲的臀部",
     ("sitting_on_lap", "hand_on_ass"), (("source", "target"), ("target", "source"))),
    ("角色乙坐在角色甲腿上，角色甲揉角色乙的臀部",
     ("sitting_on_lap", "hand_on_ass"), (("target", "source"), ("source", "target"))),
    ("角色甲喂角色乙，角色乙拥抱角色甲",
     ("feeding", "hug"), (("source", "target"), ("target", "source"))),
    ("角色甲喂角色乙，角色甲拥抱角色乙",
     ("feeding", "hug"), (("source", "source"), ("target", "target"))),
    ("角色甲喂角色乙，角色甲和角色乙相互拥抱",
     ("feeding", "hug"), (("source", "mutual"), ("target", "mutual"))),
])
def test_action_directions_survive_direct_writer_repair_and_workflow(scene, actions, roles, repair):
    layout = json.loads(plan([
        ("character_a", "girl, sitting, 角色甲参与互动。", .48),
        ("character_b", "girl, sitting, 角色乙参与互动。", .52),
        ("旁观者", "girl, standing, 站在旁边。", .85),
    ], "3girls, upper_body, indoors, " + scene + "。旁观者站在旁边。"))
    expected = [[f"{role}#{action}" for action, role in zip(actions, row)] for row in roles] + [[]]
    for row, tags in zip(layout["characters"], expected):
        row["interaction_tags"] = tags
    accepted = json.dumps(layout, ensure_ascii=False)
    if repair:
        layout["characters"][0]["x"] = 2  # A real structural defect consumes the existing repair.
    initial = json.dumps(layout, ensure_ascii=False)
    result, calls = run(
        "-r " + scene + "，旁观者站在旁边", {"characters": [
            semantic_character("角色甲"), semantic_character("角色乙"), semantic_character("旁观者"),
        ]}, initial, {"debug_prompt_enabled": True}, repair=accepted if repair else None,
    )
    assert result.final_prompt, result.summary
    assert len(calls) == (3 if repair else 2)
    for call in calls[1:]:
        assert "方向以每一项动作的语义为单位独立确定" in call["prompt"]
        assert "同一实例可以对不同动作同时使用 source#和 target#" in call["prompt"]
        assert "双方配对齐全仍可能方向颠倒" in call["prompt"]
        assert "C 喂 D 且 C 拥抱 D" in call["prompt"]
        assert "不同动作反向也不等于 mutual" in call["system_prompt"]
    assert result.summary["nai_character_plan_initial_raw"] == initial
    if repair:
        assert result.summary["nai_character_plan_retry_raw"] == accepted
    rows = result.summary["nai_characters"]
    assert [row["interaction_tags"] for row in rows] == expected
    assert not result.summary["nai_dropped_interaction_tags"]
    graph = custom_t2i_workflow(
        {"custom_workflow_path": "nai_api.json"}, result.final_prompt, "blurry",
        1216, 832, 28, 6, 123, nai_characters=rows,
    )
    selector = graph[graph["1"]["inputs"]["characterPrompts"][0]]["inputs"]
    for index, (row, tags) in enumerate(zip(rows, expected), 1):
        text = graph[selector[f"character{index}"][0]]["inputs"]["comfyui_prompt"]
        assert text == row["prompt"]
        for tag in tags:
            assert text.count(tag) == 1
        for tag in set(sum(expected, [])) - set(tags):
            assert tag not in text
