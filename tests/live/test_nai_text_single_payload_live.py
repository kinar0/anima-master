"""Authorized real-provider lettering checks; never submit an image request."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from nai_text import split_nai_text_tail
import test_deepseek_prompt_e2e as _live_harness
from test_deepseek_prompt_e2e import _build


pytestmark = [pytest.mark.live_llm, pytest.mark.skipif(
    os.getenv("ANIMA_RUN_LIVE_LLM_E2E") != "1", reason="explicit live provider opt-in required",
)]


@pytest.fixture
def live_pipeline(tmp_path_factory, monkeypatch):
    """Bridge the legacy harness to AstrBot 4.29.1's current default, in memory."""
    read_json = _live_harness._read_json

    def read_runtime_config(path):
        config = read_json(path)
        if path == _live_harness._ASTRBOT_CONFIG:
            settings = dict(config.get("provider_settings", {}))
            if not settings.get("default_provider_id"):
                current = config.get("agent_runner", {}).get("config", {}).get("model", {}).get("provider_id")
                if current:
                    settings["default_provider_id"] = current
                    config = {**config, "provider_settings": settings}
        return config

    monkeypatch.setattr(_live_harness, "_read_json", read_runtime_config)
    return _live_harness.live_pipeline.__wrapped__(tmp_path_factory)


def _prepare(live_pipeline):
    pipeline, _context = live_pipeline
    pipeline.config.update(custom_workflow_enabled=True, custom_workflow_path="nai_api.json",
                           comic_dialogue_enabled=False, debug_prompt_enabled=True)


def _save(tmp_path, case, prompt, result, calls):
    directory = Path(os.getenv("ANIMA_LIVE_REPORT_DIR") or tmp_path)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"single_payload_{case}.json").write_text(json.dumps(
        {"request": prompt, "calls": calls, "summary": result.summary, "final_prompt": result.final_prompt},
        ensure_ascii=False, indent=2,
    ), encoding="utf-8")


def _bilingual_visual(prompt, *, name=""):
    visual, _payload = split_nai_text_tail(prompt)
    assert re.search(r"[\u3400-\u9fff]", visual), visual
    tags = [part.strip() for part in visual.split(",")]
    english_details = [tag for tag in tags if re.fullmatch(r"[a-zA-Z][a-zA-Z_ -]+", tag)
                       and tag not in {name, "girl", "boy", "other", "text", "chinese text", "english text"}]
    assert english_details, visual
    return visual


def _check_tail_only(result):
    assert result.final_prompt, result.summary.get("llm_error")
    rows = result.summary["nai_characters"]
    regions = [region for region in result.summary["nai_text_regions"] if region["kind"] != "ignore"]
    originals = {result.summary["nai_text_rendering"]["texts"][region["id"]] for region in regions}
    for prompt in [result.final_prompt, *(row["prompt"] for row in rows)]:
        visual, _payload = split_nai_text_tail(prompt)
        assert "NAILITERAL" not in prompt
        assert all(text not in visual for text in originals), visual
    assert re.search(r"[\u3400-\u9fff]", split_nai_text_tail(result.final_prompt)[0])
    for row in rows:
        _bilingual_visual(row["prompt"], name=row["name"])
    return rows, regions


def test_live_reported_sakiko_dialogue_is_a_single_native_payload(live_pipeline, tmp_path):
    _prepare(live_pipeline)
    prompt = '-r 祥子把爱音按在床上，祥子说着“来接吻吧～”'
    result, calls = _build(live_pipeline, prompt)
    _save(tmp_path, "reported_sakiko", prompt, result, calls)
    rows, regions = _check_tail_only(result)
    assert len(regions) == 1
    owner = rows[regions[0]["character_index"]]
    assert owner["name"] == "togawa_sakiko"
    assert split_nai_text_tail(owner["prompt"])[1] == "来接吻吧～"
    assert owner["prompt"].count("来接吻吧～") == 1
    assert split_nai_text_tail(result.final_prompt)[1] is None
    assert all("来接吻吧～" not in row["prompt"] for row in rows if row is not owner)
    assert regions[0]["placement"].strip()
    assert any("来接吻吧～" in call.get("response", "") or "NAILITERAL0000TOKEN" in call.get("response", "")
               for call in calls)


def test_live_repeated_same_speaker_comic_keeps_distinct_tails_and_narration(live_pipeline, tmp_path):
    _prepare(live_pipeline)
    prompt = (
        '-r 两格漫画，左上A格在上半幅，右下B格在下半幅。'
        '左上A格：千早爱音穿白色衬衫站立，千早爱音说：“好。”；左上A格右上角旁白：“放学后。”\n'
        '右下B格：千早爱音仍穿白色衬衫坐在椅子上，千早爱音说：“好。”；右下B格左下角旁白：“第二天。”'
        '各格台词只放在各自爱音嘴边的气泡中。'
    )
    result, calls = _build(live_pipeline, prompt)
    _save(tmp_path, "same_text_comic", prompt, result, calls)
    rows, regions = _check_tail_only(result)
    assert len(rows) == 2 and all(row["name"] == "chihaya_anon" for row in rows)
    assert len(regions) == 4
    assert split_nai_text_tail(result.final_prompt)[1] == "放学后。\n\n第二天。"
    expected = {0: ("左上A格", "好。"), 2: ("右下B格", "好。")}
    owners = []
    for identifier, (panel, text) in expected.items():
        region = next(region for region in regions if region["id"] == identifier)
        owners.append(region["character_index"])
        owner = rows[region["character_index"]]
        assert region["panel"] == panel and panel in owner["prompt"]
        assert split_nai_text_tail(owner["prompt"])[1] == text
        assert owner["prompt"].count(text) == 1
        assert "气泡" in owner["prompt"]
    assert owners[0] != owners[1]
    narration = [region for region in regions if region["kind"] == "narration"]
    assert len(narration) == 2 and all(region["character_index"] is None for region in narration)
    assert "右上" in narration[0]["placement"] and "左下" in narration[1]["placement"]
    visual, _ = split_nai_text_tail(result.final_prompt)
    assert "右上" in visual and "左下" in visual
