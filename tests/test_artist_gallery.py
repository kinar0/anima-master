from __future__ import annotations

import asyncio
import logging
import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, PngImagePlugin

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR))
sys.path.insert(0, str(PLUGIN_DIR / "agent_tools"))

import artist_gallery
from artist_gallery import ArtistGallery, SAMPLE_PROMPT, SAMPLE_SEED
from command_router import parse_hard_route
from comfyui_history import ComfyUIHistoryRunner
from main import ComfyUIAgentPlugin


CONFIG = {
    "default_artist_tags": "default artist,",
    "artist_presets": ["B=artist:b,", "A=1.2::artist:a::,"],
    "artist_negative_prompts": ["A=alpha negative"],
    "negative_prompt": "fallback negative",
}


async def _ready():
    return {"ok": True}


async def _notify(_message):
    pass


async def _render(args):
    Path(args[args.index("--sample-output") + 1]).write_bytes(b"test image")
    return {"ok": True}


def test_generation_command_is_not_a_normal_prompt():
    assert parse_hard_route("/anm 生成画师组示例图") == ("generate_artist_samples", "")
    assert parse_hard_route("/anima generate_artist_samples") == ("generate_artist_samples", "")
    assert parse_hard_route("/anm 生成画师组示例图 Test Artist") == ("generate_artist_samples", "Test Artist")
    assert parse_hard_route("/comfyui 画师组列表") == ("list_artist_presets", "")
    assert parse_hard_route("/anm list_artist") == ("list_artist_presets", "")


def test_sequential_batch_publication_and_cleanup(tmp_path, monkeypatch):
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    timeline = []

    async def pause(seconds):
        timeline.append(seconds)

    async def render(args):
        timeline.append(args)
        return await _render(args)

    monkeypatch.setattr(artist_gallery.asyncio, "sleep", pause)

    async def exercise():
        async def refresh(tool):
            return await gallery.regenerate(CONFIG, ensure_ready=_ready, run_tool=tool, notify=_notify)

        assert "已更新 3 张" in await refresh(render)
        first = gallery._current_batch()
        assert len(list(first.glob("*.png"))) == 3
        assert timeline[1::2] == [5, 5]
        for args, positive, negative in zip(
            timeline[::2], ("default artist", "artist:b", "1.2::artist:a::"),
            ("fallback negative", "fallback negative", "alpha negative"), strict=True,
        ):
            assert args[:3] == [
                "generate",
                f"--prompt=masterpiece, best quality, score_7, safe, {positive}, {SAMPLE_PROMPT}",
                f"--negative-prompt={negative}",
            ]
            assert args[args.index("--seed") + 1] == str(SAMPLE_SEED)

        async def fail_on_second(args):
            assert gallery._current_batch() == first
            if "artist:a" in args[1]:
                Path(args[-1]).write_bytes(b"incomplete")
                raise RuntimeError("backend failure")
            Path(args[-1]).write_bytes(b"refreshed")
            return {"ok": True}

        summary = await refresh(fail_on_second)
        assert "已更新 2 张" in summary
        assert "3. A（RuntimeError）" in summary
        assert gallery._current_batch() == first
        assert [path for path in tmp_path.iterdir() if path.is_dir()] == [first]
        contents = {name: path.read_bytes() for name, path in gallery.available_previews(CONFIG).items()}
        assert contents == {"": b"refreshed", "A": b"test image", "B": b"refreshed"}
        stale = first / "stale.png"
        stale.touch()
        assert "已更新 3 张" in await refresh(_render)
        assert not stale.exists()

    asyncio.run(exercise())


def test_read_only_gallery_cooldown_survives_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(artist_gallery, "BATCH_PAUSE_SECONDS", 0)
    clock = [1000]
    monkeypatch.setattr(artist_gallery.time, "time", lambda: clock[0])
    logger = logging.getLogger(__name__)
    gallery = ArtistGallery(tmp_path, logger)
    delivered = []

    async def send(rows):
        delivered.append(rows)

    async def exercise():
        group = "qq:GroupMessage:123"
        private = "qq:FriendMessage:123"
        assert "尚未生成" in await gallery.show(group, CONFIG, "B", send)
        assert not (tmp_path / "cooldowns.json").exists()
        await gallery.regenerate(CONFIG, ensure_ready=_ready, run_tool=_render, notify=_notify)
        assert await gallery.show(group, CONFIG, "B", send) is None
        assert [label for label, _ in delivered[-1]] == ["1. 默认", "2. B（当前）", "3. A"]
        assert all(path.is_file() for _, path in delivered[-1])
        reloaded = ArtistGallery(tmp_path, logger)
        clock[0] += 24 * 60 * 60 - 1
        assert "0 小时 1 分钟" in await reloaded.show(group, CONFIG, "B", send)
        assert await reloaded.show(private, CONFIG, "", send) is None
        clock[0] += 1
        updated = dict(CONFIG, artist_negative_prompts=["A=new negative"])
        assert await reloaded.show(group, updated, "B", send) is None
        assert delivered[-1][2][0] == "3. A"
        assert delivered[-1][2][1].read_bytes() == b"test image"

    asyncio.run(exercise())


