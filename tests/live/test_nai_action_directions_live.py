"""Bounded real LLM1/LLM2 direction checks; never submit image generation."""
import hashlib
import json
import os
from pathlib import Path

import pytest

if os.getenv("ANIMA_RUN_LIVE_LLM_E2E") != "1":
    pytest.skip("explicit live provider opt-in required", allow_module_level=True)

from test_deepseek_prompt_e2e import live_pipeline, _build


pytestmark = [pytest.mark.live_llm, pytest.mark.skipif(
    os.getenv("ANIMA_RUN_LIVE_LLM_E2E") != "1", reason="explicit live provider opt-in required",
)]


@pytest.mark.parametrize("scene,expected", [
    ("千早爱音坐在丰川祥子腿上，丰川祥子揉千早爱音的臀部",
     (("source#sitting_on_lap", "target#hand_on_ass"), ("target#sitting_on_lap", "source#hand_on_ass"))),
    ("丰川祥子坐在千早爱音腿上，千早爱音揉丰川祥子的臀部",
     (("target#sitting_on_lap", "source#hand_on_ass"), ("source#sitting_on_lap", "target#hand_on_ass"))),
    ("千早爱音用勺子喂丰川祥子，丰川祥子拥抱千早爱音",
     (("source#feeding", "target#hug"), ("target#feeding", "source#hug"))),
    ("千早爱音用勺子喂丰川祥子，同时千早爱音拥抱丰川祥子",
     (("source#feeding", "source#hug"), ("target#feeding", "target#hug"))),
])
def test_live_independent_action_directions(live_pipeline, tmp_path, scene, expected):
    pipeline, _context = live_pipeline
    pipeline.config.update(custom_workflow_enabled=True, custom_workflow_path="nai_api.json",
                           comic_dialogue_enabled=False, debug_prompt_enabled=True)
    source = "-r 两位成年女性，单幅画面。" + scene + "。按原文逐动作分配方向标签。"
    result, calls = _build(live_pipeline, source)
    assert result.final_prompt, result.summary.get("llm_error")
    raw = json.loads(result.summary["nai_character_plan_raw"])
    names = ("chihaya_anon", "togawa_sakiko")
    evidence = dict(request=source, raw=raw, summary=result.summary, calls=calls)
    out = Path(os.getenv("ANIMA_LIVE_REPORT_DIR") or tmp_path)
    out.mkdir(parents=True, exist_ok=True)
    (out / (hashlib.sha256(scene.encode()).hexdigest()[:12] + ".json")).write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    for rows in (raw["characters"], result.summary["nai_characters"]):
        assert len(rows) == 2
        for name, tags in zip(names, expected):
            row = next(row for row in rows if row["name"].replace(" ", "_") == name)
            normalized = {tag.lower().replace(" ", "_") for tag in row["interaction_tags"]}
            assert set(tags) <= normalized, (scene, row)
            for tag in tags:
                opposite = ("target" if tag.startswith("source") else "source") + "#" + tag.split("#")[1]
                assert opposite not in normalized
