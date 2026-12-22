from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


HELPER = Path(__file__).resolve().parents[1] / "agent_tools" / "comfyui_agent.py"


def _run_helper(
    cwd: Path, *args: str, python_path: Path | None = None
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    # Tests import plugin modules in-process. The real helper gets no such path.
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONSAFEPATH", None)
    env["PYTHONIOENCODING"] = "utf-8"
    if python_path is not None:
        env["PYTHONPATH"] = str(python_path)
    return subprocess.run(
        [sys.executable, str(HELPER), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
        check=False,
    )


def test_cli_bootstraps_plugin_imports_outside_plugin_directory(tmp_path: Path):
    result = _run_helper(tmp_path, "--help")

    assert result.returncode == 0, result.stderr
    assert "status" in result.stdout
    assert "generate" in result.stdout


@pytest.mark.parametrize("block_image_imports", [False, True])
def test_cli_status_reads_runtime_config_and_reaches_api(
    tmp_path: Path, block_image_imports: bool
):
    requested_paths: list[str] = []
    guard_dir = None
    if block_image_imports:
        guard_dir = tmp_path / "import_guard"
        guard_dir.mkdir()
        (guard_dir / "sitecustomize.py").write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "class RejectImageImports:\n"
            "    def find_spec(self, fullname, path=None, target=None):\n"
            "        if fullname == 'PIL' or fullname.startswith('PIL.'):\n"
            "            raise ImportError('image DLLs intentionally unavailable')\n"
            "sys.meta_path.insert(0, RejectImageImports())\n"
            "Path(__file__).with_suffix('.loaded').write_text('loaded', encoding='utf-8')\n",
            encoding="utf-8",
        )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requested_paths.append(self.path)
            if self.path == "/queue":
                payload = {"queue_running": [], "queue_pending": []}
            elif self.path == "/system_stats":
                payload = {"system": {"comfyui_version": "test"}, "devices": []}
            elif self.path == "/object_info" or self.path.startswith("/object_info/"):
                payload = {
                    node: {"input": {"required": {field: [[model]]}}}
                    for node, field, model in (
                        ("UNETLoader", "unet_name", "test-unet"),
                        ("CLIPLoader", "clip_name", "test-clip"),
                        ("VAELoader", "vae_name", "test-vae"),
                    )
                }
                if self.path != "/object_info":
                    node = self.path.rsplit("/", 1)[-1]
                    if node not in payload:
                        self.send_error(404)
                        return
                    payload = {node: payload[node]}
            else:
                self.send_error(404)
                return
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    (tmp_path / "astrbot").mkdir()
    config_dir = tmp_path / "data" / "config"
    config_dir.mkdir(parents=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base_url = f"http://127.0.0.1:{server.server_port}"
        (config_dir / "astrbot_plugin_anima_master_config.json").write_text(
            json.dumps(
                {
                    "anima_master_comfyui_connection": {"comfyui_base_url": base_url},
                    "anima_master_models": {
                        "unet_name": "test-unet",
                        "clip_name": "test-clip",
                        "vae_name": "test-vae",
                    },
                }
            ),
            encoding="utf-8-sig",
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            quick = _run_helper(
                tmp_path, "status", "--quick", python_path=guard_dir
            )
            assert quick.returncode == 0, quick.stderr
            quick_status = json.loads(quick.stdout)
            assert quick_status["ok"] is True
            assert quick_status["comfyui_api_reachable"] is True
            assert quick_status["capabilities_checked"] is False
            assert requested_paths == ["/queue"]

            readiness = _run_helper(
                tmp_path, "status", "--readiness", python_path=guard_dir
            )
            assert readiness.returncode == 0, readiness.stderr
            readiness_status = json.loads(readiness.stdout)
            assert readiness_status["ok"] is True
            assert readiness_status["comfyui_api_reachable"] is True
            assert readiness_status["capabilities_checked"] is True
            assert requested_paths == [
                "/queue",
                "/queue",
                "/object_info/UNETLoader",
                "/object_info/CLIPLoader",
                "/object_info/VAELoader",
            ]

            full = _run_helper(tmp_path, "status", python_path=guard_dir)
            assert full.returncode == 0, full.stderr
            full_status = json.loads(full.stdout)
            assert full_status["base_url"] == base_url
            assert full_status["ok"] is True
            assert all(full_status[key] for key in (
                "unet_available", "clip_available", "vae_available"
            ))
            assert requested_paths == [
                "/queue",
                "/queue",
                "/object_info/UNETLoader",
                "/object_info/CLIPLoader",
                "/object_info/VAELoader",
                "/queue",
                "/object_info",
                "/system_stats",
            ]
            if guard_dir is not None:
                assert (guard_dir / "sitecustomize.loaded").read_text(
                    encoding="utf-8"
                ) == "loaded"
        finally:
            server.shutdown()
            thread.join(timeout=5)
