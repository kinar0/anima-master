from __future__ import annotations

import asyncio
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import astrbot.api.message_components as Comp

try:
    from .autofilter_settings import AutofilterSettings
    from .autofilter_workflow import filter_image
    from .chat_delivery import (
        ack_timeout_delivery,
        is_ack_timeout,
        no_output_delivery,
        operation_failed_delivery,
        send_failed_delivery,
        sent_delivery,
        skipped_delivery,
    )
    from .comfyui_startup import ComfyUIStartupManager
    from .comic_dialogue import ComicLine, letter_comic_image
except ImportError:  # pragma: no cover - fallback for direct script-style imports.
    from autofilter_settings import AutofilterSettings
    from autofilter_workflow import filter_image
    from chat_delivery import (
        ack_timeout_delivery,
        is_ack_timeout,
        no_output_delivery,
        operation_failed_delivery,
        send_failed_delivery,
        sent_delivery,
        skipped_delivery,
    )
    from comfyui_startup import ComfyUIStartupManager
    from comic_dialogue import ComicLine, letter_comic_image

try:
    from aiocqhttp.exceptions import ActionFailed
except ImportError:  # pragma: no cover - aiocqhttp may be absent in tests.
    ActionFailed = None


class ComfyUIRuntime:
    """Run local ComfyUI helper tools and deliver generated outputs."""

    def __init__(
        self,
        *,
        root: Path,
        tool: Path,
        prompt_tool: Path,
        python: Path,
        config: dict[str, Any],
        logger: Any,
        get_bool: Callable[[str, bool], bool],
        get_int: Callable[[str, int], int],
        get_str: Callable[[str, str], str],
        autofilter_settings: AutofilterSettings | None = None,
    ):
        """Store runtime dependencies for local helper processes.

        Args:
            root: AstrBot workspace root used as subprocess working directory.
            tool: Main ComfyUI helper script path.
            prompt_tool: Image prompt helper script path.
            python: Preferred Python interpreter path.
            config: Plugin configuration dict.
            logger: Logger compatible with AstrBot logger methods.
            get_bool: Config boolean accessor.
            get_int: Config integer accessor.
            get_str: Config string accessor.
        """
        self.root = root
        self.tool = tool
        self.prompt_tool = prompt_tool
        self.python = python
        self.config = config
        self.logger = logger
        self._bool = get_bool
        self._int = get_int
        self._str = get_str
        self.autofilter_settings = autofilter_settings
        self.autofilter_workflow = Path(__file__).with_name("autofilter2.json")
        self._startup = ComfyUIStartupManager(
            root=self.root,
            config=self.config,
            logger=self.logger,
            get_bool=self._bool,
            get_int=self._int,
            get_str=self._str,
            run_status=lambda: self.run_tool(["status", "--readiness"]),
            run_health=lambda: self.run_tool(["status", "--quick"]),
        )

    async def run_python_tool(
        self, script: Path, args: list[str], timeout: int
    ) -> dict[str, Any]:
        python = str(self.python if self.python.exists() else Path(sys.executable))
        proc = await asyncio.create_subprocess_exec(
            python,
            str(script),
            *args,
            cwd=str(self.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"ok": False, "error": f"local_wait_timeout_after_{timeout}s"}
        except asyncio.CancelledError:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            raise

        out_text = stdout.decode("utf-8", errors="replace").strip()
        err_text = stderr.decode("utf-8", errors="replace").strip()
        if not out_text:
            return {
                "ok": False,
                "error": "empty_tool_output",
                "stderr": err_text[-1200:],
                "returncode": proc.returncode,
            }
        try:
            payload = json.loads(out_text)
        except json.JSONDecodeError:
            return {
                "ok": False,
                "error": "invalid_tool_json",
                "stdout": out_text[-2000:],
                "stderr": err_text[-1200:],
                "returncode": proc.returncode,
            }
        if err_text:
            payload["stderr"] = err_text[-1200:]
        payload["returncode"] = proc.returncode
        return payload

    async def run_tool(self, args: list[str]) -> dict[str, Any]:
        timeout = max(self._int("timeout", 300), 30) + 60
        return await self.run_python_tool(self.tool, args, timeout)

    async def run_prompt_tool(self, args: list[str]) -> dict[str, Any]:
        return await self.run_python_tool(self.prompt_tool, args, 120)

    async def ensure_ready(self, event: Any) -> dict[str, Any]:
        return await self._startup.ensure_ready(event)

    def failure_reason(self, payload: dict[str, Any]) -> str:
        detail = str(payload.get("error") or "unknown_error")
        if detail.startswith(("timeout_after_", "local_wait_timeout_after_")):
            return "ComfyUI 排队或生成过久"
        if detail == "http_error":
            return f"ComfyUI 接口请求失败 HTTP {payload.get('status_code')}"
        if detail == "workflow_failed":
            return "ComfyUI 工作流执行失败"
        if detail == "custom_workflow_requires_api_export":
            return "请使用 ComfyUI API 格式工作流；当前 NAI 工作流请填写 nai_api.json"
        if detail == "nai_prompt_link_not_supported":
            return "NAI 提示词连线无法识别；支持直接文本、Textbox 和 ComfyUIToNovelAIV4"
        if detail == "nai_size_requires_multiple_of_64":
            return "NAI 工作流的宽和高必须是 64 的倍数，请使用 832x1216 或 1024x1536 等尺寸"
        if detail in {"artist_sampler_not_supported_by_nai", "artist_scheduler_not_supported_by_nai"}:
            return "当前画师组的采样器或调度器不支持 NAI，请使用 NAI 节点支持的名称（例如 k_euler_ancestral / karras）"
        if detail in {"artist_sampler_not_supported_by_comfyui", "artist_scheduler_not_supported_by_comfyui"}:
            return "当前画师组使用了无法对应普通 KSampler 的 NAI 专用参数，请修改该组采样设置"
        if detail == "nai_sampling_parameters_out_of_range":
            return "NAI 节点要求步数为 1–50，CFG 为 0–30"
        if detail == "nai_reference_node_not_supported":
            return "ComfyUI 的 NAI 节点尚不支持角色参考，请更新配套节点并重启 ComfyUI"
        if detail in {"nai_reference_workflow_invalid", "nai_reference_requires_load_image", "nai_reference_requires_one_generator"}:
            return "NAI 角色参考工作流配置无效，请检查 nai_reference_api.json 的 V4.5 模型和参考图连线"
        if detail == "nai_text_requires_v5_for_non_english":
            return "NAI 中文、日文或其他非 ASCII 文字请使用 V5；V4/V4.5 仅支持英文文字"
        if detail == "nai_text_requires_v4_or_newer":
            return "NAI 原生文字生成需要 V4 或更新模型；中文请使用 V5"
        if detail.startswith("nai_text_too_long"):
            return "要画的文字超过模型上限：V4/V4.5 118、V5 Curated 374、V5 Full 750 字符（含空白和换行），请缩短原文"
        if detail == "nai_text_empty":
            return "Text: 后需要填写实际要画出的文字"
        if detail == "scene_mode_conflict":
            return "-T/-t 与 -r/-R 不能同时使用，请只保留其中一种模式。"
        if detail == "scene_direct_syntax":
            return "请用 /anm -T（或 -t）约会装 爱音@33,58 祥子@69,45 海边散步，坐标与描述间留空格，不混用 -r/-R 或参考图。"
        if detail == "studio_opus_limits":
            return "取景台限 1 MP 以内、每次 1 张、最多 28 步，未提交。"
        if detail == "studio_requires_nai_txt2img":
            return "取景台需要 NAI V5 单张纯文生图工作流。"
        if detail == "scene_outfit_missing_name":
            return "约会装需要写明爱音或祥子，例如 /anm -r 约会装 爱音左 祥子右 海边散步"
        if detail == "scene_position_invalid":
            return "请用 爱音左下 或 爱音@30,65 指定位置，数字为 0 到 100，后面留空格"
        if detail == "scene_position_ambiguous":
            return "无法唯一确定站位人物。请让每人只出现一次、只标一次位置，多格画面请用自然语言说明。"
        if detail == "nai_text_parse_failed":
            return "无法可靠提取要画的文字；请用双引号明确原文，或在末尾使用 Text: 原文"
        if detail == "nai_text_plan_failed":
            return "文字的画格、角色实例或旁白位置未能可靠绑定，已停止生成；请明确每格角色和文字位置后重试"
        if detail == "nai_character_mode_requires_nai_workflow":
            return "-r 需要使用包含 NovelAIGenerator 的 NAI API 工作流"
        if detail == "nai_character_mode_requires_optimization":
            return "-r 需要开启提示词优化，不能与原样模式同时使用"
        if detail == "nai_character_mode_incompatible_multi_person":
            return "-r 请使用普通 /anm 生图命令，不要与 /anm 多人兼容模式同用"
        if detail.startswith("nai_character_plan_"):
            cause = detail
            if detail == "nai_character_plan_failed":
                cause = str(payload.get("llm_error") or "")
            cause = cause.partition(":")[0].strip()
            reasons = {
                "nai_character_plan_invalid_interaction_pairs":
                    "-r 的角色互动方向标签未能正确配对，已停止生成",
                "nai_character_plan_invalid_json":
                    "-r 的模型输出不是完整、有效的 JSON，已停止生成",
                "nai_character_plan_invalid_structure":
                    "-r 的模型输出结构无效，已停止生成",
                "nai_character_plan_character_count":
                    "-r 返回的角色实例列表无效或数量不符合当前模型限制，已停止生成",
                "nai_character_plan_invalid_character":
                    "-r 返回的角色实例缺少有效名称或提示词，已停止生成",
                "nai_character_plan_invalid_position":
                    "-r 返回的角色坐标缺失或不在 0–1 范围内，已停止生成",
                "nai_character_plan_missing_composition_analysis":
                    "-r 的模型输出缺少完整构图分析，已停止生成",
                "nai_character_plan_missing_global_prompt":
                    "-r 的模型输出缺少全局提示词，已停止生成",
                "nai_character_plan_missing_position_reason":
                    "-r 的模型输出缺少角色位置说明，已停止生成",
            }
            return reasons.get(
                cause, "-r 的逐角色提示词规划失败，已停止生成；具体原因请查看任务记录"
            )
        if detail == "no image found in history":
            return "ComfyUI 完成了任务但没有产出图片"
        if detail == "multi_person_plan_failed":
            return "多人场景规划连续失败，已停止生成以避免回退成单人图片"
        if detail == "model_refused_generation":
            return "模型拒绝了生成"
        if detail == "comic_dialogue_parse_failed":
            return "漫画台词标记存在，但无法可靠提取台词；请用“角色：台词”的格式"
        if detail == "comic_dialogue_render_failed":
            return "图片已生成，但漫画台词排字失败；原图未发送"
        if detail == "multi_person_verification_failed":
            return "多人图片在重试后仍未通过人物数量、统一场景或角色一致性检查，失败图片未发送"
        if detail == "comfyui_busy":
            return "ComfyUI API 暂时无响应，可能正在忙于加载模型或处理任务；请稍后重试，无需重复启动"
        if detail == "comfyui_configuration_invalid":
            return "ComfyUI 可以连接，但配置的 UNet、CLIP 或 VAE 不可用；请检查模型配置或发送 /anm 诊断"
        if detail == "comfyui_check_failed":
            status = payload.get("status") or {}
            cause = str(status.get("error") or "unknown_error") if isinstance(status, dict) else "unknown_error"
            return f"ComfyUI 检查程序或接口检查失败（{cause}）；请查看任务记录或发送 /anm 诊断"
        if detail == "comfyui_offline":
            status = payload.get("status")
            if isinstance(status, dict):
                issue = str(status.get("connection_issue") or "")
                hint = str(status.get("connection_hint") or "")
                if issue == "api_read_timeout":
                    return "ComfyUI API 暂时无响应，可能正在忙于加载模型或处理任务；请稍后重试"
                if hint:
                    return hint
            return "ComfyUI 未启动或无法连接。请先启动 ComfyUI，或在插件配置里开启“由 AstrBot 启动 ComfyUI”并填写启动命令"
        if detail == "startup_command_not_configured":
            return "ComfyUI 未启动，且“由 AstrBot 启动 ComfyUI”没有填写启动命令。请先手动启动 ComfyUI，或关闭该开关"
        if detail == "auto_start_not_permitted":
            return "ComfyUI 未启动，且当前用户没有权限让 AstrBot 启动 ComfyUI"
        if detail.startswith("auto_start_timeout_after_"):
            return "已尝试启动 ComfyUI，但等待就绪超时"
        if detail == "no recent image found in workspace inputs":
            return "没有找到最近收到的图片"
        if detail == "reference_image_not_found":
            summary = (
                payload.get("image_input_summary")
                if isinstance(payload.get("image_input_summary"), dict)
                else {}
            )
            direct_count = int(summary.get("direct_images") or 0)
            reply_count = int(summary.get("reply_images") or 0)
            raw_count = int(summary.get("raw_images") or 0)
            if direct_count or reply_count or raw_count:
                return (
                    "检测到了图片消息，但没有成功下载/保存参考图。"
                    f"direct={direct_count} reply={reply_count} raw={raw_count}，"
                    "请稍后重试，或引用图片消息再试"
                )
            return "没有拿到参考图。请直接带图发送，或引用一条包含图片的消息再使用 /anm"
        if "unsupported_size" in detail:
            return "宽和高都必须在 832-1756 之间，且为 4 的倍数"
        return detail[:300]

    async def send_payload(self, event: Any, payload: dict[str, Any]) -> str:
        session = str(getattr(event, "unified_msg_origin", "") or "")
        autofilter_settings = getattr(self, "autofilter_settings", None)
        if autofilter_settings is not None:
            autofilter_settings.observe(session)
        if self._bool("debug_send_payload_enabled", False):
            self.logger.info(
                "[comfyui_agent] send payload ok=%s outputs=%s error=%s",
                payload.get("ok"),
                payload.get("outputs"),
                payload.get("error"),
            )
        if not payload.get("ok"):
            reason = self.failure_reason(payload)
            if payload.get("error") == "model_refused_generation":
                message = "模型拒绝了生成"
            elif str(payload.get("error") or "").startswith("nai_character_plan_"):
                message = f"提示词构建失败：{reason}。"
            else:
                message = f"ComfyUI 操作失败：{reason}。"
            payload["delivery"] = operation_failed_delivery(payload, message)
            await event.send(event.plain_result(message))
            return message

        outputs = [
            str(item) for item in payload.get("outputs", []) if Path(str(item)).exists()
        ]
        selected_output = str(payload.get("selected_output_path") or "").strip()
        if selected_output and Path(selected_output).exists():
            outputs = [
                selected_output,
                *[item for item in outputs if item != selected_output],
            ]
        if not outputs:
            message = "ComfyUI 完成了任务，但没有拿到可发送的图片。"
            payload["delivery"] = no_output_delivery(message)
            await event.send(event.plain_result(message))
            return "ComfyUI 已完成任务，但没有产出可发送的图片。"

        comic_rows = payload.get("comic_dialogue_lines")
        if comic_rows:
            try:
                comic_lines = tuple(
                    ComicLine(
                        kind=str(row["kind"]),
                        speaker=str(row["speaker"]),
                        text=str(row["text"]),
                    )
                    for row in comic_rows
                )
                comic_dir = self.root / "workspace" / "outputs" / "comic_dialogue"
                task_id = str(payload.get("task_id") or "comic")
                rendered = [
                    str(await asyncio.to_thread(
                        letter_comic_image,
                        Path(output),
                        comic_lines,
                        comic_dir,
                        task_id=task_id,
                        index=index,
                    ))
                    for index, output in enumerate(outputs)
                ]
            except Exception as exc:
                self.logger.exception("[comfyui_agent] comic dialogue lettering failed")
                payload["ok"] = False
                payload["error"] = "comic_dialogue_render_failed"
                payload["comic_dialogue_error"] = str(exc)[:300]
                message = "图片已生成，但漫画台词排字失败；为避免发送缺台词的原图，本次未发送图片。"
                payload["delivery"] = send_failed_delivery(
                    outputs, outputs[0], exc, message
                )
                payload["delivery"]["error"] = "comic_dialogue_render_failed"
                payload["delivery"]["detail"] = str(exc)[:300]
                await event.send(event.plain_result(message))
                return message
            payload["comic_original_outputs"] = outputs
            payload["outputs"] = rendered
            payload["selected_output_path"] = rendered[0]
            outputs = rendered
            self.logger.info(
                "[comfyui_agent] comic dialogue lettered task=%s lines=%s images=%s",
                task_id,
                len(comic_lines),
                len(rendered),
            )

        if self._bool("send_result_to_chat", True):
            sent_outputs: list[str] = []
            for index, output in enumerate(outputs[: self._int("max_send_images", 1)]):
                if autofilter_settings is not None and autofilter_settings.enabled(session):
                    try:
                        output = str(await asyncio.to_thread(
                            filter_image,
                            Path(output),
                            base_url=self._str("comfyui_base_url", "http://127.0.0.1:8188"),
                            workflow_path=self.autofilter_workflow,
                            timeout=max(30, self._int("timeout", 300)),
                        ))
                    except Exception as exc:
                        self.logger.exception("[comfyui_agent] autofilter failed for session=%s", session)
                        message = "图片已生成，但打码失败；为避免发送原图，本次未发送该图片。"
                        payload["delivery"] = send_failed_delivery(outputs, output, exc, message)
                        await event.send(event.plain_result(message))
                        return message
                chain = []
                if index == 0 and self._bool("notify_drawing_and_at_sender", False):
                    if self._should_at_sender(event):
                        chain.append(Comp.At(qq=str(event.get_sender_id())))
                        prefix = " "
                    else:
                        prefix = ""
                    chain.append(
                        Comp.Plain(prefix + self._remaining_usage_text(payload) + "\n")
                    )
                chain.append(Comp.Image.fromFileSystem(output))
                trace = self._delivery_trace(event, output, index, len(outputs), chain)
                started_at = time.perf_counter()
                self.logger.info(
                    "[comfyui_agent] image delivery attempt platform=%s group=%s "
                    "output=%s bytes=%s image_index=%s/%s components=%s",
                    trace["platform"],
                    trace["is_group"],
                    trace["output_name"],
                    trace["bytes"],
                    index + 1,
                    trace["output_count"],
                    ",".join(trace["components"]),
                )
                try:
                    await event.send(event.chain_result(chain))
                    sent_outputs.append(output)
                    trace["send_duration_ms"] = round(
                        (time.perf_counter() - started_at) * 1000
                    )
                    self.logger.info(
                        "[comfyui_agent] image delivery acknowledged output=%s "
                        "duration_ms=%s",
                        trace["output_name"],
                        trace["send_duration_ms"],
                    )
                except Exception as exc:
                    trace["send_duration_ms"] = round(
                        (time.perf_counter() - started_at) * 1000
                    )
                    wording = str(
                        getattr(exc, "wording", "")
                        or getattr(exc, "message", "")
                        or exc
                    )
                    if is_ack_timeout(exc, ActionFailed):
                        self.logger.warning(
                            "[comfyui_agent] image generated but platform send ACK timed out; "
                            "图片可能已经送达。path=%s error=%s",
                            output,
                            wording[:500],
                        )
                        message = "图片已生成；聊天平台回执超时，发送状态不确定。"
                        payload["delivery"] = ack_timeout_delivery(
                            outputs, output, exc, message
                        )
                        payload["delivery"]["trace"] = trace
                        return message
                    self.logger.warning(
                        "[comfyui_agent] image generated but sending failed. path=%s error=%s: %s",
                        output,
                        type(exc).__name__,
                        str(exc)[:500],
                    )
                    message = "ComfyUI 已生成图片，但发送失败：" + ", ".join(outputs)
                    payload["delivery"] = send_failed_delivery(
                        outputs, output, exc, message
                    )
                    payload["delivery"]["trace"] = trace
                    try:
                        await event.send(event.plain_result(message))
                    except Exception as notice_exc:
                        self.logger.warning(
                            "[comfyui_agent] failed to send image-send failure notice: %s",
                            str(notice_exc)[:500],
                        )
                    return message
            message = "ComfyUI 已生成并发送图片：" + ", ".join(sent_outputs)
            payload["delivery"] = sent_delivery(sent_outputs, message)
            payload["delivery"]["trace"] = trace
            return message
        message = "ComfyUI 已生成并发送图片：" + ", ".join(outputs)
        payload["delivery"] = skipped_delivery(outputs, message)
        return message

    def _should_at_sender(self, event: Any) -> bool:
        if not self._bool("notify_drawing_and_at_sender", False):
            return False
        try:
            return bool(event.get_group_id()) and bool(event.get_sender_id())
        except Exception:  # noqa: BLE001 - non-group adapters may omit these methods.
            return False

    @staticmethod
    def _delivery_trace(
        event: Any,
        output: str,
        index: int,
        output_count: int,
        chain: list[Any],
    ) -> dict[str, Any]:
        """Build local-only diagnostics without making another platform request."""
        image_path = Path(output)
        try:
            byte_count: int | None = image_path.stat().st_size
        except OSError:
            byte_count = None
        try:
            platform = str(event.get_platform_name() or "")
        except Exception:  # noqa: BLE001 - adapters need not expose this method.
            try:
                platform = str(event.get_platform_id() or "")
            except Exception:  # noqa: BLE001 - minimal test events omit both methods.
                platform = "unknown"
        try:
            is_group = bool(event.get_group_id())
        except Exception:  # noqa: BLE001 - private adapters may omit this method.
            is_group = False
        return {
            "platform": platform,
            "is_group": is_group,
            "output_name": image_path.name,
            "bytes": byte_count,
            "suffix": image_path.suffix.lower(),
            "image_index": index + 1,
            "output_count": output_count,
            "components": [type(component).__name__ for component in chain],
        }

    @staticmethod
    def _remaining_usage_text(payload: dict[str, Any]) -> str:
        usage = payload.get("daily_usage")
        if not isinstance(usage, dict):
            return "今日剩余次数：不限"
        try:
            limit = int(usage.get("limit") or 0)
            remaining = max(0, int(usage.get("remaining") or 0))
        except (TypeError, ValueError):
            return "今日剩余次数：不限"
        text = (
            "今日剩余次数：不限"
            if limit <= 0 or bool(usage.get("whitelisted"))
            else f"今日剩余次数：{remaining}"
        )
        try:
            if int(usage.get("total_limit") or 0) > 0:
                total_remaining = max(0, int(usage.get("total_remaining") or 0))
                text += f"\n全体今日剩余次数：{total_remaining}"
        except (TypeError, ValueError):
            pass
        return text
