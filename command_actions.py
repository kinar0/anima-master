from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

try:
    from .artist_session_settings import artist_session_key
    from .agent_tools.comfyui_sizes import allowed_sizes
    from .command_catalog import COMMAND_ENTRIES
    from .command_router import (
        DEFAULT_GENERATION_SIZES,
        help_text,
        parse_generation_size,
    )
    from .config_defaults import persist_flat_config_key
    from .deployment_diagnostics import compact_status_text, diagnostic_text
    from .generation_task import split_manual_prompt_suffix
    from .nai_character_mode import resolve_nai_canvas, strip_nai_character_switch
    from .nai_text import split_nai_text_tail
    from .prompt_block_rules import blocked_prompt_message
    from .prompt_presets import (
        active_artist_preset_name,
        apply_config_preset,
        artist_presets,
        extract_artist_preset_switch,
        fixed_character_tags,
        merge_tag_text,
        strip_raw_prefix,
    )
except ImportError:  # pragma: no cover - fallback for direct script-style imports.
    from artist_session_settings import artist_session_key
    from agent_tools.comfyui_sizes import allowed_sizes
    from command_catalog import COMMAND_ENTRIES
    from command_router import (
        DEFAULT_GENERATION_SIZES,
        help_text,
        parse_generation_size,
    )
    from config_defaults import persist_flat_config_key
    from deployment_diagnostics import compact_status_text, diagnostic_text
    from generation_task import split_manual_prompt_suffix
    from nai_character_mode import resolve_nai_canvas, strip_nai_character_switch
    from nai_text import split_nai_text_tail
    from prompt_block_rules import blocked_prompt_message
    from prompt_presets import (
        active_artist_preset_name,
        apply_config_preset,
        artist_presets,
        extract_artist_preset_switch,
        fixed_character_tags,
        merge_tag_text,
        strip_raw_prefix,
    )


SCHEMA_PATH = Path(__file__).with_name("_conf_schema.json")


