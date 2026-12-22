from __future__ import annotations

import sys
from pathlib import Path

import pytest


PLUGIN_DIR = Path(__file__).resolve().parents[1]
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

from comfyui_runtime import ComfyUIRuntime  # noqa: E402


@pytest.mark.parametrize(
    "error, status, expected",
    [
        ("comfyui_busy", {}, "暂时无响应"),
        ("comfyui_configuration_invalid", {}, "可以连接"),
        ("comfyui_check_failed", {"error": "empty_tool_output"}, "检查程序"),
    ],
)
def test_readiness_failure_explains_cause_without_reporting_stopped_service(
    error, status, expected
):
    runtime = ComfyUIRuntime.__new__(ComfyUIRuntime)
    message = runtime.failure_reason({"error": error, "status": status})

    assert expected in message
    assert "ComfyUI 未启动" not in message
    assert "开启“由 AstrBot 启动" not in message


def test_checker_failure_keeps_the_error_code_visible():
    runtime = ComfyUIRuntime.__new__(ComfyUIRuntime)
    assert "invalid_tool_json" in runtime.failure_reason({
        "error": "comfyui_check_failed",
        "status": {"error": "invalid_tool_json", "stderr": "private diagnostic"},
    })
    assert "private diagnostic" not in runtime.failure_reason({
        "error": "comfyui_check_failed",
        "status": {"error": "empty_tool_output", "stderr": "private diagnostic"},
    })
