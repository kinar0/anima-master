from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[1]
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

from command_actions import CommandActionHandler
from llm_tool_bridge import LLMToolBridge


class _Recorder:
    def debug_status_text(self, _config):
        return "debug"


async def _noop(*_args, **_kwargs):
    return "ok"


def _handler(*, config=None, nai_available=False, generate=None):
    config = {
        "prompt_optimize_enabled": True,
        "allowed_sizes": ["1024x1024", "1216x832"],
        **(config or {}),
    }
    calls = []

    async def capture(event, prompt, **kwargs):
        calls.append((event, prompt, kwargs))
        return "生成完成"

    handler = CommandActionHandler(
        config=config,
        task_recorder=_Recorder(),
        reference_context=None,
        is_allowed=lambda _event: True,
        run_tool=_noop,
        ensure_ready=_noop,
        send_payload=_noop,
        generate=generate or capture,
        event_image_input=_noop,
        build_prompt=_noop,
        format_spell_payload=lambda _payload: "spell",
        get_bool=lambda key, default: config.get(key, default),
        shorten=lambda text, limit: text[:limit],
    )
    # Exercise entry validation without reading user workflows or contacting ComfyUI.
    handler.generation_modes = lambda: {
        "prompt_optimize_enabled": config["prompt_optimize_enabled"],
        "nai_r_available": nai_available,
        "nai_r_reason": "已配置 NAI 工作流" if nai_available else "当前工作流不是 NAI",
    }
    return handler, calls


def test_optimized_entry_preserves_description_and_manual_suffix():
    handler, calls = _handler()
    event = object()
    prompt = "角色甲穿红色外套，在雨中撑伞 # cinematic lighting, looking at viewer"

    result = asyncio.run(handler.generate_optimized(event, prompt))

    assert result == "生成完成"
    assert len(calls) == 1
    assert calls[0][:2] == (event, prompt)
    assert calls[0][2].get("width") is None
    assert calls[0][2].get("height") is None
    assert not calls[0][2].get("raw_mode", False)


@pytest.mark.parametrize(
    ("prompt", "overrides", "expected_prompt", "expected_size"),
    [
        ("1216x832少女站在河岸", {}, "少女站在河岸", (1216, 832)),
        ("横图：少女站在河岸", {}, "少女站在河岸", (1216, 832)),
        ("少女站在河岸", {"width": 1000, "height": 1000}, "少女站在河岸", (1000, 1000)),
        ("1024x1024 少女站在河岸", {"width": 1024, "height": 1024}, "少女站在河岸", (1024, 1024)),
    ],
)
def test_optimized_entry_uses_chat_size_parser(
    prompt, overrides, expected_prompt, expected_size,
):
    handler, calls = _handler()
    result = asyncio.run(handler.generate_optimized(object(), prompt, **overrides))

    assert result == "生成完成"
    assert len(calls) == 1
    assert calls[0][1] == expected_prompt
    assert (calls[0][2]["width"], calls[0][2]["height"]) == expected_size


@pytest.mark.parametrize(
    ("prompt", "overrides"),
    [
        ("少女", {"width": 1024}),
        ("少女", {"height": 1024}),
        ("1216x832 少女", {"width": 1024, "height": 1024}),
        ("少女", {"width": 1023, "height": 1024}),
        ("少女", {"width": 1024.0, "height": 1024}),
        ("少女", {"width": True, "height": 1024}),
    ],
)
def test_optimized_entry_rejects_partial_invalid_or_conflicting_sizes(prompt, overrides):
    handler, calls = _handler()

    result = asyncio.run(handler.generate_optimized(object(), prompt, **overrides))

    assert isinstance(result, str) and result
    assert calls == []


@pytest.mark.parametrize("prompt", ["少女站立", "-r 少女站立"])
def test_optimized_entry_routes_explicit_nai_mode_once(prompt):
    handler, calls = _handler(nai_available=True)

    result = asyncio.run(handler.generate_optimized(object(), prompt, nai_r=True))

    assert result == "生成完成"
    assert len(calls) == 1
    assert calls[0][1].split().count("-r") == 1
    assert "少女站立" in calls[0][1]


