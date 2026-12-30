"""Single-image jobs for the authenticated plugin page, with no QQ delivery."""
import asyncio
import base64
import inspect
import json
import logging
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

try:
    from .agent_tools.comfyui_sizes import is_valid_generation_size, parse_size
    from .command_router import parse_generation_size
    from .prompt_block_rules import blocked_prompt_message
    from .prompt_presets import apply_config_preset, artist_preset_list
    from .scene_direct import _IDENTITY, has_direct_flag, has_mode_conflict
    from .scene_shortcuts import DATE
except ImportError:
    from agent_tools.comfyui_sizes import is_valid_generation_size, parse_size
    from command_router import parse_generation_size
    from prompt_block_rules import blocked_prompt_message
    from prompt_presets import apply_config_preset, artist_preset_list
    from scene_direct import _IDENTITY, has_direct_flag, has_mode_conflict
    from scene_shortcuts import DATE

MAX_STUDIO_PIXELS = 1024 * 1024
STUDIO_PRESET_SIZES = [
    "1216x832",
    "1152x896",
    "1280x768",
    "1280x704",
    "1344x768",
    "1408x704",
    "1024x1024",
    "896x896",
    "768x768",
    "832x1216",
    "896x1152",
    "768x1280",
    "704x1280",
    "768x1344",
    "704x1408",
]
_R_SWITCH_RE = re.compile(r"(?<!\S)-[rR](?=$|[\s,，;；])")
_COLOR_PALETTE = ("pink", "blue", "gold", "sage", "violet", "coral")
DEFAULT_COLLECT_DIR = Path(r"D:\works\大四\角色设计\dream_video_pilot\04_不需要做梦_分镜\取景台选图")
_DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,(.+)$", re.IGNORECASE | re.DOTALL)
_ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _safe_filename_token(value: str, fallback: str = "未分组", max_len: int = 40) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(value or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    if not cleaned:
        return fallback
    return cleaned[:max_len]


def _validate_studio_size(value: object) -> tuple[int, int]:
    parsed = parse_size(str(value or ""))
    if not parsed:
        raise ValueError("尺寸格式无效，请输入如 1216x832 的宽高。")
    w, h = parsed
    if not is_valid_generation_size(w, h) or w % 64 != 0 or h % 64 != 0:
        raise ValueError("尺寸须在 512–1756 之间，且宽高均为 64 的倍数。")
    if w * h > MAX_STUDIO_PIXELS:
        raise ValueError(f"取景台尺寸总像素不能超过 1024×1024（{MAX_STUDIO_PIXELS}）。")
    return w, h


def _short_label(name: str) -> str:
    clean = str(name or "").strip()
    if len(clean) >= 4 and clean.startswith(("千早", "丰川", "长崎", "高松", "椎名", "要乐", "八幡", "祐天", "三角", "若叶")):
        return clean[2:]
    return clean


def _build_character_catalog(plugin) -> tuple[list[dict], list[dict]]:
    by_id: dict[str, dict] = {}
    alias_to_id: dict[str, str] = {}

    def register_char(cid: str, name: str, short_name: str, color: str, identity: str, tag_name: str = "") -> dict:
        if cid in by_id:
            entry = by_id[cid]
            if not entry["identityTags"] and identity:
                entry["identityTags"] = identity
            return entry
        entry = {
            "id": cid,
            "name": name,
            "shortName": short_name,
            "tagName": tag_name or cid,
            "color": color,
            "identityTags": identity,
            "outfits": [],
        }
        by_id[cid] = entry
        for key in (cid, name, short_name, tag_name):
            norm = re.sub(r"[\s_-]", "", str(key or "").casefold())
            if norm:
                alias_to_id[norm] = cid
        return entry

    for idx, (full_name, suit) in enumerate(DATE.items()):
        cid = suit.aliases[1]
        short = suit.aliases[0]
        entry = register_char(
            cid,
            full_name,
            short,
            _COLOR_PALETTE[idx % len(_COLOR_PALETTE)],
            _IDENTITY.get(full_name, ""),
            tag_name=cid,
        )
        entry["outfits"].append({
            "id": f"builtin_date_{cid}",
            "label": "约会装",
            "tags": "",
            "negative": suit.negative,
            "builtinDate": True,
        })
        for alias in suit.aliases:
            alias_to_id[re.sub(r"[\s_-]", "", alias.casefold())] = cid

    outfit_sets: list[dict] = []
    services = getattr(plugin, "_services", None)
    resolver = getattr(services, "danbooru_resolver", None) if services else None
    if resolver and callable(getattr(resolver, "wardrobe_snapshot", None)):
        try:
            snap = resolver.wardrobe_snapshot() or {}
        except Exception:
            snap = {}
        for item in snap.get("outfits", []):
            if not isinstance(item, dict):
                continue
            owners = [str(t).strip() for t in (item.get("ownerTags") or item.get("sourceTags") or []) if str(t).strip()]
            owner_tag = owners[0] if owners else str(item.get("key") or "").strip()
            if not owner_tag:
                continue
            norm_owner = re.sub(r"[\s_-]", "", owner_tag.casefold())
            cid = alias_to_id.get(norm_owner, owner_tag)
            aliases = [str(a).strip() for a in (item.get("aliases") or []) if str(a).strip()]
            outfit_tags = [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()]
            appearance = [str(t).strip() for t in (item.get("appearanceTags") or []) if str(t).strip()]
            display = owner_tag.replace("_", " ").title() if "_" in owner_tag else owner_tag
            if cid not in by_id:
                color = _COLOR_PALETTE[len(by_id) % len(_COLOR_PALETTE)]
                register_char(cid, display, _short_label(display), color, ", ".join(appearance), tag_name=owner_tag)
            else:
                entry = by_id[cid]
                if not entry["identityTags"] and appearance:
                    entry["identityTags"] = ", ".join(appearance)
            label = aliases[0] if aliases else str(item.get("key") or "服装")
            by_id[cid]["outfits"].append({
                "id": str(item.get("key") or label),
                "label": label,
                "tags": ", ".join(outfit_tags),
                "negative": "",
                "builtinDate": False,
            })
        for item in snap.get("outfitSets", []):
            if not isinstance(item, dict):
                continue
            tag = str(item.get("tag") or "").strip()
            comps = [str(t).strip() for t in (item.get("componentTags") or []) if str(t).strip()]
            tags = [t for t in dict.fromkeys([tag, *comps]) if t]
            if not tags:
                continue
            label = str(item.get("alias") or tag).strip()
            outfit_sets.append({
                "id": str(item.get("profileKey") or tag),
                "label": label,
                "tags": ", ".join(tags),
            })

    return list(by_id.values()), outfit_sets


def dashboard_event():
    return SimpleNamespace(
        unified_msg_origin="webchat:FriendMessage:anima-studio",
        get_sender_id=lambda: "anima-studio", is_admin=lambda: True,
        get_platform_id=lambda: "webchat", get_session_id=lambda: "anima-studio",
        get_group_id=lambda: "", get_messages=lambda: [], message_obj=SimpleNamespace(),
    )


class SceneStudio:
    def __init__(self, plugin):
        self.plugin = plugin
        self.task = None
        self.job = {"state": "idle"}

    def _collect_dir(self) -> Path:
        configured = str((getattr(self.plugin, "config", None) or {}).get("studio_collect_dir") or "").strip()
        return Path(configured) if configured else DEFAULT_COLLECT_DIR

    async def options(self):
        entries = artist_preset_list(apply_config_preset(dict(self.plugin.config)))
        characters, outfit_sets = _build_character_catalog(self.plugin)
        return {
            "artists": [name for name, _ in entries],
            "characters": characters,
            "outfitSets": outfit_sets,
            "sizes": STUDIO_PRESET_SIZES,
            "maxPixels": MAX_STUDIO_PIXELS,
            "collectDir": str(self._collect_dir()),
        }

    def collect(self, data: dict) -> dict:
        if not isinstance(data, dict):
            raise ValueError("收藏数据格式无效。")
        tag_raw = str(data.get("tag") or "").strip()
        note_raw = str(data.get("note") or "").strip()
        command_raw = str(data.get("command") or "").strip()
        size_raw = str(data.get("size") or "").strip()
        artist_raw = str(data.get("artist") or "").strip()
        prompt_raw = str(data.get("prompt") or "").strip()
        seed_raw = str(data.get("seed") if data.get("seed") is not None else "").strip()
        manual = data.get("manual")
        actors = data.get("actors") if isinstance(data.get("actors"), list) else []

        source_path_raw = str(data.get("sourcePath") or "").strip()
        image_data_url = str(data.get("image") or "").strip()

        src_file: Path | None = None
        if source_path_raw:
            candidate = Path(source_path_raw)
            if candidate.is_file() and candidate.suffix.lower() in _ALLOWED_IMAGE_EXTS:
                src_file = candidate

        decoded_bytes: bytes | None = None
        ext = ""
        if src_file is not None:
            ext = src_file.suffix.lower()
            if ext == ".jpeg":
                ext = ".jpg"
        else:
            match = _DATA_IMAGE_RE.match(image_data_url)
            if not match:
                raise ValueError("缺少可保存的图片数据。")
            fmt = match.group(1).lower()
            ext = ".jpg" if fmt in ("jpeg", "jpg") else f".{fmt}"
            try:
                decoded_bytes = base64.b64decode(match.group(2), validate=True)
            except Exception as exc:
                raise ValueError("图片数据编码无效。") from exc
            if not decoded_bytes:
                raise ValueError("图片内容为空。")

        collect_dir = self._collect_dir()
        collect_dir.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        stamp = now.strftime("%Y%m%d_%H%M%S")
        safe_tag = _safe_filename_token(tag_raw, fallback="未分组")
        seed_token = _safe_filename_token(seed_raw, fallback=secrets.token_hex(3), max_len=16)
        filename = f"{stamp}_{safe_tag}_{seed_token}{ext}"
        dest = collect_dir / filename
        if dest.exists():
            filename = f"{stamp}_{safe_tag}_{seed_token}_{secrets.token_hex(2)}{ext}"
            dest = collect_dir / filename

        if src_file is not None:
            shutil.copy2(src_file, dest)
        else:
            dest.write_bytes(decoded_bytes or b"")

        record = {
            "time": now.strftime("%Y-%m-%d %H:%M:%S"),
            "file": filename,
            "path": str(dest),
            "tag": tag_raw or "未分组",
            "note": note_raw,
            "command": command_raw,
            "size": size_raw,
            "seed": seed_raw,
            "artist": artist_raw,
            "manual": manual,
            "prompt": prompt_raw,
            "actors": actors,
        }
        jsonl_path = collect_dir / "inbox.jsonl"
        with jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        md_path = collect_dir / "选图记录.md"
        if not md_path.exists():
            md_path.write_text(
                "# 取景台选图收件箱\n\n"
                "> 从 AstrBot 取景台「收藏到项目」一键送入的原图与直觉备注，供 Gemini 与作者直接看图接戏。\n\n",
                encoding="utf-8",
            )
        meta_bits = [bit for bit in (size_raw, f"seed {seed_raw}" if seed_raw else "", f"画师 {artist_raw}" if artist_raw else "") if bit]
        meta_line = " · ".join(meta_bits)
        md_lines = [
            f"## [{record['tag']}] {filename}（{record['time']}）",
            f"- 图片：[{filename}](./{filename})",
        ]
        if note_raw:
            md_lines.append(f"- 备注：{note_raw}")
        if meta_line:
            md_lines.append(f"- 参数：{meta_line}")
        if command_raw:
            md_lines.append(f"- 指令：`{command_raw}`")
        md_lines.append("")
        with md_path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(md_lines) + "\n")

        return {
            "ok": True,
            "file": filename,
            "path": str(dest),
            "index": str(md_path),
            "jsonl": str(jsonl_path),
            "dir": str(collect_dir),
            "tag": record["tag"],
        }

    async def status(self):
        return self.job

    async def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    def start(self, data):
        if self.task and not self.task.done():
            raise ValueError("上一张还在生成，请稍候。")
        raw_prompt = str(data.get("prompt") or "").strip()
        if not raw_prompt or len(raw_prompt) > 3000:
            raise ValueError("请用逐角色模式，描述限 3000 字。")
        cleaned_prompt, inline_size, size_err = parse_generation_size(
            raw_prompt, [tuple(map(int, s.split("x"))) for s in STUDIO_PRESET_SIZES]
        )
        if size_err:
            raise ValueError(size_err)
        if has_mode_conflict(cleaned_prompt):
            raise ValueError("-T/-t 与 -r/-R 不能同时使用，请只保留其中一种模式。")
        is_direct = has_direct_flag(cleaned_prompt)
        is_r = bool(_R_SWITCH_RE.search(cleaned_prompt))
        if not (is_direct or is_r):
            raise ValueError("请用逐角色模式（-T/-t 或 -r/-R），描述限 3000 字。")
        size_input = data.get("size")
        if not size_input and inline_size:
            w, h = _validate_studio_size(f"{inline_size[0]}x{inline_size[1]}")
        else:
            w, h = _validate_studio_size(size_input)
        size = f"{w}x{h}"
        seed = data.get("seed")
        if seed in ("", None):
            seed = secrets.randbelow(2**32)
        if not str(seed).isdigit() or not 0 <= int(seed) < 2**32:
            raise ValueError("种子应在 0 至 4294967295 之间。")
        actors = data.get("actors") if is_direct else None
        if actors is not None and not isinstance(actors, list):
            raise ValueError("角色列表格式无效。")
        event = dashboard_event()
        reason = blocked_prompt_message(cleaned_prompt, self.plugin.config) or self.plugin._reserve_generation_call(event)
        if reason:
            raise ValueError(reason)
        self.job = {"id": secrets.token_hex(8), "state": "running"}
        self.task = asyncio.create_task(self._run(event, cleaned_prompt, size, int(seed), actors))
        return self.job

    async def _run(self, event, prompt, size, seed, actors=None):
        host = self.plugin
        host._enter_generation_queue()
        try:
            w, h = map(int, size.split("x"))
            kwargs = {"width": w, "height": h, "steps": 28, "studio_seed": seed}
            if actors is not None:
                sig = inspect.signature(host._generation_task.generate_payload)
                accepts_actors = "studio_actors" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                )
                if not accepts_actors:
                    self.job = {
                        **self.job,
                        "state": "error",
                        "message": "插件后端尚未重载最新代码，请在 AstrBot 中重启或完整重载 Anima 插件。",
                    }
                    return
                kwargs["studio_actors"] = actors
            result = await host._generation_task.generate_payload(event, prompt, **kwargs)
            if not result.get("ok") or not result.get("outputs"):
                err = result.get("error")
                message = {
                    "scene_mode_conflict": "-T/-t 与 -r/-R 不能同时使用，请只保留其中一种模式。",
                    "scene_direct_syntax": "直出指令不完整或位置重复，请检查人物、坐标和专属描述。",
                    "studio_requires_nai_txt2img": "请使用 NAI V5 纯文生图工作流，不接参考图。",
                    "scene_position_ambiguous": "站位人物未能唯一匹配，请检查是否重复出场。",
                    "scene_position_invalid": "位置格式无效，请移除描述里重复的坐标。",
                    "studio_opus_limits": "工作流超出单图免费规格，已停止。",
                    "not_permitted": "请核对插件中 anima-studio 的生图权限。",
                }.get(err, f"生成未完成（{err or 'unknown'}），请检查插件最近任务及 ComfyUI 状态。")
                self.job = {**self.job, "state": "error", "message": message}
                return
            path = Path(result["outputs"][0])
            mime = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}[path.suffix.lower()]
            image = await asyncio.to_thread(path.read_bytes)
            self.job = {
                **self.job, "state": "done", "seed": result.get("seed", seed),
                "outputPath": str(path),
                "image": f"data:image/{mime};base64," + base64.b64encode(image).decode("ascii"),
            }
        except Exception as exc:
            logging.getLogger(__name__).exception("Studio job failed (%s)", type(exc).__name__)
            self.job = {**self.job, "state": "error", "message": f"生成中断（{type(exc).__name__}: {exc}），请查看插件日志。"}
        finally:
            host._leave_generation_queue()
