from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

try:
    from .tag_cleaner import join_prompt_parts, normalize_tag_key, split_tags
    from .prompt_visibility import APPEARANCE_VISIBILITY_POLICY
except ImportError:  # pragma: no cover - fallback for direct script-style imports.
    from tag_cleaner import join_prompt_parts, normalize_tag_key, split_tags
    from prompt_visibility import APPEARANCE_VISIBILITY_POLICY


@dataclass(frozen=True)
class PromptConstraintPlan:
    has_constraints: bool = False
    style_tags: tuple[str, ...] = ()
    priority_tags: tuple[str, ...] = ()
    remove_tags: tuple[str, ...] = ()
    max_content_tags: int = 0
    reason: str = ""


@dataclass(frozen=True)
class PromptConstraintResult:
    content_tags: str
    triggered: bool
    weighted_style_tags: tuple[str, ...] = ()
    priority_tags: tuple[str, ...] = ()
    removed_tags: tuple[str, ...] = ()
    reason: str = ""


def build_constraint_plan_prompt(
    user_prompt: str, llm_content: str, fixed_character_name: str = "",
    *, visible_character_context: str = "",
) -> str:
    """Build the LLM request for a low-CFG prompt constraint plan.

    Args:
        user_prompt: User's original natural-language request.
        llm_content: Candidate tags produced by the prompt builder LLM.
        fixed_character_name: Selected fixed character name, if any.

    Returns:
        Prompt instructing the LLM to return only a structured JSON plan.
    """
    fixed_note = (
        f"当前选定的固定角色是 {fixed_character_name}。"
        "如果用户明确要求某个身体部位、配饰、姿态或动作，"
        "该明确要求优先于通用的角色 tag 剥离规则。"
        if fixed_character_name
        else "当前未选定固定角色。"
    )
    return f"""你是动漫图像生成的视觉提示词约束规划器。

你的任务是检查用户原始要求和候选 Danbooru 风格 tags，判断请求中是否存在必须保护、不能被稀释的明确视觉约束。

不要使用通用关键词匹配，要根据用户意图推理。
不要编造新场景。只保留用户明确要求的约束，或表达所要求的动作／对象关系直接必需的约束。
{fixed_note}
{APPEARANCE_VISIBILITY_POLICY}

只输出 JSON，严格使用以下结构：
{{
  "has_constraints": true 或 false,
  "style_tags": ["不带权重的英文 tags，表达用户明确要求的视觉媒介、渲染方法或美术风格"],
  "priority_tags": ["放在最前面的英文 Danbooru 风格 tags 或简短英文视觉短语"],
  "remove_tags": ["与用户明确约束冲突或会稀释这些约束的候选 tags"],
  "max_content_tags": 0 或 20 至 80 之间的整数,
  "reason": "简短原因"
}}

规则：
- 没有明确约束时，返回 has_constraints=false，所有数组为空。
- 用户明确要求视觉媒介、渲染方法或美术风格时，只把这些风格概念写入 style_tags。不要在其中放入服装、情绪、姿态、角色身份或场景内容。
- style_tags 必须是普通、不带权重的英文 tags。调用方会施加 Anima 权重。
- priority_tags 应当简短且可见。用户要求动作与对象的关系时，将该关系放在最前面。
- remove_tags 必须针对相互矛盾、分散注意力或容易让模型忽视约束的候选 tags。
- 候选内容对低 CFG 工作流来说过长时，使用 max_content_tags；否则使用 0。
- 只输出 JSON，不要 Markdown。

用户要求：
{user_prompt}

候选 tags：
{llm_content}

最终角色描述（仅作可见性上下文，不是额外的优先 tags）：
{visible_character_context}
"""


def parse_constraint_plan(text: str) -> PromptConstraintPlan:
    """Parse and bound a JSON constraint plan returned by the LLM.

    Args:
        text: Raw LLM output.

    Returns:
        Parsed plan, or an empty plan when the output is invalid.
    """
    raw = str(text or "").strip()
    if not raw:
        return PromptConstraintPlan()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
    raw = re.sub(r"\s*```$", "", raw)
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if match:
        raw = match.group(0)
    try:
        data = json.loads(raw)
    except Exception:
        return PromptConstraintPlan()
    if not isinstance(data, dict):
        return PromptConstraintPlan()
    style_tags = _string_tuple(data.get("style_tags"))
    priority_tags = _string_tuple(data.get("priority_tags"))
    remove_tags = _string_tuple(data.get("remove_tags"))
    max_content_tags = _bounded_int(data.get("max_content_tags"), 0, 20, 80)
    has_constraints = bool(data.get("has_constraints")) and bool(
        style_tags or priority_tags or remove_tags or max_content_tags
    )
    return PromptConstraintPlan(
        has_constraints=has_constraints,
        style_tags=style_tags,
        priority_tags=priority_tags,
        remove_tags=remove_tags,
        max_content_tags=max_content_tags,
        reason=str(data.get("reason") or "").strip()[:200],
    )


def apply_prompt_constraints(
    content_tags: str, plan: PromptConstraintPlan | None = None
) -> PromptConstraintResult:
    """Apply a low-CFG constraint plan to cleaned content tags.

    Args:
        content_tags: Cleaned LLM-generated content tags.
        plan: Structured constraint plan produced by the LLM.

    Returns:
        Reordered content with priority tags front-loaded and conflicts removed.
    """
    plan = plan or PromptConstraintPlan()
    if not plan.has_constraints:
        return PromptConstraintResult(content_tags=content_tags, triggered=False)

    remove_keys = {
        normalize_tag_key(tag) for tag in plan.remove_tags if normalize_tag_key(tag)
    }
    max_tags = plan.max_content_tags if plan.max_content_tags > 0 else 0
    final_tags: list[str] = []
    seen: set[str] = set()
    removed: list[str] = []
    weighted_style_tags: list[str] = []

    for tag in plan.style_tags:
        for part in split_tags(tag):
            key = normalize_tag_key(part)
            if key and key not in seen:
                seen.add(key)
                weighted_style_tags.append(f"({key}:2)")

    for tag in plan.priority_tags:
        for part in split_tags(tag):
            key = normalize_tag_key(part)
            if key and key not in seen:
                seen.add(key)
                final_tags.append(part)

    for tag in split_tags(content_tags):
        key = normalize_tag_key(tag)
        if not key or key in seen:
            continue
        if _should_remove(key, remove_keys):
            removed.append(tag)
            continue
        seen.add(key)
        final_tags.append(tag)
        if max_tags and len(final_tags) >= max_tags:
            break

    return PromptConstraintResult(
        content_tags=join_prompt_parts(final_tags),
        triggered=True,
        weighted_style_tags=tuple(weighted_style_tags),
        priority_tags=plan.priority_tags,
        removed_tags=tuple(removed[:30]),
        reason=plan.reason,
    )


def _string_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    result: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text and len(text) <= 120:
            result.append(text)
    return tuple(result[:40])


def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except Exception:
        return default
    if number <= 0:
        return 0
    return max(minimum, min(number, maximum))


def _should_remove(key: str, remove_keys: set[str]) -> bool:
    if key in remove_keys:
        return True
    return any(
        remove_key and (key in remove_key or remove_key in key)
        for remove_key in remove_keys
    )
