from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
import requests


PLUGIN_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = PLUGIN_DIR / "agent_tools"
for directory in (PLUGIN_DIR, TOOLS_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from comfyui_startup import ComfyUIStartupManager
from comfyui_status import build_status_payload


class _Logger:
    def __init__(self):
        self.warnings: list[str] = []

    def warning(self, message, *args):
        self.warnings.append(message % args if args else message)

    def info(self, *_args):
        pass


class _Event:
    def get_sender_id(self):
        return "sender"

    def is_admin(self):
        return False


def _ready_status() -> dict:
    return {
        "ok": True,
        "comfyui_api_reachable": True,
        "capabilities_checked": True,
        "unet_available": True,
        "clip_available": True,
        "vae_available": True,
    }


def _timeout_status() -> dict:
    return {
        "ok": False,
        "connection_issue": "api_read_timeout",
        "connection_hint": "ComfyUI API 响应过慢。可能正在启动、卡住或负载过高。",
    }


def _manager(run_status, *, config=None, run_health=None):
    settings = {
        "readiness_retry_delay_seconds": 0,
        "readiness_cache_seconds": 300,
        "auto_start_admin_only": False,
        **(config or {}),
    }
    return ComfyUIStartupManager(
        root=Path("."),
        config=settings,
        logger=_Logger(),
        get_bool=lambda key, default: settings.get(key, default),
        get_int=lambda key, default: settings.get(key, default),
        get_str=lambda key, default="": settings.get(key, default),
        run_status=run_status,
        run_health=run_health,
    )


def _model_config() -> dict:
    return {
        "comfyui_base_url": "http://127.0.0.1:8188",
        "unet_name": "test-unet",
        "clip_name": "test-clip",
        "vae_name": "test-vae",
    }


def _object_info() -> dict:
    return {
        node: {"input": {"required": {field: [[model]]}}}
        for node, field, model in (
            ("UNETLoader", "unet_name", "test-unet"),
            ("CLIPLoader", "clip_name", "test-clip"),
            ("VAELoader", "vae_name", "test-vae"),
        )
    }


def test_recent_validated_status_survives_transient_api_timeout():
    statuses = iter(
        [_ready_status(), _timeout_status(), _timeout_status(), _timeout_status()]
    )
    logger = _Logger()

    async def run_status():
        return next(statuses)

    manager = ComfyUIStartupManager(
        root=Path("."),
        config={"readiness_retry_delay_seconds": 0, "readiness_cache_seconds": 300},
        logger=logger,
        get_bool=lambda _key, default: default,
        get_int=lambda key, default: {
            "readiness_retry_delay_seconds": 0,
            "readiness_cache_seconds": 300,
        }.get(key, default),
        get_str=lambda _key, default="": default,
        run_status=run_status,
    )

    assert asyncio.run(manager.ensure_ready(_Event()))["ok"] is True
    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is True
    assert result["status"]["readiness_source"] == "recent_validated_cache"
    assert logger.warnings


def test_recent_validated_status_uses_lightweight_health_probe():
    full_checks = 0
    health_checks = 0

    async def run_status():
        nonlocal full_checks
        full_checks += 1
        return _ready_status()

    async def run_health():
        nonlocal health_checks
        health_checks += 1
        return {"ok": True, "comfyui_api_reachable": True}

    manager = ComfyUIStartupManager(
        root=Path("."),
        config={"readiness_cache_seconds": 300},
        logger=_Logger(),
        get_bool=lambda _key, default: default,
        get_int=lambda key, default: 300 if key == "readiness_cache_seconds" else default,
        get_str=lambda _key, default="": default,
        run_status=run_status,
        run_health=run_health,
    )

    assert asyncio.run(manager.ensure_ready(_Event()))["ok"] is True
    assert asyncio.run(manager.ensure_ready(_Event()))["ok"] is True
    assert full_checks == 1
    assert health_checks == 1


@pytest.mark.parametrize("include_diagnostics", [True, False])
def test_status_retains_reachable_flag_when_object_info_times_out(
    monkeypatch, include_diagnostics
):
    import comfyui_status as status_module

    class _Client:
        def __init__(self, _config):
            pass

        def get_json(self, path, timeout):
            if path == "/queue":
                return {"queue_running": [], "queue_pending": []}
            raise requests.exceptions.ReadTimeout("object info busy")

    monkeypatch.setattr(status_module, "ComfyUIHttpClient", _Client)

    payload = build_status_payload({}, [], include_diagnostics=include_diagnostics)

    assert payload["ok"] is False
    assert payload["comfyui_api_reachable"] is True
    assert payload["connection_issue"] == "api_read_timeout"
    assert payload["capabilities_checked"] is False


@pytest.mark.parametrize(
    ("include_capabilities", "include_diagnostics"), [(False, True), (True, False)]
)
def test_generation_health_checks_skip_full_inventory_gpu_statistics_and_dns(
    monkeypatch, include_capabilities, include_diagnostics
):
    import comfyui_status as status_module

    requested_paths = []

    class _Client:
        def __init__(self, _config):
            pass

        def get_json(self, path, timeout):
            requested_paths.append(path)
            if path == "/queue":
                return {"queue_running": [], "queue_pending": []}
            if path.startswith("/object_info/") and include_capabilities:
                node = path.rsplit("/", 1)[-1]
                return {node: _object_info()[node]}
            if path == "/object_info":
                raise requests.exceptions.ReadTimeout("full custom node inventory is busy")
            raise AssertionError(f"unexpected diagnostic endpoint: {path}")

    def unexpected_dns(*_args, **_kwargs):
        pytest.fail("generation readiness must not perform DNS diagnostics")

    monkeypatch.setattr(status_module, "ComfyUIHttpClient", _Client)
    monkeypatch.setattr(status_module.socket, "getaddrinfo", unexpected_dns)

    payload = build_status_payload(
        _model_config(),
        [],
        include_capabilities=include_capabilities,
        include_diagnostics=include_diagnostics,
    )

    assert payload["ok"] is True
    assert payload["comfyui_api_reachable"] is True
    assert payload["capabilities_checked"] is include_capabilities
    expected_paths = ["/queue"]
    if include_capabilities:
        expected_paths.extend(
            f"/object_info/{node}" for node in ("UNETLoader", "CLIPLoader", "VAELoader")
        )
        assert all(
            payload[key] for key in ("unet_available", "clip_available", "vae_available")
        )
    assert requested_paths == expected_paths
    assert payload["dns_checks"] == {}


def test_slow_gpu_statistics_do_not_block_first_generation(monkeypatch):
    import comfyui_status as status_module

    requested_paths = []

    class _Client:
        def __init__(self, _config):
            pass

        def get_json(self, path, timeout):
            requested_paths.append(path)
            if path == "/queue":
                return {"queue_running": [["active prompt"]], "queue_pending": []}
            if path == "/object_info":
                return _object_info()
            if path == "/system_stats":
                raise requests.exceptions.ReadTimeout("GPU statistics are busy")
            raise AssertionError(path)

    monkeypatch.setattr(status_module, "ComfyUIHttpClient", _Client)
    monkeypatch.setattr(status_module.socket, "getaddrinfo", lambda *_args: [])

    async def run_status():
        return build_status_payload(_model_config(), [])

    manager = _manager(run_status)
    assert manager._last_ready_status == {}

    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is True
    assert result["status"]["comfyui_api_reachable"] is True
    assert result["status"]["capabilities_checked"] is True
    assert "ReadTimeout" in result["status"]["system_stats_error"]
    assert result["status"]["connection_issue"] == ""
    assert requested_paths == ["/queue", "/object_info", "/system_stats"]


@pytest.mark.parametrize(
    "queue_response",
    [
        [],
        {},
        {"queue_running": [], "queue_pending": {}},
        {"queue_running": None, "queue_pending": []},
    ],
)
def test_queue_health_rejects_non_comfyui_json(monkeypatch, queue_response):
    import comfyui_status as status_module

    class _Client:
        def __init__(self, _config):
            pass

        def get_json(self, path, timeout):
            assert path == "/queue"
            return queue_response

    monkeypatch.setattr(status_module, "ComfyUIHttpClient", _Client)

    payload = build_status_payload({}, [], include_capabilities=False)

    assert payload["ok"] is False
    assert payload["comfyui_api_reachable"] is False
    assert payload["capabilities_checked"] is False
    assert "invalid_comfyui_queue_response" in payload["error"]


def test_connection_refusal_cannot_be_hidden_by_recent_ready_cache():
    refused = {
        "ok": False,
        "comfyui_api_reachable": False,
        "connection_issue": "connection_refused",
    }

    async def run_status():
        return _ready_status()

    async def run_health():
        return refused

    manager = _manager(run_status, run_health=run_health)
    assert asyncio.run(manager.ensure_ready(_Event()))["ok"] is True

    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is False
    assert result["error"] == "comfyui_offline"
    assert result["status"]["connection_issue"] == "connection_refused"


@pytest.mark.parametrize("auto_start", [False, True])
@pytest.mark.parametrize("expired_cache", [False, True])
def test_timeout_without_valid_cache_is_busy_and_never_starts_another_process(
    monkeypatch, auto_start, expired_cache
):
    async def run_status():
        return _timeout_status()

    async def unexpected_start():
        pytest.fail("a slow running API must not launch another ComfyUI")

    manager = _manager(run_status, config={"auto_start": auto_start})
    if expired_cache:
        manager._remember_ready(_ready_status())
        manager._last_ready_at -= 301
    monkeypatch.setattr(manager, "start_comfyui_process", unexpected_start)

    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is False
    assert result["error"] == "comfyui_busy"
    assert result["status"]["connection_issue"] == "api_read_timeout"


@pytest.mark.parametrize(
    "missing_model", ["unet_available", "clip_available", "vae_available"]
)
def test_reachable_api_with_missing_builtin_model_remains_blocked(
    monkeypatch, missing_model
):
    status = {**_ready_status(), missing_model: False}

    async def run_status():
        return status

    async def unexpected_start():
        pytest.fail("model configuration errors must not launch another ComfyUI")

    manager = _manager(run_status, config={"auto_start": True})
    monkeypatch.setattr(manager, "start_comfyui_process", unexpected_start)

    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is False
    assert result["error"] == "comfyui_configuration_invalid"
    assert result["status"][missing_model] is False


@pytest.mark.parametrize("helper_error", ["empty_tool_output", "invalid_tool_json"])
def test_broken_helper_is_not_reported_as_server_offline_or_started(
    monkeypatch, helper_error
):
    async def run_status():
        return {"ok": False, "error": helper_error}

    async def unexpected_start():
        pytest.fail("a broken helper cannot prove ComfyUI needs starting")

    manager = _manager(run_status, config={"auto_start": True})
    monkeypatch.setattr(manager, "start_comfyui_process", unexpected_start)

    result = asyncio.run(manager.ensure_ready(_Event()))

    assert result["ok"] is False
    assert result["error"] == "comfyui_check_failed"
    assert result["status"]["error"] == helper_error
