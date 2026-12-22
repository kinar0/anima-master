from __future__ import annotations

from collections.abc import Callable
from typing import Any


class LLMToolBridge:
    """Bridge AstrBot LLM tool methods to Anima plugin services."""

    def __init__(
        self,
        *,
        run_tool: Callable[[list[str]], Any],
        generate: Callable[..., Any],
        edit: Callable[[Any, str], Any],
        remove_bg: Callable[[Any], Any],
        spell: Callable[[Any], Any],
        reverse: Callable[[Any], Any],
        generate_optimized: Callable[..., Any] | None = None,
        generation_modes: Callable[[], dict[str, Any]] | None = None,
    ):
        """Store callbacks used by decorated LLM tool entry points.

        Args:
            run_tool: Main ComfyUI helper runner.
            generate: Text-to-image generation callback.
            generate_optimized: Natural-language generation through chat command parsing.
            generation_modes: Current configured optimization and NAI capabilities.
            edit: Image edit callback.
            remove_bg: Background removal callback.
            spell: Embedded generation metadata extraction callback.
            reverse: Vision-based prompt reverse callback.
        """
        self._run_tool = run_tool
        self._generate = generate
        self._edit = edit
        self._remove_bg = remove_bg
        self._spell = spell
        self._reverse = reverse
        self._generate_optimized = generate_optimized
        self._generation_modes = generation_modes

    def capability_names(self) -> set[str]:
        """Return the stable capability names implemented by this bridge."""
        return {
            "status",
            "generate",
            "generate_optimized",
            "edit",
            "upscale",
            "remove_bg",
            "spell",
            "reverse",
        }

    async def status(self, event: Any) -> str:
        """Return a compact status string for LLM tool use.

        Args:
            event: AstrBot message event.

        Returns:
            Compact English status text for the model.
        """
        payload = await self._run_tool(["status"])
        modes_text = self._generation_modes_text()
        if not payload.get("ok"):
            return f"ComfyUI 状态检查失败：{payload.get('error')}{modes_text}"
        return (
            "ComfyUI 状态："
            f"地址={payload.get('base_url')}，"
            f"工作流={payload.get('workflow')}，"
            f"比例快捷尺寸候选={payload.get('allowed_sizes')}，"
            "明确尺寸规则=宽高均为512-1756且为4的倍数；非白名单用户最多1024×1024像素，"
            f"版本={payload.get('comfyui_version')}，"
            f"GPU={payload.get('gpu')}，"
            f"可用显存={payload.get('vram_free_mb')}，"
            f"UNET 可用={payload.get('unet_available')}，"
            f"CLIP 可用={payload.get('clip_available')}，"
            f"VAE 可用={payload.get('vae_available')}"
            f"{modes_text}"
        )

    def _generation_modes_text(self) -> str:
        if self._generation_modes is None:
            return ""
        modes = self._generation_modes()
        return (
            "\n自然语言生图工具=comfyui_generate_optimized，"
            f"提示词优化已开启={modes.get('prompt_optimize_enabled', False)}，"
            f"NAI -r 配置可用={modes.get('nai_r_available', False)}，"
            f"说明={modes.get('nai_r_reason', '')}。"
            "配置可用不代表 API 当前在线或有可用额度。"
            "指定宽高时建议总像素不超过1024×1024；"
            "常用1024×1024、832×1216或1216×832。"
        )

    async def generate_optimized(
        self,
        event: Any,
        prompt: str,
        width: int | None = None,
        height: int | None = None,
        nai_r: bool = False,
    ) -> str:
        """Run the human natural-language optimization entry for a chat model."""
        if self._generate_optimized is None:
            return "自然语言优化生图入口尚未初始化，请重载插件。"
        return await self._generate_optimized(
            event, prompt, width=width, height=height, nai_r=nai_r
        )

    async def generate(
        self,
        event: Any,
        prompt: str,
        width: int | None = None,
        height: int | None = None,
        steps: int | None = None,
        cfg: float | None = None,
        negative_prompt: str | None = None,
    ) -> str:
        """Generate an image via the plugin generation flow.

        Args:
            event: AstrBot message event.
            prompt: Prompt or tags to generate from.
            width: Optional width override.
            height: Optional height override.
            steps: Optional steps override.
            cfg: Optional CFG override.
            negative_prompt: Optional negative prompt override.

        Returns:
            Generation result summary.
        """
        return await self._generate(
            event,
            prompt,
            width=width,
            height=height,
            steps=steps,
            cfg=cfg,
            negative_prompt=negative_prompt,
        )

    async def edit(self, event: Any, prompt: str) -> str:
        """Edit the most recent or quoted image.

        Args:
            event: AstrBot message event.
            prompt: Edit prompt.

        Returns:
            Edit result summary.
        """
        return await self._edit(event, prompt)

    async def remove_bg(self, event: Any) -> str:
        """Remove image background when the feature is enabled.

        Args:
            event: AstrBot message event.

        Returns:
            Background removal result summary.
        """
        return await self._remove_bg(event)

    async def extract_prompt(self, event: Any) -> str:
        """Extract embedded generation prompt metadata.

        Args:
            event: AstrBot message event.

        Returns:
            Extracted prompt information.
        """
        return await self._spell(event)

    async def reverse_prompt(self, event: Any) -> str:
        """Reverse-engineer prompt tags from the most recent or quoted image.

        Args:
            event: AstrBot message event.

        Returns:
            Reverse prompt tags or an error summary.
        """
        return await self._reverse(event)
