"""Contextual appearances and optional profile bindings, using neutral scenes."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from agent_tools.comfyui_workflows import custom_t2i_workflow
from prompt_pipeline import _nai_instance_evidence
from test_appearance_reference_scope import local_plan
from test_nai_comic_identity_review import Aliases, reviewed
from test_prompt_direct_writer import plan, run, semantic_character


@pytest.mark.parametrize("medium", ["海报", "照片", "抱枕图案"])
@pytest.mark.parametrize("role", ["depicted", "donor", "quoted"])
@pytest.mark.parametrize("reverse", [False, True])
def test_person_and_own_depiction_reach_workflow_without_identity_retry(medium, role, reverse):
    person = "角色甲穿白衬衫站在窗边"
    depiction = f"桌上的{medium}画着小甲穿蓝色外套的半身像"
    reviews = [("character_a", "visible", person), ("小甲", role, depiction)]
    if reverse:
        reviews.reverse()
    output = reviewed([
        ("character_a", "girl, white_shirt, standing, 角色甲站在窗边。", .25),
        ("character_a", f"girl, blue_coat, portrait, {medium}中的角色甲半身像。", .65),
        ("书本", "book, closed, 桌上的合拢书本。", .85),
    ], reviews, [person, depiction])
    result, calls = run(f"-r {person}。{depiction}。桌上另有一本合拢的书。",
                        {"characters": [semantic_character("角色甲", "白衬衫")]},
                        output, resolver=Aliases())
    assert result.final_prompt, result.summary
    assert len(calls) == 2
    assert not result.summary["nai_identity_initial_diagnostics"]
    assert {row["visibility"] for row in result.summary["nai_identity_review"]} == {"visible", role}
    rows = result.summary["nai_characters"]
    assert len(rows) == 3 and [row["x"] for row in rows] == [.25, .65, .85]
    assert "white_shirt" in rows[0]["prompt"] and "blue_coat" in rows[1]["prompt"]
    assert "character_a" not in rows[2]["prompt"]
    graph = custom_t2i_workflow(
        {"custom_workflow_path": str(Path(__file__).resolve().parents[1] / "nai_api.json")},
        result.final_prompt, "blurry", 832, 1216, 28, 6, 123, nai_characters=rows,
    )
    selector = next(node["inputs"] for node in graph.values() if node.get("class_type") == "CharacterPromptSelect")
    for index, row in enumerate(rows, 1):
        assert graph[selector[f"character{index}"][0]]["inputs"]["comfyui_prompt"] == row["prompt"]
        assert selector[f"character{index}_x"] == row["x"]


def test_same_context_conflict_is_recorded_without_merging_or_creating_boxes():
    phrase = "角色甲站在窗边"
    output = reviewed([("character_a", "girl, standing", .5)],
                      [("角色甲", "visible", phrase), ("角色甲", "offscreen", phrase)])
    result, calls = run("-r " + phrase, {"characters": [semantic_character("角色甲")]},
                        output, resolver=Aliases())
    assert result.final_prompt and len(calls) == 2
    assert any("same context" in issue for issue in result.summary["nai_identity_initial_diagnostics"])
    assert len(result.summary["nai_characters"]) == 1


@pytest.mark.parametrize("field,value", [
    ("anchor_id", "does_not_exist"), ("anchor_id", "target_2"),
    ("anchor_id", 7), ("source_text", {"invalid": "shape"}),
    ("source_text", ["角色甲站立", 1]), ("source_text", []),
])
def test_invalid_binding_keeps_writer_text_without_other_persons_profile(field, value):
    output = json.loads(plan([("character_a", "girl, brown_hair, standing", .25),
                              ("character_b", "girl, brown_hair, sitting", .75)]))
    output["characters"][0][field] = value
    result, calls = run("-r 角色甲站立，角色乙坐下", {"characters": [
        semantic_character("角色甲"), semantic_character("角色乙")
    ]}, json.dumps(output, ensure_ascii=False))
    assert result.final_prompt and len(calls) == 2
    first, second = result.summary["nai_characters"]
    assert "brown_hair" in first["prompt"]
    assert "pink_hair" not in first["prompt"] and "blue_hair" not in first["prompt"]
    assert "blue_hair" in second["prompt"] and "brown_hair" not in second["prompt"]
    diagnostics = result.summary["nai_dropped_instance_sources"]
    assert diagnostics[0]["authority_applied"] is False
    assert diagnostics[0]["character_index"] == 0


def test_multiple_wardrobes_abstain_without_anchor_but_exact_anchor_still_applies():
    first = replace(local_plan(), target_anchor_id="left", wardrobe_tag="robe_a")
    second = replace(first, target_anchor_id="right", wardrobe_tag="robe_b")
    character = dict(name="character_a", prompt="girl, green_robe", source_text="角色甲穿绿袍")
    diagnostics = []
    assert _nai_instance_evidence(character, (first, second), (), "角色甲穿绿袍", repeated=True,
                                  dropped_sources=diagnostics) == (None, ())
    assert character["prompt"] == "girl, green_robe"
    assert diagnostics[0]["reason"] == "nai_character_plan_missing_instance_anchor"
    wearer, changes = _nai_instance_evidence(dict(character, anchor_id="right"), (first, second), (),
                                             "角色甲穿绿袍", repeated=True)
    assert wearer == second and not changes


def test_unknown_identity_cannot_claim_a_confirmed_persons_anchor():
    profile = local_plan()
    diagnostics = []
    wearer, changes = _nai_instance_evidence(
        dict(name="陌生人", anchor_id=profile.target_anchor_id), (profile,), (), "陌生人站立",
        repeated=False, dropped_sources=diagnostics,
    )
    assert wearer is None and not changes
    assert diagnostics[0]["reason"] == "nai_character_plan_invalid_instance_anchor"


@pytest.mark.parametrize("review", [None, {}, ["invalid row"]])
def test_malformed_optional_review_does_not_require_repair(review):
    output = json.loads(plan([("anonymous visitor", "other, green_coat, standing", .5)]))
    output["identity_review"] = review
    result, calls = run("-r 一位穿绿外套的访客站立", {"characters": [semantic_character("访客", "绿外套")]},
                        json.dumps(output))
    assert result.final_prompt and len(calls) == 2
    assert result.summary["nai_identity_initial_diagnostics"]
    assert "green_coat" in result.summary["nai_characters"][0]["prompt"]