class CommandActionHandler:
    """Dispatch chat commands to Anima plugin actions."""

    def __init__(
        self,
        *,
        config: dict[str, Any],
        task_recorder: Any,
        reference_context: Any,
        is_allowed: Callable[[Any], bool],
        run_tool: Callable[[list[str]], Any],
        ensure_ready: Callable[[Any], Any],
        send_payload: Callable[[Any, dict[str, Any]], Any],
        generate: Callable[..., Any],
        event_image_input: Callable[[Any], Any],
        build_prompt: Callable[..., Any],
        format_spell_payload: Callable[[dict[str, Any]], str],
        get_bool: Callable[[str, bool], bool],
        shorten: Callable[[str, int], str],
        config_store: Any = None,
        image_input_summary: Callable[[], dict[str, Any]] | None = None,
        generation_usage_text: Callable[[Any], str] | None = None,
    ):
        """Store dependencies for command-side action handling.

        Args:
            config: Plugin configuration dict.
            task_recorder: Task recorder used for debug status output.
            reference_context: Reference-context builder for spell/reverse.
            is_allowed: Permission checker.
            run_tool: Main ComfyUI helper runner.
            ensure_ready: ComfyUI readiness checker.
            send_payload: Chat payload sender.
            generate: Text-to-image generator.
            event_image_input: Image input resolver.
            image_input_summary: Latest image input summary callback.
            generation_usage_text: Daily usage query callback without generation.
            build_prompt: Prompt builder for img2img.
            format_spell_payload: Spell payload formatter.
            get_bool: Config boolean accessor.
            shorten: Text-shortening helper.
        """
        self.config = config
        self._config_store = config_store
        self._task_recorder = task_recorder
        self._reference_context = reference_context
        self._is_allowed = is_allowed
        self._run_tool = run_tool
        self._ensure_ready = ensure_ready
        self._send_payload = send_payload
        self._generate = generate
        self._event_image_input = event_image_input
        self._image_input_summary = image_input_summary or (lambda: {})
        self._build_prompt = build_prompt
        self._format_spell_payload = format_spell_payload
        self._bool = get_bool
        self._shorten = shorten
        self.artist_session_settings = None
        self.show_artist_gallery = None
        self.generate_artist_samples = None
        self._generation_usage_text = generation_usage_text

    def generation_modes(self) -> dict[str, Any]:
        """Report configured prompt modes without contacting ComfyUI or NAI."""
        optimize = self._bool("prompt_optimize_enabled", True)
        config = apply_config_preset(dict(self.config))
        canvas = resolve_nai_canvas(config, (1024, 1024))
        model = str(canvas.get("model") or "")
        limit = int(canvas.get("character_limit") or 0) if model else 0
        if not optimize:
            reason = "提示词优化已关闭，NAI -r 需要开启提示词优化。"
        elif not bool(config.get("custom_workflow_enabled", False)):
            reason = "当前未启用包含 NovelAIGenerator 的 NAI 自定义工作流。"
        elif not model:
            reason = "当前工作流未能读取唯一有效的 NovelAIGenerator 及其模型。"
        elif not limit:
            reason = "当前 NAI 模型不支持 -r；需要 V4、V4.5 或 V5。"
        else:
            reason = "当前配置支持 NAI -r；此信息不检查服务在线状态或账户额度。"
        return {
            "prompt_optimize_enabled": optimize,
            "nai_r_available": bool(optimize and model and limit),
            "nai_r_reason": reason,
            "nai_model": model,
            "nai_character_limit": limit,
        }

    def _prepare_generation_request(
        self,
        prompt: str,
        *,
        width: int | None = None,
        height: int | None = None,
        protect_manual_suffix: bool = False,
    ) -> tuple[str, tuple[int, int] | None, str | None]:
        """Share artist and size parsing with the ordinary chat entry point."""
        if not prompt:
            return "", None, "请在后面写完整 prompt 或 tags。"
        if (width is None) != (height is None):
            return prompt, None, "宽和高必须同时提供，或同时省略。"
        if width is not None and (
            type(width) is not int or type(height) is not int
        ):
            return prompt, None, "宽和高必须是整数，不能使用小数或布尔值。"
        source = str(prompt).strip()
        parse_source, preserved_tail = source, ""
        if protect_manual_suffix:
            visual, _ = split_nai_text_tail(source)
            parse_source, _ = split_manual_prompt_suffix(visual)
            # Keep manual tags and native text byte-for-byte beyond the part
            # that the ordinary size parser may consume.
            preserved_tail = source[len(parse_source):]
        _, _, preset_error = extract_artist_preset_switch(
            parse_source, apply_config_preset(dict(self.config))
        )
        if preset_error:
            return source, None, preset_error
        sizes = allowed_sizes(self.config, DEFAULT_GENERATION_SIZES)
        cleaned, described_size, size_error = parse_generation_size(parse_source, sizes)
        if size_error:
            return source, None, size_error
        if not cleaned:
            return source, None, "请在尺寸后面写完整 prompt 或 tags。"
        explicit_size = None
        if width is not None and height is not None:
            _, explicit_size, size_error = parse_generation_size(
                f"{width}x{height} request", sizes
            )
            if size_error or explicit_size is None:
                return source, None, size_error or "指定的宽高不可用。"
            if described_size is not None and described_size != explicit_size:
                return source, None, "宽高参数与描述中的尺寸冲突，请只保留一个尺寸或使用相同尺寸。"
        return cleaned + preserved_tail, explicit_size or described_size, None

    async def generate_optimized(
        self,
        event: Any,
        prompt: str,
        width: int | None = None,
        height: int | None = None,
        nai_r: bool = False,
    ) -> str:
        """Run a natural-language tool request through the ordinary prompt pipeline."""
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        if type(nai_r) is not bool:
            return "nai_r 必须是布尔值 true 或 false。"
        if not self._bool("prompt_optimize_enabled", True):
            return "提示词优化已关闭；自然语言优化工具需要先开启提示词优化。"
        prepared, size, error = self._prepare_generation_request(
            prompt, width=width, height=height, protect_manual_suffix=True
        )
        if error:
            return error
        main_prompt, _ = split_manual_prompt_suffix(prepared)
        visual, _ = split_nai_text_tail(main_prompt)
        embedded_r, without_r = strip_nai_character_switch(visual)
        _, without_controls, _ = extract_artist_preset_switch(
            without_r, apply_config_preset(dict(self.config))
        )
        if strip_raw_prefix(without_controls)[0]:
            return "自然语言优化工具不能使用 raw/原样/无优化模式；请移除原样前缀。"
        if nai_r or embedded_r:
            modes = self.generation_modes()
            if not modes["nai_r_available"]:
                return f"NAI -r 不可用：{modes['nai_r_reason']} 不会自动降级生成。"
            if not embedded_r:
                prepared = f"-r {prepared}"
        return await self._generate(
            event,
            prepared,
            width=size[0] if size else None,
            height=size[1] if size else None,
        )

    def _active_artist(self, event: Any = None) -> str:
        settings = self.artist_session_settings
        session = artist_session_key(event)
        selected = settings.get(session) if settings and session else None
        if selected is None:
            return active_artist_preset_name(self.config)
        return selected if selected in artist_presets(self.config) else ""

    def _select_artist(self, event: Any, name: str) -> None:
        settings = self.artist_session_settings
        session = artist_session_key(event)
        if settings and session:
            settings.set(session, name)
        else:
            self._persist_config_key("active_artist_preset", name)

    def action_names(self) -> set[str]:
        """Return all command actions understood by this handler."""
        return {entry.action for entry in COMMAND_ENTRIES}

    def _persist_config_key(self, key: str, value: Any) -> None:
        self.config[key] = value
        if isinstance(self._config_store, dict):
            persist_flat_config_key(self._config_store, SCHEMA_PATH, key, value)
        save_config = getattr(self._config_store, "save_config", None)
        if callable(save_config):
            save_config()

    def _parse_name_tags(self, text: str) -> tuple[str, str] | None:
        raw = str(text or "")
        candidates: list[tuple[int, str]] = []
        for separator in ("=", "＝", "：", ":"):
            index = raw.find(separator)
            if index >= 0:
                candidates.append((index, separator))
        for index, separator in sorted(candidates):
            name = raw[:index].strip()
            tags = raw[index + len(separator) :]
            if not self._is_name_tags_separator(name, tags):
                continue
            if name and tags:
                return name, tags
        return None

    def _is_name_tags_separator(self, name: str, tags: str) -> bool:
        if not name or not tags:
            return False
        if "," in name or "\n" in name:
            return False
        if re.search(r"[@()[\]{}]", name):
            return False
        lowered = name.strip().lower()
        if lowered in {"artist", "tag", "tags", "prompt", "positive", "negative"}:
            return False
        return True

    def _save_artist_preset(self, name: str, tags: str, event: Any = None) -> str:
        presets = artist_presets(self.config)
        presets[name] = tags
        self._persist_artist_presets(presets)
        self._select_artist(event, name)
        return f"已保存并启用画师组“{name}”：\n" + self._shorten(tags, 800)

    def create_artist_preset(self, prompt: str, event: Any = None) -> str:
        parsed = self._parse_name_tags(prompt)
        if not parsed:
            return "请使用“名称=tags”的格式。例：/anm 创建画师组 千代风格=@artist_a, @artist_b,"
        name, tags = parsed
        return self._save_artist_preset(name, tags, event)

    def _persist_artist_presets(
        self, presets: dict[str, str], active: str | None = None
    ) -> None:
        lines = [f"{name}={tags}" for name, tags in presets.items()]
        self._persist_config_key("artist_presets", lines)
        if active is not None:
            self._persist_config_key("active_artist_preset", active)

    def set_artist_tags(self, prompt: str, event: Any = None) -> str:
        parsed = self._parse_name_tags(prompt)
        if parsed:
            name, tags = parsed
            return self._save_artist_preset(name, tags, event)

        tags = str(prompt or "")
        if not tags.strip():
            return "请写画师 tags，或使用“名称=tags”。例：/anm 创建画师组 千代=@artist_a, @artist_b,"
        self._persist_config_key("default_artist_tags", tags)
        self._select_artist(event, "")
        return "已设置默认画师 tags，并切回默认画师 tags：\n" + self._shorten(tags, 800)

    def append_artist_tags(self, prompt: str, event: Any = None) -> str:
        parsed = self._parse_name_tags(prompt)
        if parsed:
            name, tags = parsed
            presets = artist_presets(self.config)
            merged = merge_tag_text(presets.get(name), tags)
            presets[name] = merged
            self._persist_artist_presets(presets)
            self._select_artist(event, name)
            return f"已追加并启用画师组“{name}”：\n" + self._shorten(merged, 800)

        addition = str(prompt or "")
        if not addition.strip():
            return "请写要追加的画师 tags，或使用“名称=tags”。例：/anm 追加画师组 千代=@artist_a,"
        active = self._active_artist(event)
        if active:
            presets = artist_presets(self.config)
            merged = merge_tag_text(presets.get(active), addition)
            presets[active] = merged
            self._persist_artist_presets(presets)
            return f"已追加当前画师组“{active}”：\n" + self._shorten(merged, 800)
        merged = merge_tag_text(self.config.get("default_artist_tags"), addition)
        self._persist_config_key("default_artist_tags", merged)
        return "已追加默认画师 tags：\n" + self._shorten(merged, 800)

    def use_artist_preset(self, prompt: str, event: Any = None) -> str:
        name = str(prompt or "").strip()
        if not name:
            return "请写要启用的画师组名称。例：/anm 切换画师组 千代"
        if name in {"默认", "默认画师", "默认画师组", "default"}:
            self._select_artist(event, "")
            return "已切回默认画师 tags。"
        presets = artist_presets(self.config)
        if name not in presets:
            return f"没有找到画师组“{name}”。可用画师组：{', '.join(presets) if presets else '无'}"
        self._select_artist(event, name)
        return f"已启用画师组“{name}”：\n" + self._shorten(presets[name], 800)

    def list_artist_presets(self, event: Any = None) -> str:
        presets = artist_presets(self.config)
        active = self._active_artist(event)
        default_tags = str(self.config.get("default_artist_tags") or "").strip()
        lines = ["画师组："]
        lines.append(
            f"- 默认画师 tags：{'已配置' if default_tags else '未配置'}{'（当前）' if not active else ''}"
        )
        if not presets:
            lines.append("- 已保存的画师组：无")
        else:
            for name in presets:
                marker = "（当前）" if name == active else ""
                lines.append(f"- {name}{marker}")
        lines.extend(
            [
                "",
                "用法：",
                "/anm 创建画师组 名称=@artist_a, @artist_b,",
                "/anm 切换画师组 名称",
                "/anm 删除画师组 名称",
            ]
        )
        return "\n".join(lines)

    def delete_artist_preset(self, prompt: str, event: Any = None) -> str:
        name = str(prompt or "").strip()
        if not name:
            return "请写要删除的画师组名称。例：/anm 删除画师组 千代"
        presets = artist_presets(self.config)
        if name not in presets:
            return f"没有找到画师组“{name}”。"
        presets.pop(name, None)
        negatives = artist_presets(
            {"artist_presets": self.config.get("artist_negative_prompts")}
        )
        active = self._active_artist(event)
        global_active = active_artist_preset_name(self.config)
        self._persist_artist_presets(
            presets, active="" if global_active == name else global_active
        )
        if name in negatives:
            negatives.pop(name, None)
            self._persist_config_key(
                "artist_negative_prompts",
                [f"{key}={value}" for key, value in negatives.items()],
            )
        try:
            from .artist_cfg import cfg_overrides
        except ImportError:
            from artist_cfg import cfg_overrides
        scales = cfg_overrides(self.config)
        if name in scales:
            scales.pop(name)
            self._persist_config_key(
                "artist_cfg_scales", [f"{key}={value:g}" for key, value in scales.items()]
            )
        try:
            from .artist_cfg import sampling_overrides
        except ImportError:
            from artist_cfg import sampling_overrides
        for field in ("sampler", "scheduler"):
            values = sampling_overrides(self.config, field)
            if name in values:
                values.pop(name)
                self._persist_config_key(f"artist_{field}s", [f"{key}={value}" for key, value in values.items()])
        if self.artist_session_settings:
            self.artist_session_settings.remove_preset(name)
        return f"已删除画师组“{name}”。" + (
            " 当前已切回默认画师 tags。" if active == name else ""
        )

    def add_fixed_character(self, prompt: str) -> str:
        parsed = self._parse_name_tags(prompt)
        if not parsed:
            return (
                "请使用“名称=tags”的格式。例：/anm 添加角色 狐莉=1girl, solo, fox girl,"
            )
        name, tags = parsed
        characters = fixed_character_tags(self.config)
        characters[name] = tags
        lines = [
            f"{character_name}={character_tags}"
            for character_name, character_tags in characters.items()
        ]
        self._persist_config_key("fixed_characters", lines)
        return f"已保存角色“{name}”：\n" + self._shorten(tags, 1000)

    def status_text(self, payload: dict[str, Any]) -> str:
        """Render a chat-visible ComfyUI status response.

        Args:
            payload: Status payload returned by the ComfyUI helper.

        Returns:
            Human-readable status text.
        """
        return compact_status_text(payload)

    def diagnose_text(self, payload: dict[str, Any]) -> str:
        """Render a deployment-focused diagnostic response.

        Args:
            payload: Status payload returned by the ComfyUI helper.

        Returns:
            Human-readable diagnostic text.
        """
        return diagnostic_text(
            payload,
            self.config,
            self._task_recorder.read(),
            self._image_input_summary(),
        )

    async def edit(self, event: Any, prompt: str) -> str:
        if not self._bool("img2img_enabled", False):
            return "图生图/改图功能已关闭。当前先保留文生图、法术解析和图片反推主线。"
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        prompt = str(prompt or "").strip()
        if not prompt:
            return "请在后面写改图提示词。"
        blocked_message = blocked_prompt_message(prompt, self.config)
        if blocked_message:
            return blocked_message
        ready = await self._ensure_ready(event)
        if not ready.get("ok"):
            return await self._send_payload(event, ready)
        image_input = await self._event_image_input(event)
        if not image_input:
            return "改图失败：请在本次消息中附图，或引用一条包含图片的消息。"
        if self._bool("prompt_optimize_img2img_enabled", False):
            prompt = await self._build_prompt(event, prompt, mode="img2img")
            if not prompt:
                return "模型拒绝了生成"
        payload = await self._run_tool(
            ["edit", "--prompt", prompt, "--input", image_input]
        )
        return await self._send_payload(event, payload)

    async def spell(self, event: Any) -> str:
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        payload = await self._reference_context.image_spell_payload(event)
        return self._format_spell_payload(payload)

    async def reverse(self, event: Any) -> str:
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        image_input = await self._event_image_input(event)
        if not image_input:
            return "图片反推失败：未能取得图片。请在本次消息中附图，或引用一条包含图片的消息；若已附图，请检查平台图片下载日志。"
        tags = await self._reference_context.reverse_image_tags(event, image_input)
        if not tags.strip():
            summary = self._reference_context.last_reverse_summary
            error = summary.get("error")
            settings_hint = "可在插件配置「自然语言优化 → 图片反推模型」指定支持识图的 provider ID。"
            if error == "no_image_provider":
                return "图片反推失败：未找到可用模型。" + settings_hint
            provider = summary.get("provider_id") or "未知"
            if error == "empty_image_response":
                return f"图片反推失败：模型 {provider} 返回空内容。请检查模型输出预算与服务状态。" + settings_hint
            error_type = summary.get("error_type") or "未知错误"
            return f"图片反推失败：模型 {provider} 调用异常（{error_type}）。请检查模型识图能力、认证及连接状态。" + settings_hint
        return "图片反推 tags：\n" + self._shorten(tags, 2200)

    async def upscale(self, event: Any) -> str:
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        ready = await self._ensure_ready(event)
        if not ready.get("ok"):
            return await self._send_payload(event, ready)
        image_input = await self._event_image_input(event)
        if not image_input:
            return "放大失败：请在本次消息中附图，或引用一条包含图片的消息。"
        payload = await self._run_tool(["upscale", "--input", image_input])
        return await self._send_payload(event, payload)

    async def remove_bg(self, event: Any) -> str:
        return "去背景功能暂未开放。当前先保留文生图、法术解析和图片反推主线。"

    async def handle_action(self, event: Any, action: str, prompt: str) -> str | None:
        """Handle one parsed command action.

        Args:
            event: AstrBot message event.
            action: Parsed action key from `command_router`.
            prompt: Prompt text after the action keyword.

        Returns:
            Optional message to send back. Generation returns None because it
            sends image results directly.
        """
        if not self._is_allowed(event):
            return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
        if action == "help":
            return help_text(self._bool("img2img_enabled", False))
        if action == "generation_stats":
            if self._generation_usage_text is None:
                return "生图统计暂不可用。"
            return self._generation_usage_text(event)
        if action == "status":
            return self.status_text(await self._run_tool(["status"]))
        if action == "diagnose":
            return self.diagnose_text(await self._run_tool(["status"]))
        if action == "debug_status":
            return self._task_recorder.debug_status_text(
                dict(self.config, active_artist_preset=self._active_artist(event))
            )
        if action == "set_artist_tags":
            return self.set_artist_tags(prompt, event)
        if action == "create_artist_preset":
            return self.create_artist_preset(prompt, event)
        if action == "append_artist_tags":
            return self.append_artist_tags(prompt, event)
        if action == "use_artist_preset":
            return self.use_artist_preset(prompt, event)
        if action == "list_artist_presets":
            if self.show_artist_gallery is not None:
                return await self.show_artist_gallery(event, self._active_artist(event))
            return self.list_artist_presets(event)
        if action == "generate_artist_samples":
            if self.generate_artist_samples is None:
                return "画师组示例图功能暂不可用。"
            return await self.generate_artist_samples(event, str(prompt or "").strip())
        if action == "delete_artist_preset":
            return self.delete_artist_preset(prompt, event)
        if action == "add_fixed_character":
            return self.add_fixed_character(prompt)
        if action in {"generate", "nairef"}:
            prompt, size, size_error = self._prepare_generation_request(prompt)
            if size_error:
                return size_error
            reference_kwargs = {}
            if action == "nairef":
                if not self._is_allowed(event):
                    return "ComfyUI 助手已关闭，或当前用户没有使用权限。"
                blocked_message = blocked_prompt_message(prompt, self.config)
                if blocked_message:
                    return blocked_message
                image_input = await self._event_image_input(event)
                if not image_input:
                    return "角色参考失败：请在本次消息中附图，或引用一条包含图片的消息。"
                reference_kwargs["nai_reference_image"] = image_input
            await self._generate(
                event,
                prompt,
                width=size[0] if size else None,
                height=size[1] if size else None,
                **reference_kwargs,
            )
            return None
        if action == "multi_person":
            if not prompt:
                return (
                    "“/anm 多人”是不常用兼容入口；现在请优先直接使用 "
                    "/anm <多个角色的描述>。如仍使用此入口，请描述至少两个人物。"
                )
            sizes = allowed_sizes(self.config, DEFAULT_GENERATION_SIZES)
            _, _, preset_error = extract_artist_preset_switch(
                prompt, apply_config_preset(dict(self.config))
            )
            if preset_error:
                return preset_error
            prompt, size, size_error = parse_generation_size(prompt, sizes)
            if size_error:
                return size_error
            if not prompt:
                return "请在尺寸后面描述至少两个人物。"
            size_explicit = size is not None
            if size is None and sizes:
                prompt_lower = prompt.lower()
                three_or_more = bool(
                    re.search(
                        r"(?:三|四|3|4)\s*(?:人|个|名|girls?|boys?|people)|"
                        r"\b(?:3|4)(?:girls?|boys?|people)\b",
                        prompt_lower,
                    )
                )
                vertically_stacked = any(
                    marker in prompt_lower
                    for marker in (
                        "骑在肩",
                        "骑肩",
                        "肩膀上",
                        "背着",
                        "抱起",
                        "扑倒",
                        "压在",
                        "上下叠",
                        "on the shoulders",
                        "piggyback",
                        "carrying",
                        "on top of",
                        "stacked",
                    )
                )
                physical_contact = any(
                    marker in prompt_lower
                    for marker in (
                        "牵手",
                        "拥抱",
                        "接吻",
                        "搂着",
                        "抱着",
                        "挽着",
                        "holding hands",
                        "hugging",
                        "embracing",
                        "kissing",
                        "arm around",
                    )
                )
                target = (
                    (1216, 832)
                    if three_or_more
                    else (1024, 1536)
                    if vertically_stacked
                    else (1024, 1024)
                    if physical_contact
                    else (1152, 896)
                )
                size = min(
                    sizes,
                    key=lambda candidate: (
                        abs((candidate[0] / candidate[1]) - (target[0] / target[1])),
                        abs(candidate[0] * candidate[1] - target[0] * target[1]),
                    ),
                )
            await self._generate(
                event,
                prompt,
                width=size[0] if size else None,
                height=size[1] if size else None,
                multi_person=True,
                size_explicit=size_explicit,
            )
            return None
        if action == "edit":
            if not prompt:
                return "请在后面写改图 prompt。"
            return await self.edit(event, prompt)
        if action == "disabled_upscale":
            return "放大功能已关闭。"
        if action == "disabled_remove_bg":
            return await self.remove_bg(event)
        if action == "spell":
            return await self.spell(event)
        if action == "reverse":
            return await self.reverse(event)
        return "未知 Anima 指令。"
