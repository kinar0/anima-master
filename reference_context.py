from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

from astrbot.api.event import AstrMessageEvent

try:
    from .llm_diagnostics import LLMDiagnostics
    from .provider_selection import image_provider_id
except ImportError:
    from llm_diagnostics import LLMDiagnostics
    from provider_selection import image_provider_id


class ReferenceContextBuilder:
    """Build prompt-ready context from a referenced image."""

    def __init__(
        self,
        *,
        context: Any,
        run_prompt_tool: Callable[[list[str]], Awaitable[dict[str, Any]]],
        event_image_input: Callable[[AstrMessageEvent], Awaitable[str | None]],
        logger: Any,
        get_int: Callable[[str, int], int],
        shorten: Callable[[str, int], str],
        get_bool: Callable[[str, bool], bool] | None = None,
        get_str: Callable[[str, str], str] | None = None,
    ):
        """Create a reference context builder.

        Args:
            context: AstrBot plugin context, used for LLM calls.
            run_prompt_tool: Async runner for image prompt helper commands.
            event_image_input: Async resolver for the current or quoted image.
            logger: Logger-like object used for diagnostics.
            get_int: Config integer getter.
            shorten: Function used to shorten long debug strings.
            get_bool: Optional plugin debug-switch getter.
        """
        self._context = context
        self._run_prompt_tool = run_prompt_tool
        self._event_image_input = event_image_input
        self._logger = logger
        self._get_int = get_int
        self._shorten = shorten
        self._get_str = get_str or (lambda _key, default: default)
        self._llm_diagnostics = LLMDiagnostics(logger, get_bool or (lambda _key, default: default))
        self._last_summary: ContextVar[dict[str, Any]] = ContextVar(
            f"anima_reference_summary_{id(self)}",
            default={},
        )
        self._reverse_summary: ContextVar[dict[str, Any]] = ContextVar(
            f"anima_reverse_summary_{id(self)}", default={},
        )

    @property
    def last_reverse_summary(self) -> dict[str, Any]:
        """Non-secret result of the current request's vision call."""
        return dict(self._reverse_summary.get())

    @property
    def last_summary(self) -> dict[str, Any]:
        """Return the reference summary scoped to the current async request."""
        return self._last_summary.get()

    @last_summary.setter
    def last_summary(self, value: dict[str, Any]) -> None:
        """Store a reference summary for the current async request.

        Args:
            value: Non-secret reference-context summary.
        """
        self._last_summary.set(dict(value))

    async def _image_caption_provider_id(self, event: AstrMessageEvent) -> str:
        configured = self._get_str("reverse_provider_id", "").strip()
        if configured:
            return configured
        return await image_provider_id(self._context, event)

    async def image_spell_payload(
        self,
        event: AstrMessageEvent,
        image_input: str | None = None,
    ) -> dict[str, Any]:
        """Inspect embedded generation metadata from an image.

        Args:
            event: Current AstrBot message event.
            image_input: Optional already-resolved local image path.

        Returns:
            Prompt helper payload.
        """
        image_input = image_input or await self._event_image_input(event)
        if not image_input:
            return {"ok": False, "error": "image_not_found"}
        args = ["inspect"]
        args.extend(["--input", image_input])
        return await self._run_prompt_tool(args)

    async def reverse_image_tags(
        self,
        event: AstrMessageEvent,
        image_input: str | None = None,
    ) -> str:
        """Reverse-engineer danbooru tags from an image with a vision model.

        Args:
            event: Current AstrBot message event.
            image_input: Optional already-resolved local image path.

        Returns:
            English danbooru tags, or an empty string when unavailable.
        """
        self._reverse_summary.set({"error": "", "provider_id": ""})
        image_input = image_input or await self._event_image_input(event)
        if not image_input:
            self._reverse_summary.set({"error": "image_not_found", "provider_id": ""})
            return ""
        provider_id = await self._image_caption_provider_id(event)
        summary = {"error": "", "provider_id": provider_id}
        self._reverse_summary.set(summary)
        if not provider_id:
            self._reverse_summary.set({**summary, "error": "no_image_provider"})
            return ""
        prompt = (
            "请反推这张二次元图片的生图提示词。"
            "输出英文 danbooru tags，用英文逗号分隔；不要解释，不要 Markdown。"
            "优先描述主体、角色外观、服饰、动作、神态、构图、背景、画风和质量观感。"
            "不要臆造网页出处，不要输出中文。"
        )
        try:
            self._llm_diagnostics.start_run()
            response = await self._llm_diagnostics.generate(
                self._context, stage="image_reverse",
                chat_provider_id=provider_id,
                prompt=prompt,
                image_urls=[image_input],
                max_tokens=self._get_int("prompt_builder_max_tokens", 700),
            )
            tags = str(getattr(response, "completion_text", "") or "").strip()
            if not tags:
                self._reverse_summary.set({**summary, "error": "empty_image_response"})
            return tags
        except Exception as exc:
            self._reverse_summary.set({
                **summary, "error": "image_provider_failed", "error_type": type(exc).__name__,
            })
            self._logger.warning(
                "[comfyui_agent] reverse image tags failed: provider=%s error_type=%s",
                provider_id, type(exc).__name__,
            )
            return ""

    async def reference_prompt_context(
        self,
        event: AstrMessageEvent,
        image_input: str,
    ) -> str:
        """Build prompt context from an image.

        Args:
            event: Current AstrBot message event.
            image_input: Resolved local image path.

        Returns:
            Prompt-ready reference context. Empty means no usable context.
        """
        self.last_summary = {
            "image_input": image_input,
            "reference_context_method": "none",
            "reference_context_chars": 0,
            "spell_ok": False,
            "reverse_ok": False,
        }
        payload = await self.image_spell_payload(event, image_input)
        positive = (
            str(payload.get("positive_prompt") or "").strip()
            if payload.get("ok")
            else ""
        )
        summary = dict(self.last_summary)
        summary["spell_ok"] = bool(positive)
        self.last_summary = summary
        if positive:
            context = "参考图原始正面提示词：\n" + self._shorten(positive, 2200)
            summary = dict(self.last_summary)
            summary.update(
                {
                    "reference_context_method": "spell",
                    "reference_context_chars": len(context),
                    "metadata_format": payload.get("metadata_format") or "",
                }
            )
            self.last_summary = summary
            return context

        reverse = await self.reverse_image_tags(event, image_input)
        summary = dict(self.last_summary)
        summary["reverse_ok"] = bool(reverse)
        self.last_summary = summary
        if reverse:
            context = "参考图视觉反推 tags：\n" + self._shorten(reverse, 1800)
            summary = dict(self.last_summary)
            summary.update(
                {
                    "reference_context_method": "reverse",
                    "reference_context_chars": len(context),
                }
            )
            self.last_summary = summary
            return context
        return ""