@pytest.mark.parametrize(
    ("prompt", "nai_r"), [("少女站立", True), ("-r 少女站立", False)],
)
def test_optimized_entry_rejects_unavailable_nai_mode(prompt, nai_r):
    handler, calls = _handler(nai_available=False)

    result = asyncio.run(handler.generate_optimized(object(), prompt, nai_r=nai_r))

    assert isinstance(result, str) and result
    assert "NAI" in result or "-r" in result
    assert calls == []


def test_optimized_entry_rejects_non_boolean_nai_switch():
    handler, calls = _handler(nai_available=True)

    result = asyncio.run(handler.generate_optimized(object(), "少女站立", nai_r="false"))

    assert isinstance(result, str) and result
    assert calls == []


def test_manual_suffix_does_not_activate_nai_mode():
    handler, calls = _handler(nai_available=False)
    prompt = "少女站立 # -r, backlighting"

    result = asyncio.run(handler.generate_optimized(object(), prompt))

    assert result == "生成完成"
    assert len(calls) == 1 and calls[0][1] == prompt


def test_native_text_tail_preserves_multiline_literal_controls():
    handler, calls = _handler(nai_available=False)
    prompt = (
        "少女举着牌子\n牌子在画面右侧\n"
        "Text: -r\n--尺寸 1024x1536\n最后一行照原文保留"
    )

    result = asyncio.run(handler.generate_optimized(object(), prompt))

    assert result == "生成完成"
    assert len(calls) == 1 and calls[0][1] == prompt
    assert calls[0][2].get("width") is None
    assert calls[0][2].get("height") is None


@pytest.mark.parametrize("prompt", ["无优化 1girl, solo", "原样 1girl, solo", "-r 原样 1girl"])
def test_optimized_entry_rejects_raw_bypass(prompt):
    handler, calls = _handler(nai_available=True)

    result = asyncio.run(handler.generate_optimized(object(), prompt))

    assert isinstance(result, str) and result
    assert calls == []


def test_optimized_entry_rejects_disabled_optimization_without_generation():
    handler, calls = _handler(config={"prompt_optimize_enabled": False})

    result = asyncio.run(handler.generate_optimized(object(), "少女站立"))

    assert isinstance(result, str) and "优化" in result
    assert calls == []


@pytest.mark.parametrize("prompt", ["", "   "])
def test_optimized_entry_rejects_empty_description(prompt):
    handler, calls = _handler()

    result = asyncio.run(handler.generate_optimized(object(), prompt))

    assert isinstance(result, str) and result
    assert calls == []


@pytest.mark.parametrize(
    ("models", "malformed", "optimize", "expected"),
    [
        (["NAI Diffusion V5 Full"], False, True, True),
        (["NAI Diffusion V4 Full"], False, True, True),
        (["unknown-model"], False, True, False),
        (["NAI Diffusion V5 Full", "NAI Diffusion V5 Full"], False, True, False),
        ([], False, True, False),
        (["NAI Diffusion V5 Full"], True, True, False),
        (["NAI Diffusion V5 Full"], False, False, False),
    ],
)
def test_generation_modes_checks_actual_local_workflow(
    tmp_path, models, malformed, optimize, expected,
):
    workflow_path = tmp_path / "nai.json"
    workflow = {
        str(index): {
            "class_type": "NovelAIGenerator",
            "inputs": {"model": model, "width": 832, "height": 1216},
        }
        for index, model in enumerate(models, 1)
    }
    if not models:
        workflow = {"1": {"class_type": "KSampler", "inputs": {}}}
    workflow_path.write_text(
        "{" if malformed else json.dumps(workflow), encoding="utf-8",
    )
    handler, calls = _handler(config={
        "custom_workflow_enabled": True,
        "custom_workflow_path": str(workflow_path),
        "prompt_optimize_enabled": optimize,
    })
    del handler.generation_modes

    modes = handler.generation_modes()

    assert modes["prompt_optimize_enabled"] is optimize
    assert modes["nai_r_available"] is expected
    assert isinstance(modes["nai_r_reason"], str)
    assert calls == []


def test_generation_modes_reports_default_non_nai_workflow():
    handler, calls = _handler()
    del handler.generation_modes

    modes = handler.generation_modes()

    assert modes["prompt_optimize_enabled"] is True
    assert modes["nai_r_available"] is False
    assert modes["nai_r_reason"]
    assert calls == []


