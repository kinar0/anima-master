from __future__ import annotations

import asyncio
import copy
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))
sys.path.insert(0, str(PLUGIN_DIR / "agent_tools"))

import comfyui_operations as operations
from command_actions import CommandActionHandler
from command_router import help_text, parse_hard_route
from generation_task import GenerationTaskRunner
from nai_character_mode import resolve_nai_canvas
from nai_reference import nai_reference_config


@pytest.fixture(autouse=True)
def supported_reference_node(monkeypatch):
    monkeypatch.setattr(operations.ComfyUIHttpClient, "get_json", lambda *_: {
        "NovelAIGenerator": {"input": {"optional": {
            "reference_image": ["IMAGE"], "reference_strength": ["FLOAT"], "reference_fidelity": ["FLOAT"]
        }}}
    })


def test_command_routes_and_keeps_nearby_words_as_prompts():
    for prefix in ("anm", "anima", "comfyui"):
        assert parse_hard_route(f"/{prefix} NAIREF 坐在椅子上") == ("nairef", "坐在椅子上")
    assert parse_hard_route("/anm naireference") == ("generate", "naireference")
    assert parse_hard_route("/anm 改图 坐下") == ("edit", "坐下")
    assert "nairef" in help_text(False)


def action_handler():
    return CommandActionHandler(
        config={}, task_recorder=Mock(), reference_context=Mock(),
        is_allowed=lambda _: True, run_tool=AsyncMock(), ensure_ready=AsyncMock(),
        send_payload=AsyncMock(), generate=AsyncMock(),
        event_image_input=AsyncMock(return_value="chat/reference.png"),
        build_prompt=AsyncMock(), format_spell_payload=lambda _: "",
        get_bool=lambda _, default: default, shorten=lambda text, limit: text[:limit],
    )


def test_command_uses_chat_resolver_and_shared_generation_without_img2img_switch():
    handler = action_handler()
    event = object()
    assert asyncio.run(handler.handle_action(event, "nairef", "832x1216 坐下")) is None
    handler._event_image_input.assert_awaited_once_with(event)
    handler._generate.assert_awaited_once_with(
        event, "坐下", width=832, height=1216, nai_reference_image="chat/reference.png"
    )
    handler._run_tool.assert_not_awaited()


def test_missing_image_permissions_and_blocked_input_stop_before_generation():
    handler = action_handler()
    handler._event_image_input.return_value = None
    assert "引用" in asyncio.run(handler.handle_action(object(), "nairef", "坐下"))
    handler._generate.assert_not_awaited()
    handler._event_image_input.reset_mock()
    handler._is_allowed = lambda _: False
    assert "权限" in asyncio.run(handler.handle_action(object(), "nairef", "坐下"))
    handler._event_image_input.assert_not_awaited()
    handler._is_allowed = lambda _: True
    handler.config = {"blocked_prompt_rules": [{"group_a": ["甲"], "group_b": ["乙"]}]}
    assert "拒绝" in asyncio.run(handler.handle_action(object(), "nairef", "甲乙"))
    handler._event_image_input.assert_not_awaited()


def test_reference_model_and_canvas_selection_does_not_change_normal_config():
    config = {"custom_workflow_enabled": True, "custom_workflow_path": "nai_api.json",
              "custom_workflow_override_parameters": True}
    original = copy.deepcopy(config)
    canvas = resolve_nai_canvas(nai_reference_config(config), (1024, 1536), plugin_root=PLUGIN_DIR)
    assert (canvas["model"], canvas["character_limit"]) == ("NAI Diffusion V4.5 Full", 6)
    assert (canvas["width"], canvas["height"]) == (832, 1216)
    assert config == original


def test_uploads_are_bound_to_each_request_and_normal_workflow_is_unchanged(monkeypatch, tmp_path):
    config = {"comfyui_base_url": "http://comfy.test", "custom_workflow_enabled": True,
              "custom_workflow_path": "nai_api.json", "custom_workflow_override_parameters": True}
    original = copy.deepcopy(config)
    graphs = []

    def run_prompt(_config, _outputs, graph):
        graphs.append(copy.deepcopy(graph))
        return "id", {}

    monkeypatch.setattr(operations, "_run_prompt", run_prompt)
    monkeypatch.setattr(operations, "_save_history_images", lambda *_: ([tmp_path / "out.png"], 1))
    monkeypatch.setattr(operations.ComfyUIHttpClient, "upload_image", lambda _, p: f"AstrBot/{p.name}")
    args = SimpleNamespace(width=None, height=None, steps=None, cfg=None, seed=123,
                           negative_prompt=None, nai_characters=None, override_size=False, user_id="sender")
    defaults = dict(width=1024, height=1024, steps=20, cfg=6, allowed_sizes=["1024x1024"],
                    negative_prompt="blurry")

    def generate(name):
        return operations.generate_payload(config, defaults, tmp_path, args, name,
                                           reference_image=tmp_path / f"{name}.png")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(generate, ("alice", "bob")))
    for graph in graphs:
        generator = graph["2"]["inputs"]
        prompt = graph[generator["prompt"][0]]["inputs"]["comfyui_prompt"]
        assert graph[generator["reference_image"][0]]["inputs"]["image"] == f"AstrBot/{prompt}.png"
        assert generator["model"] == "NAI Diffusion V4.5 Full"
        assert (generator["width"], generator["height"]) == (832, 1216)
        assert generator["limit_opus_free"] is False
    assert {Path(p["nai_reference_image"]).name for p in results} == {"alice.png", "bob.png"}
    assert config == original
    operations.generate_payload(config, defaults, tmp_path, args, "normal")
    assert not any("reference_image" in n["inputs"] for n in graphs[-1].values())