def test_parallel_refresh_is_rejected_and_listing_uses_previous_image(tmp_path):
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    config = {"artist_presets": ["A=artist:a"]}

    async def exercise():
        async def refresh(tool):
            return await gallery.regenerate(config, ensure_ready=_ready, run_tool=tool, notify=_notify)

        await refresh(_render)
        first = gallery._current_batch()
        started, finish = asyncio.Event(), asyncio.Event()

        async def slow_render(args):
            started.set()
            await finish.wait()
            Path(args[-1]).write_bytes(b"refreshed")
            return {"ok": True}

        async def send(rows):
            assert rows[0][1].parent == first
            assert rows[0][1].read_bytes() == b"test image"

        running = asyncio.create_task(refresh(slow_render))
        await started.wait()
        try:
            assert "正在生成" in await refresh(_render)
            other_gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
            assert "正在生成" in await other_gallery.regenerate(
                config, ensure_ready=_ready, run_tool=_render, notify=_notify,
            )
            assert await gallery.show("qq:GroupMessage:123", config, "A", send) is None
        finally:
            finish.set()
            await running
        assert gallery.available_previews(config)["A"].read_bytes() == b"refreshed"

    asyncio.run(exercise())


def test_first_batch_publishes_as_it_goes_and_single_retry_leaves_other_images(tmp_path, monkeypatch):
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    monkeypatch.setattr(artist_gallery, "BATCH_PAUSE_SECONDS", 0)
    calls = []

    async def first_batch(args):
        calls.append(args)
        if "artist:a" in args[1]:
            assert set(gallery.available_previews(CONFIG)) == {"", "B"}
            return {"ok": False, "error": "workflow_failed"}
        return await _render(args)

    async def individual(args):
        calls.append(args)
        Path(args[-1]).write_bytes(b"single image")
        return {"ok": True}

    async def exercise():
        kwargs = {"ensure_ready": _ready, "notify": _notify}
        summary = await gallery.regenerate(CONFIG, run_tool=first_batch, **kwargs)
        assert "已更新 2 张" in summary
        assert "3. A（workflow_failed）" in summary
        assert set(gallery.available_previews(CONFIG)) == {"", "B"}
        assert "没有找到" in await gallery.regenerate(CONFIG, name="missing", run_tool=individual, **kwargs)
        assert "已更新 1 张" in await gallery.regenerate(CONFIG, name="A", run_tool=individual, **kwargs)
        assert len(calls) == 4 and "artist:a" in calls[-1][1]
        contents = {name: path.read_bytes() for name, path in gallery.available_previews(CONFIG).items()}
        assert contents == {"": b"test image", "A": b"single image", "B": b"test image"}

    asyncio.run(exercise())


def test_gallery_sends_one_chat_record_and_generation_requires_admin(tmp_path):
    cache = tmp_path / "example.png"
    Image.new("RGB", (832, 1216), "blue").save(cache)
    sent = []

    async def show(session, config, active, send):
        assert (session, config, active) == ("qq:GroupMessage:1", CONFIG, "A")
        await send([("1. A（当前）", cache), ("2. B", None)])

    async def send(chain):
        sent.append(chain)

    plugin = SimpleNamespace(config=CONFIG, _artist_gallery=SimpleNamespace(show=show))
    event = SimpleNamespace(
        get_platform_name=lambda: "aiocqhttp", get_self_id=lambda: "123",
        unified_msg_origin="qq:GroupMessage:1", chain_result=lambda chain: chain,
        send=send, is_admin=lambda: False,
    )
    assert asyncio.run(ComfyUIAgentPlugin._show_artist_gallery(plugin, event, "A")) is None
    assert "只有管理员" in asyncio.run(ComfyUIAgentPlugin._generate_artist_samples(plugin, event))
    assert len(sent) == len(sent[0]) == 1
    nodes = sent[0][0].nodes
    assert [component.text for component in [node.content[0] for node in nodes]] == [
        "1. A（当前）", "2. B\n示例图待更新",
    ]
    assert len(nodes[0].content) == 2
    assert nodes[0].content[1].file.startswith("base64://")
    assert len(nodes[1].content) == 1