def test_optimized_entry_keeps_shared_size_limit_before_quota():
    from main import ComfyUIAgentPlugin

    class Event:
        def __init__(self):
            self.messages = []

        def get_sender_id(self):
            return "ordinary"

        def plain_result(self, text):
            return text

        async def send(self, result):
            self.messages.append(result)

    plugin = ComfyUIAgentPlugin.__new__(ComfyUIAgentPlugin)
    plugin.config = {"generation_whitelist_sender_ids": []}
    reservations = []

    def reserve(event):
        reservations.append(event)
        return "已到达额度边界"

    plugin._reserve_generation_call = reserve
    handler, _ = _handler(generate=plugin._generate)
    event = Event()

    asyncio.run(handler.generate_optimized(event, "少女", width=1024, height=1536))

    assert reservations == []
    assert len(event.messages) == 1 and "1MP" in event.messages[0]


def test_new_bridge_routes_optimized_callback_and_preserves_existing_tool():
    direct_calls, optimized_calls = [], []

    async def direct(event, prompt, **kwargs):
        direct_calls.append((event, prompt, kwargs))
        return "direct-result"

    async def optimized(event, prompt, **kwargs):
        optimized_calls.append((event, prompt, kwargs))
        return "optimized-result"

    bridge = LLMToolBridge(
        run_tool=_noop, generate=direct, edit=_noop, remove_bg=_noop,
        spell=_noop, reverse=_noop, generate_optimized=optimized,
        generation_modes=lambda: {
            "prompt_optimize_enabled": True, "nai_r_available": True, "nai_r_reason": "",
        },
    )
    event = object()
    assert asyncio.run(bridge.generate_optimized(
        event, "中文原文", width=832, height=1216, nai_r=True,
    )) == "optimized-result"
    assert optimized_calls == [(event, "中文原文", {"width": 832, "height": 1216, "nai_r": True})]
    assert direct_calls == []

    assert asyncio.run(bridge.generate(
        event, "1girl, solo", width=1024, height=1024,
        steps=28, cfg=5.5, negative_prompt="bad quality",
    )) == "direct-result"
    assert direct_calls == [(event, "1girl, solo", {
        "width": 1024, "height": 1024, "steps": 28,
        "cfg": 5.5, "negative_prompt": "bad quality",
    })]
    assert len(optimized_calls) == 1


@pytest.mark.parametrize("ready", [True, False])
def test_status_reports_configured_modes_even_when_comfyui_is_unavailable(ready):
    async def status(_args):
        return {"ok": ready, "error": "offline"}

    bridge = LLMToolBridge(
        run_tool=status, generate=_noop, edit=_noop, remove_bg=_noop,
        spell=_noop, reverse=_noop,
        generation_modes=lambda: {
            "prompt_optimize_enabled": True,
            "nai_r_available": False,
            "nai_r_reason": "当前工作流不是 NAI",
        },
    )

    result = asyncio.run(bridge.status(object()))

    assert "comfyui_generate_optimized" in result
    assert "优化" in result and "True" in result
    assert "NAI -r" in result and "False" in result
    assert "当前工作流不是 NAI" in result
    assert "1024" in result


def test_installed_astrbot_serializes_optimized_tool_schema():
    import main  # Registers the real decorator against the installed host.
    from astrbot.core.agent.tool import ToolSet
    from astrbot.core.provider.register import llm_tools

    tool = llm_tools.get_func("comfyui_generate_optimized")
    assert tool is not None
    schema = ToolSet([tool]).openai_schema()[0]["function"]
    assert schema["name"] == "comfyui_generate_optimized"
    parameters = schema["parameters"]
    assert {key: value["type"] for key, value in parameters["properties"].items()} == {
        "prompt": "string", "width": "number", "height": "number", "nai_r": "boolean",
    }
    # The installed host omits required; optional Python arguments must remain optional.
    assert not {"width", "height", "nai_r"}.intersection(parameters.get("required", []))
    visible_text = json.dumps(schema, ensure_ascii=False).lower()
    assert "natural language" in visible_text or "自然语言" in visible_text
    assert "1mp" in visible_text or "1024" in visible_text
    assert "-r" in visible_text
    assert "nai" in visible_text and ("工作流" in visible_text or "workflow" in visible_text)
    assert main.ComfyUIAgentPlugin.comfyui_generate_optimized is not None
