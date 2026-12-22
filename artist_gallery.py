from __future__ import annotations

import asyncio
import base64
import errno
import hashlib
import json
import math
import os
import re
import time
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

try:
    from .prompt_presets import (
        active_negative_prompt, active_quality_tags, active_style_tags, artist_preset_list,
    )
except ImportError:  # pragma: no cover
    from prompt_presets import (
        active_negative_prompt, active_quality_tags, active_style_tags, artist_preset_list,
    )


SAMPLE_PROMPT = (
    "1girl, solo, adult woman, short brown hair, green eyes, blue coat, white scarf, "
    "holding a book, looking at viewer, upper body, outdoors, flower garden, "
    "sunlight, blue sky"
)
SAMPLE_SEED = 472931
SAMPLE_SIZE = (832, 1216)
BATCH_PAUSE_SECONDS = 5
COOLDOWN_SECONDS = 24 * 60 * 60
GalleryRows = list[tuple[str, Path | None]]


@contextmanager
def _generation_file_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in {errno.EAGAIN, errno.EACCES, errno.EDEADLK}:
                raise
            yield False
        else:
            yield True


@dataclass(frozen=True)
class Sample:
    name: str
    label: str
    positive: str
    negative: str
    filename: str
    cfg: float | None = None
    sampler: str = ""
    scheduler: str = ""


def sample_prompt(config: dict[str, Any]) -> str:
    return str(config.get("artist_sample_prompt") or "").strip() or SAMPLE_PROMPT


