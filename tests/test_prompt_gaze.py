"""Gaze guidance reaches real writer calls; output remains model-owned."""
import json

import pytest

from prompt_visibility import GAZE_POLICY
from test_prompt_direct_writer import plan, run, semantic_character


@pytest.mark.parametrize("nai", [False, True])
@pytest.mark.parametrize("state", [
    "looking at viewer",
    "closed eyes",
    "looking at another",
])
def test_writer_and_repair_keep_gaze_policy_and_preserve_chosen_state(nai, state):
    source = "角色甲和角色乙依偎，甲闭眼，乙看向甲" if state != "looking at viewer" else "角色甲和角色乙依偎，都看镜头"
    semantic = {"characters": [semantic_character("角色甲"), semantic_character("角色乙")]}
    if nai:
        writer = plan([
            ("character_a", f"girl, {state}, 角色甲依偎着角色乙", .45),
            ("character_b", "girl, looking at another, 角色乙看向角色甲", .55),
        ], global_prompt="2girls, white background")
        writer = json.loads(writer)
        writer["composition_analysis"]["relations"] = "角色甲和角色乙依偎"
        writer = json.dumps(writer, ensure_ascii=False)
    else:
        writer = (
            "{Count: 2girls}\n{Characters: character_a, character_b}\n{Copyright: }\n"
            "{Identity: character_a has pink hair; character_b has blue hair}\n"
            f"{{Details: character_a cuddles character_b, {state}; "
            "character_b looks at character_a}\n"
            "{Tags: white background}\n{Nltags: }"
        )
    result, calls = run(("-r " if nai else "") + source, semantic,
                        "{}" if nai else "{Count: 2girls}",
                        config={"debug_prompt_enabled": True}, repair=writer)
    assert result.final_prompt, result.summary
    assert len(calls) == 3
    assert GAZE_POLICY not in calls[0]["prompt"]  # LLM1 still extracts intent only.
    for call in calls[1:]:
        assert GAZE_POLICY in call["prompt"]
    final = (result.summary["nai_characters"][0]["prompt"] if nai else result.final_prompt)
    assert state in final.replace("_", " ")
    if nai:
        assert state not in result.summary["nai_global_prompt"]