def test_resume_from_named_group_and_web_job_reports_progress(tmp_path, monkeypatch):
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    monkeypatch.setattr(artist_gallery, "BATCH_PAUSE_SECONDS", 0)
    calls = []

    async def render(args):
        calls.append(args)
        return await _render(args)

    plugin = SimpleNamespace(
        _artist_gallery=gallery, _ensure_comfyui_ready=lambda event: _ready(), _run_tool=render,
    )

    async def exercise():
        summary = await gallery.regenerate(
            CONFIG, start_at="B", ensure_ready=_ready, run_tool=render, notify=_notify,
        )
        assert "已更新 2 张" in summary
        assert set(gallery.available_previews(CONFIG)) == {"B", "A"}
        await ComfyUIAgentPlugin._run_artist_web_job(plugin, "", CONFIG)
        assert set(gallery.available_previews(CONFIG)) == {"", "A", "B"}
        assert plugin._artist_web_job["state"] == "done"
        assert "已更新 1 张" in plugin._artist_web_job["message"]
        assert len(calls) == 3
        assert "default artist" in calls[-1][1]

    asyncio.run(exercise())


def test_only_first_output_is_cached_and_png_metadata_is_removed(tmp_path):
    content = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("prompt", "private artist tags")
    Image.new("RGB", (4, 4), "blue").save(content, format="PNG", pnginfo=metadata)
    runner = ComfyUIHistoryRunner(
        {"comfyui_base_url": "http://127.0.0.1:8188"}, tmp_path / "normal_outputs"
    )
    fetched = []

    def fetch(image, *, timeout):
        fetched.append(image["filename"])
        return content.getvalue()

    runner.client.view_image_bytes = fetch
    output = tmp_path / "sample.png"
    history = {"outputs": {"output": {"images": [{"filename": "first"}, {"filename": "second"}]}}}
    assert runner.save_sample(history, output) == ([output], 2)
    assert fetched == ["first"]
    assert not runner.image_outputs.exists()
    with Image.open(output) as image:
        assert image.info == {}


def test_bindings_survive_all_settings_changes_reload_and_failed_replacement(tmp_path, monkeypatch):
    monkeypatch.setattr(artist_gallery, "BATCH_PAUSE_SECONDS", 0)
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    kwargs = dict(ensure_ready=_ready, notify=_notify)

    async def fail(args):
        return {"ok": False, "error": "workflow_failed"}

    async def exercise():
        await gallery.regenerate(CONFIG, run_tool=_render, **kwargs)
        original = gallery.available_previews(CONFIG)
        changed = dict(CONFIG, artist_presets=["A=changed artist", "B=changed b", "C=artist:c"],
                       default_artist_tags="changed default", negative_prompt="new negative",
                       artist_negative_prompts=["A=changed negative"], quality_prefix="new quality",
                       style_tags="new style", artist_sample_prompt="new scene", artist_cfg=7,
                       artist_sampler="k_euler", artist_scheduler="karras")
        reloaded = ArtistGallery(tmp_path, logging.getLogger(__name__))
        assert reloaded.available_previews(changed) == original
        assert "失败 4 张" in await reloaded.regenerate(changed, run_tool=fail, **kwargs)
        assert reloaded.available_previews(changed) == original
        await reloaded.regenerate(changed, name="A", run_tool=_render, **kwargs)
        updated = reloaded.available_previews(changed)
        assert updated["A"] != original["A"]
        assert updated["B"] == original["B"]
        assert updated[""] == original[""]
        # Reverting config must keep the latest successful image, not revive an older hash.
        assert reloaded.available_previews(CONFIG)["A"] == updated["A"]
        assert "C" not in updated
        reduced = dict(changed, artist_presets=["C=artist:c"])
        await reloaded.regenerate(reduced, run_tool=_render, **kwargs)
        # Full cleanup cannot remove bindings for temporarily removed groups.
        restored = ArtistGallery(tmp_path, logging.getLogger(__name__)).available_previews(CONFIG)
        assert restored["A"] == updated["A"] and restored["A"].is_file()
        assert restored["B"] == original["B"] and restored["B"].is_file()

    asyncio.run(exercise())


def test_legacy_cache_is_adopted_without_guessing_group_ownership(tmp_path):
    from uuid import uuid4
    import json

    directory = tmp_path / uuid4().hex
    directory.mkdir()
    (tmp_path / "current.json").write_text(json.dumps(directory.name), encoding="utf-8")
    sample = next(s for s in artist_gallery._samples(CONFIG) if s.name == "A")
    image = directory / sample.filename
    Image.new("RGB", (8, 8), "blue").save(image)
    gallery = ArtistGallery(tmp_path, logging.getLogger(__name__))
    assert gallery.available_previews(CONFIG) == {"A": image}
    changed = dict(CONFIG, artist_presets=["B=different artist", "A=new artist", "Other=new artist"])
    reloaded = ArtistGallery(tmp_path, logging.getLogger(__name__))
    assert reloaded.available_previews(changed) == {"A": image}
    assert asyncio.run(reloaded.dashboard_preview(changed, "A"))
    assert asyncio.run(reloaded.dashboard_preview(changed, "Other")) is None