def _samples(config: dict[str, Any], active: str = "") -> list[Sample]:
    samples = []
    common_prompt = sample_prompt(config)
    quality = active_quality_tags(config)
    style = active_style_tags(config)
    for index, (name, tags) in enumerate(artist_preset_list(config), start=1):
        try:
            from .tag_cleaner import join_prompt_parts
        except ImportError:
            from tag_cleaner import join_prompt_parts
        positive = join_prompt_parts([quality, tags, style, common_prompt])
        try:
            from .artist_cfg import active_artist_cfg, active_artist_sampling
        except ImportError:
            from artist_cfg import active_artist_cfg, active_artist_sampling
        cfg = active_artist_cfg(config, index)
        sampling = active_artist_sampling(config, index)
        negative = active_negative_prompt(config, index)
        digest = hashlib.sha256(json.dumps(
            [name, positive, negative, SAMPLE_SEED, SAMPLE_SIZE] + ([cfg] if cfg is not None else []) + ([sampling] if any(sampling.values()) else []), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        marker = "（当前）" if name == (active or "默认") else ""
        key = "" if index == 1 and str(config.get("default_artist_tags") or "").strip() else name
        samples.append(Sample(key, f"{index}. {name}{marker}", positive, negative, f"{digest}.png", cfg, **sampling))
    return samples


def preview_base64(path: Path, *, side: int = 384) -> str:
    from PIL import Image

    with Image.open(path) as image:
        image.thumbnail((side, side), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.convert("RGB").save(output, format="JPEG", quality=78, optimize=True)
    return base64.b64encode(output.getvalue()).decode("ascii")


def _write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return fallback


class ArtistGallery:
    def __init__(self, directory: Path, logger: Any):
        self.directory = directory.resolve()
        self.logger = logger
        self._generation_lock = asyncio.Lock()
        self._publication_lock = asyncio.Lock()

    def _batch_directory(self, batch_id: str) -> Path:
        if not isinstance(batch_id, str) or UUID(batch_id).hex != batch_id:
            raise ValueError("invalid artist gallery batch ID")
        directory = self.directory / batch_id
        if directory.resolve() != directory:
            raise ValueError("artist gallery batch path escaped its cache directory")
        return directory

    def _current_batch(self) -> Path | None:
        batch_id = _read_json(self.directory / "current.json", None)
        return self._batch_directory(batch_id) if batch_id is not None else None

    def available_previews(self, config: dict[str, Any]) -> dict[str, Path]:
        directory = self._current_batch()
        if directory is None:
            return {}
        bindings = self._bindings()
        previous = dict(bindings)
        previews = {}
        for sample in _samples(config):
            # Group identity survives edits to prompts and sampling settings.
            filename = bindings.get(sample.name, sample.filename)
            path = directory / filename
            if path.is_file():
                previews[sample.name] = path
                bindings[sample.name] = filename
        if bindings != previous:
            _write_json(self.directory / "bindings.json", bindings)
        return previews

    def _bindings(self) -> dict[str, str]:
        bindings = _read_json(self.directory / "bindings.json", {})
        if not isinstance(bindings, dict) or any(
            not isinstance(name, str) or not isinstance(filename, str)
            or not re.fullmatch(r"[0-9a-f]{64}\.png", filename)
            for name, filename in bindings.items()
        ):
            raise ValueError("invalid artist gallery bindings")
        return bindings

    async def dashboard_preview(self, config: dict[str, Any], name: str) -> str | None:
        async with self._publication_lock:
            path = self.available_previews(config).get(name)
            return await asyncio.to_thread(preview_base64, path, side=768) if path else None

    def _delete_batch(self, directory: Path) -> None:
        directory = self._batch_directory(directory.name)
        try:
            for path in directory.glob("*.png"):
                path.unlink()
            directory.rmdir()
        except FileNotFoundError:
            pass
        except OSError as exc:
            self.logger.warning("[artist_gallery] cache cleanup failed: %s", type(exc).__name__)

    def _claim(self, session: str) -> str:
        path = self.directory / "cooldowns.json"
        deadlines = _read_json(path, {})
        if not isinstance(deadlines, dict):
            raise ValueError("invalid artist gallery cooldown data")
        now = time.time()
        deadlines = {
            key: deadline for key, deadline in deadlines.items()
            if isinstance(deadline, (int, float)) and math.isfinite(deadline) and deadline > now
        }
        if session in deadlines:
            hours, minutes = divmod(math.ceil((deadlines[session] - now) / 60), 60)
            return f"本会话每 24 小时可查看一次画师组，请在 {hours} 小时 {minutes} 分钟后再试。"
        deadlines[session] = now + COOLDOWN_SECONDS
        _write_json(path, deadlines)
        return ""

    async def show(
        self,
        session: str,
        config: dict[str, Any],
        active: str,
        send: Callable[[GalleryRows], Awaitable[None]],
    ) -> str | None:
        if not session:
            return "无法识别当前会话，暂不能查看画师组。"
        samples = _samples(config, active)
        if not samples:
            return "当前没有可用的画师组。"
        try:
            async with self._publication_lock:
                directory = self._current_batch()
                if directory is None:
                    return "画师组示例图尚未生成，请管理员先运行 /anm 生成画师组示例图。"
                previews = self.available_previews(config)
                rows = []
                for sample in samples:
                    rows.append((sample.label, previews.get(sample.name)))
                if not any(path for _, path in rows):
                    return "没有匹配当前画师组配置的示例图，请管理员重新生成。"
                cooldown = self._claim(session)
                if cooldown:
                    return cooldown
                await send(rows)
        except Exception as exc:
            self.logger.warning("[artist_gallery] gallery delivery failed: %s", type(exc).__name__)
            return "画师组示例图暂时无法发送，也可在 AstrBot WebUI 的「画师组管理」面板查看。"
        return None

    async def regenerate(
        self,
        config: dict[str, Any],
        *,
        name: str | None = None,
        start_at: str = "",
        ensure_ready: Callable[[], Awaitable[dict[str, Any]]],
        run_tool: Callable[[list[str]], Awaitable[dict[str, Any]]],
        notify: Callable[[str], Awaitable[None]],
        progress: Callable[[int, int, int, str], None] | None = None,
    ) -> str:
        if self._generation_lock.locked():
            return "正在生成一批画师组示例图，请等待当前批次完成。"
        with _generation_file_lock(self.directory / "generation.lock") as acquired:
            if not acquired:
                return "正在生成一批画师组示例图，请等待当前批次完成。"
            return await self._generate_locked(
                config, name, start_at, ensure_ready, run_tool, notify, progress,
            )

    async def _generate_locked(self, config, name, start_at, ensure_ready, run_tool, notify, progress) -> str:
        samples = _samples(config)
        if not samples:
            return "当前没有可用的画师组。"
        targets = (
            [sample for sample in samples if sample.name == name]
            or [sample for sample in samples if not sample.name and name == "默认"]
        ) if name is not None else samples
        if start_at:
            offset = next((index for index, sample in enumerate(targets) if sample.name == start_at), None)
            targets = targets[offset:] if offset is not None else []
        if not targets:
            return f"没有找到画师组「{name or start_at}」。请填写完整组名。"
        async with self._generation_lock:
            staging = self._batch_directory(uuid4().hex)
            updated = 0
            failures = []
            try:
                if not (await ensure_ready()).get("ok"):
                    return "ComfyUI 暂不可用，未更新画师组示例图。"
                staging.mkdir(parents=True)
                self.available_previews(config)  # Adopt matching legacy files before replacing any.
                notice = f"开始生成 {len(targets)} 张画师组示例图，成功的图片会逐张发布。"
                if len(targets) > 1:
                    notice += f"每张结束后间隔 {BATCH_PAUSE_SECONDS} 秒再提交下一张。"
                await notify(notice)
                for index, sample in enumerate(targets):
                    if index:
                        await asyncio.sleep(BATCH_PAUSE_SECONDS)
                    output = staging / sample.filename
                    if progress:
                        progress(index, len(targets), updated, sample.label)
                    try:
                        payload = await run_tool([
                            "generate", f"--prompt={sample.positive}", f"--negative-prompt={sample.negative}",
                            "--seed", str(SAMPLE_SEED), "--width", str(SAMPLE_SIZE[0]),
                            "--height", str(SAMPLE_SIZE[1]), "--override-size",
                            "--sample-output", str(output),
                        ] + (["--cfg", str(sample.cfg), "--override-cfg"] if sample.cfg is not None else [])
                            + (["--artist-sampler", sample.sampler] if sample.sampler else [])
                            + (["--artist-scheduler", sample.scheduler] if sample.scheduler else []))
                        if not payload.get("ok") or not output.is_file():
                            code = str(payload.get("error") or "no_image")
                            failures.append((sample.label, code if re.fullmatch(r"[a-z][a-z0-9_]{0,79}", code) else "backend_error"))
                            continue
                        await self._publish_sample(output, sample.name)
                        updated += 1
                    except Exception as exc:
                        failures.append((sample.label, type(exc).__name__))
                if name is None and not start_at and not failures:
                    async with self._publication_lock:
                        directory = self._current_batch()
                        keep = set(self._bindings().values())
                        for path in directory.glob("*.png"):
                            if path.name not in keep:
                                path.unlink()
            except Exception as exc:
                self.logger.warning("[artist_gallery] batch generation failed: %s", type(exc).__name__)
                return f"示例图任务未正常结束；已发布 {updated} 张，其余缓存未替换。"
            finally:
                self._delete_batch(staging)
        message = f"已更新 {updated} 张画师组示例图。"
        if failures:
            failed_names = "、".join(f"{label}（{reason}）" for label, reason in failures)
            self.logger.warning("[artist_gallery] samples failed: %s", failed_names)
            message += (
                f"\n失败 {len(failures)} 张：{failed_names}。已绑定的旧图会继续显示。"
                "\n可用 /anm 生成画师组示例图 <组名> 单独重试。"
            )
        return message

    async def _publish_sample(self, output: Path, name: str) -> None:
        async with self._publication_lock:
            directory = self._current_batch()
            if directory is not None:
                directory.mkdir(exist_ok=True)
                output.replace(directory / output.name)
                bindings = self._bindings()
                bindings[name] = output.name
                _write_json(self.directory / "bindings.json", bindings)
                return
            directory = self._batch_directory(uuid4().hex)
            directory.mkdir()
            try:
                output.replace(directory / output.name)
                _write_json(self.directory / "current.json", directory.name)
                _write_json(self.directory / "bindings.json", {name: output.name})
            except Exception:
                self._delete_batch(directory)
                raise