def test_generation_keeps_original_prompt_and_does_not_reverse_reference_image():
    built = []
    submitted = []
    recorder = Mock()
    recorder.build_generation_start.return_value = {"task_id": "ref"}

    async def build(_event, prompt, **kwargs):
        built.append((prompt, kwargs))
        return "1girl, sitting"

    async def submit(args):
        submitted.append(args)
        return {"ok": True, "outputs": []}

    reverse = AsyncMock(side_effect=AssertionError("reference must stay an image"))
    quoted = Mock(side_effect=AssertionError("do not import the old image's prompt"))
    runner = GenerationTaskRunner(
        task_recorder=recorder, image_inputs=Mock(), reference_context=Mock(),
        is_allowed=lambda _: True, ensure_ready=AsyncMock(return_value={"ok": True}),
        wants_reference_image=lambda _: True, augment_reference_image=reverse,
        augment_quoted_spell=quoted, build_prompt=build, prompt_summary=lambda: {},
        run_tool=submit, get_bool=lambda _, default: default,
        get_int=lambda _, default: default, get_float=lambda _, default: default,
        get_str=lambda _, default: default, shorten=lambda text, limit: text[:limit],
    )
    result = asyncio.run(runner.generate_payload(object(), "参考她，坐下#backlighting",
                                                nai_reference_image="chat/alice.png"))
    assert result["ok"]
    assert built[0][0] == "参考她，坐下"
    assert built[0][1]["nai_reference"] is True
    assert submitted[0][submitted[0].index("--nai-reference") + 1] == "chat/alice.png"
    assert submitted[0][submitted[0].index("--prompt") + 1] == "1girl, sitting, backlighting"
    reverse.assert_not_awaited()
    quoted.assert_not_called()


def test_reference_upload_failure_never_submits_generation(monkeypatch, tmp_path):
    monkeypatch.setattr(operations.ComfyUIHttpClient, "upload_image", Mock(side_effect=OSError("upload failed")))
    submit = Mock()
    monkeypatch.setattr(operations, "_run_prompt", submit)
    args = SimpleNamespace(width=None, height=None, steps=None, cfg=None, seed=1,
                           negative_prompt=None, nai_characters=None, override_size=False)
    defaults = dict(width=1024, height=1024, steps=28, cfg=5, allowed_sizes=["1024x1024"], negative_prompt="")
    with pytest.raises(OSError, match="upload failed"):
        operations.generate_payload({"comfyui_base_url": "http://comfy.test"}, defaults,
                                    tmp_path, args, "1girl", reference_image=tmp_path / "ref.png")
    submit.assert_not_called()


def test_old_node_is_rejected_before_upload_or_generation(monkeypatch, tmp_path):
    monkeypatch.setattr(operations.ComfyUIHttpClient, "get_json", lambda *_: {})
    upload = Mock()
    submit = Mock()
    monkeypatch.setattr(operations.ComfyUIHttpClient, "upload_image", upload)
    monkeypatch.setattr(operations, "_run_prompt", submit)
    args = SimpleNamespace(width=None, height=None, steps=None, cfg=None, seed=1,
                           negative_prompt=None, nai_characters=None, override_size=False)
    defaults = dict(width=1024, height=1024, steps=28, cfg=5, allowed_sizes=["1024x1024"], negative_prompt="")
    with pytest.raises(ValueError, match="nai_reference_node_not_supported"):
        operations.generate_payload({"comfyui_base_url": "http://comfy.test"}, defaults,
                                    tmp_path, args, "1girl", reference_image=tmp_path / "ref.png")
    upload.assert_not_called()
    submit.assert_not_called()


def test_real_prompt_pipeline_checks_reference_model_without_altering_normal_mode():
    from test_prompt_strategy import _pipeline

    pipeline = _pipeline({"prompt_optimize_enabled": False,
                          "custom_workflow_enabled": True, "custom_workflow_path": "nai_api.json"})
    reference = asyncio.run(pipeline.build(object(), '1girl Text: 你好', nai_reference=True))
    assert reference.final_prompt == ""
    assert reference.summary["skipped_reason"] == "nai_text_requires_v5_for_non_english"
    normal = asyncio.run(pipeline.build(object(), '1girl Text: 你好'))
    assert "你好" in normal.final_prompt
    reference = asyncio.run(pipeline.build(object(), '1girl Text: Hello', nai_reference=True))
    assert reference.final_prompt.endswith("Hello")


def test_verification_retry_carries_the_same_reference(monkeypatch):
    import generation_verifier as module
    from test_generation_verifier import _Context, _Logger

    recorder = Mock()
    recorder.read.return_value = {"task_id": "ref", "prompt_summary": {}}
    retry = AsyncMock(return_value={"ok": False, "error": "stop"})
    monkeypatch.setattr(module.anima_verify, "verify_image", AsyncMock(return_value=module.anima_verify.Verdict(
        passed=False, score=1, issues=["pose"], fix_hint="sit down"
    )))
    verifier = module.GenerationVerifier(
        context=_Context(), task_recorder=recorder, generate_payload=retry, logger=_Logger(),
        get_bool=lambda _, default: True,
        get_int=lambda key, default: 1 if key == "max_verify_retry" else default,
        get_str=lambda key, default: "provider" if key == "verify_provider_id" else default,
    )
    asyncio.run(verifier.verify_and_maybe_retry(
        object(), {"ok": True, "task_id": "ref", "outputs": ["ref.png"], "nai_reference_image": "chat/alice.png"},
        user_request="坐下", width=None, height=None, steps=None, cfg=None, negative_prompt=None,
    ))
    assert retry.await_count == 1
    assert retry.call_args.kwargs["nai_reference_image"] == "chat/alice.png"
