from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

try:
    from .prompt_visibility import GAZE_POLICY, APPEARANCE_VISIBILITY_POLICY
except ImportError:  # Direct script-style imports.
    from prompt_visibility import GAZE_POLICY, APPEARANCE_VISIBILITY_POLICY


@dataclass(frozen=True)
class MultiPersonCharacter:
    """One character planned for a multi-person Anima prompt."""

    slot: str
    name: str
    danbooru_candidate: str
    appearance: str
    clothing: str
    expression: str
    pose: str
    props: tuple[str, ...]
    role: str = ""
    visual_label: str = ""
    identity_anchors: tuple[str, ...] = ()
    emphasized_anchors: tuple[str, ...] = ()


@dataclass(frozen=True)
class MultiPersonPlan:
    """Structured multi-person scene plan returned by the prompt LLM."""

    count_tags: tuple[str, ...]
    common_tags: tuple[str, ...]
    characters: tuple[MultiPersonCharacter, ...]
    interactions: tuple[str, ...]
    composition: str
    spatial_mode: str
    background_mode: str
    relationship_tag: str = ""


MULTI_PERSON_NEGATIVE_TAGS = (
    "split screen",
    "comic panels",
    "multiple views",
    "character sheet",
    "duplicate characters",
    "cloned character",
    "extra person",
    "extra girl",
    "extra boy",
    "twins",
    "merged bodies",
    "fused characters",
)

_SAFE_SLOTS = {
    "left",
    "right",
    "center",
    "foreground",
    "background",
    "far left",
    "far right",
}

_UNSAFE_COMPOSITION_MARKERS = (
    "split screen",
    "panel",
    "multiple views",
    "alternate views",
    "character sheet",
    "top left",
    "top right",
    "bottom left",
    "bottom right",
)

_SAFE_SPATIAL_MODES = {
    "shared_contact",
    "shared_scene",
    "explicit_positions",
}


def build_multi_person_plan_prompt(
    user_prompt: str,
    *,
    fixed_characters: dict[str, str] | None = None,
    original_user_prompt: str = "",
    outfit_constraints: str = "",
) -> str:
    """Build the structured planning request for a multi-person scene.

    Args:
        user_prompt: Original user request after command and size parsing.
        fixed_characters: Locally configured character names and authoritative
            defining tags found in the request.
        original_user_prompt: User text before reference-context expansion.

    Returns:
        Prompt asking the LLM for a bounded JSON scene plan.
    """
    fixed_characters = dict(fixed_characters or {})
    fixed_note = (
        "用户明确提到的本地存档角色：\n"
        + json.dumps(fixed_characters, ensure_ascii=False, indent=2)
        if fixed_characters
        else "未检测到本地存档角色名。"
    )
    return f"""为 Anima 规划一幅包含 2 至 4 人、完整协调的图像。

采用用户要求的身份、人数、服装、表情、道具、位置与人物关系。只根据下方的“用户原文”决定 background_mode。“扩展请求”中的参考图 tags、引用法术 tags 与搜索上下文都不算用户明确要求的背景。用户未限定背景时，不要自行编造场景。

将每个人分成独立的语义块。位置 slot 只用于记录，绝不能用来描述图像中彼此分离的区域、画格、视图或画面侧边。优先将所有人组成一个位于中央的共同群组。只有用户直接要求左右或前后景位置时，才使用明确的位置。绝不能使用 top_left、top_right、bottom_left、bottom_right、upper、lower、panel 或 "side of the image"。

对于已有的命名角色，在 "name" 中保留用户写出的名字，在 "danbooru_candidate" 中提供最可能的 Danbooru 角色 tag。对于原创或泛指人物，将 "danbooru_candidate" 留空。

当某人与下方的本地存档角色匹配时，其存档 tags 是权威依据。将 "appearance" 留空，不要重述或改动其头发、眼睛、种族、耳朵、尾巴、体型、年龄或固定配饰。只规划可变的服装、表情、姿态和道具。

只输出 JSON，严格使用以下结构：
{APPEARANCE_VISIBILITY_POLICY}
{GAZE_POLICY}
{{
  "count_tags": ["2girls"],
  "common_tags": ["medium shot", "outdoors"],
  "characters": [
    {{
      "slot": "left",
      "name": "用户写出的角色名",
      "danbooru_candidate": "romanized_character_tag",
      "role": "简短的英文语义角色，例如 rider 或 supporting girl",
      "visual_label": "有辨识度的英文可见特征标签，例如 white-haired fox girl",
      "identity_anchors": ["3 至 6 个简短的英文外貌 tags"],
      "emphasized_anchors": ["0 至 3 个用户明确要求的少见特征"],
      "appearance": "仅为非固定角色填写可见身份特征的英文描述；本地存档角色留空。",
      "clothing": "一句简洁的英文服装短语。",
      "expression": "一句简洁的英文表情短语。",
      "pose": "一句简洁的英文身体姿态描述，不重复互动关系。",
      "props": ["此人手持或佩戴的可见道具（英文）"]
    }},
    {{
      "slot": "right",
      "name": "用户写出的第二个角色名",
      "danbooru_candidate": "romanized_character_tag",
      "appearance": "",
      "clothing": "一句简洁的英文服装短语。",
      "expression": "一句简洁的英文表情短语。",
      "pose": "一句简洁的英文身体姿态描述。",
      "props": []
    }}
  ],
  "relationship_tag": "holding hands",
  "interactions": [
    "Character A is holding Character B's hand."
  ],
  "spatial_mode": "shared_contact",
  "background_mode": "default_portrait",
  "composition": "A single unified full-frame composition using one camera view."
}}

规则：
- 必须包含 2 至 4 个角色对象。
- count_tags 必须与用户要求的人数和性别一致。Anima 将扶她计入 girls 总数：一名女性加一名扶她写 ["2girls", "futa with female"]，两名女性加一名扶她写 ["3girls", "futa with female"]，单名扶她写 ["1girl", "futanari"]，一名扶她加一名男性写 ["futa with male"]。绝不能在没有对应 girls 人数的情况下写 "futanari"。
- common_tags 只包含共享场景、取景范围、镜头、光照、氛围和人数 tags。
- 只有用户明确要求地点、环境、天气场景或背景时，background_mode 才必须为 explicit_scene。否则必须为 default_portrait，并且 common_tags 必须使用 full body、centered、simple background 和 white background，不得自行编造地点。
- relationship_tag 是一个简短的 Danbooru 风格关系或动作 tag，在最终提示词中紧接人数 tags。
- 不要把角色名或某个角色独有的外貌写入 common_tags。
- role 是可选的语义记录，不用于在最终互动句中指代人物。
- visual_label 必须是从 identity_anchors 得出的、由 2 至 6 个英文单词组成且彼此唯一的可见特征描述，例如 "white-haired fox girl" 或 "silver-haired vampire girl"。不得将人名、序数标签、rider、supporter、top、bottom、left 或 right 用作 visual_label。
- identity_anchors 最多包含 6 个简短的可见身份特征；没有可见的辨识性特征时可以为空。对于本地存档角色，只能从存档的定义性 tags 中选取；这些是事实，不是必须补全的清单。
- emphasized_anchors 最多包含 3 个 identity_anchors，且必须是用户明确要求、少见、有对比性或容易在人物间混淆的特征。绝不能自行编造强调项。
- 本地存档角色的 appearance 必须为空，绝不能与存档的定义性 tags 矛盾。
- 不要输出质量 tags、安全 tags、画师 tags、Markdown 或解释。
- 角色字段和人物关系都必须是具体可见的内容。
- 保留用户明确要求的互动方向和视线方向；原文描述人物互相注视时，保留两人之间的这一关系。
- 互动有方向时，按语义角色排列 characters：行动者、抓握者、抱持或背负者、支撑者必须排在接受动作的人之前。不要仅因接受动作的人在原句中先被点名就改变该顺序。
- 将完整的有向关系写入且仅写入一条 interactions。在这一条中从双方角度描述：先写行动者的具体动作及手臂／身体位置，再写接受者正被抓握、支撑、抱持、背负或受到的其他动作。需要加强绑定时，重复使用 Character 别名来指代人物。各角色的 pose 字段不能重复互动关系，但必须保留各自独立的姿态（例如端坐与躺靠在对方胸前的区别）。
- 不要依赖未明确绑定的短语（例如 `in Character A's arms`），也不要只用 embrace、cuddling 或 hug 这样的对称词，来表达谁对谁做了什么。
- interactions 中只能用 Character A、Character B、Character C 或 Character D 指代人物。绝不能在其中使用角色原名、译名或 Danbooru tags。
- 身体互动时 spatial_mode 必须为 shared_contact；无接触群组时必须为 shared_scene；只有用户明确要求相对位置时才能使用 explicit_positions。
- 优先表达一个协调的瞬间，不要安排多个相互争抢表现重点的动作。
- composition 必须使用肯定措辞，要求一个统一的、覆盖整幅画面的单一镜头视图。

{fixed_note}

语义规划器已绑定的服装指令：
{outfit_constraints or "无。"}
每条指令只适用于其中点名的人物，不得转移给其他角色。

用户原文（用于判断背景意图）：
{str(original_user_prompt or user_prompt).strip()}

扩展请求（用于其他所有视觉细节）：
{user_prompt}
"""


def parse_multi_person_plan(text: str) -> MultiPersonPlan | None:
    """Parse and validate a multi-person JSON plan.

    Args:
        text: Raw LLM completion text.

    Returns:
        A validated plan, or None when the result cannot safely drive generation.
    """
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
    raw = re.sub(r"\s*```$", "", raw)
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if match:
        raw = match.group(0)
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    raw_characters = data.get("characters")
    if not isinstance(raw_characters, list) or not 2 <= len(raw_characters) <= 4:
        return None
    if any(not isinstance(item, dict) for item in raw_characters):
        return None

    default_slots = {
        2: ("left", "right"),
        3: ("left", "center", "right"),
        4: ("far left", "left", "right", "far right"),
    }[len(raw_characters)]
    proposed_slots = tuple(_normalize_slot(item.get("slot")) for item in raw_characters)
    if (
        any(not slot for slot in proposed_slots)
        or len(set(proposed_slots)) != len(proposed_slots)
        or (
            len(raw_characters) == 2
            and set(proposed_slots)
            not in ({"left", "right"}, {"foreground", "background"})
        )
    ):
        proposed_slots = default_slots

    characters: list[MultiPersonCharacter] = []
    for slot, item in zip(proposed_slots, raw_characters, strict=True):
        characters.append(
            MultiPersonCharacter(
                slot=slot,
                name=_clean_text(item.get("name"), 120),
                danbooru_candidate=_clean_text(item.get("danbooru_candidate"), 160),
                appearance=_clean_text(item.get("appearance"), 500),
                clothing=_clean_text(item.get("clothing"), 400),
                expression=_clean_text(item.get("expression"), 240),
                pose=_clean_text(item.get("pose"), 400),
                props=_string_tuple(item.get("props"), 12, 120),
                role=_clean_text(item.get("role"), 80),
                visual_label=_clean_text(item.get("visual_label"), 100),
                identity_anchors=_string_tuple(item.get("identity_anchors"), 6, 100),
                emphasized_anchors=_string_tuple(
                    item.get("emphasized_anchors"), 3, 100
                ),
            )
        )

    count_tags = _string_tuple(data.get("count_tags"), 8, 80)
    common_tags = _string_tuple(data.get("common_tags"), 50, 100)
    interactions = _string_tuple(data.get("interactions"), 1, 500)
    composition = _clean_text(data.get("composition"), 700)
    spatial_mode = _clean_text(data.get("spatial_mode"), 40).lower()
    background_mode = _clean_text(data.get("background_mode"), 40).lower()
    relationship_tag = _clean_text(data.get("relationship_tag"), 120)
    if spatial_mode not in _SAFE_SPATIAL_MODES:
        spatial_mode = "shared_contact" if interactions else "shared_scene"
    if background_mode not in {"default_portrait", "explicit_scene"}:
        return None
    if any(marker in composition.lower() for marker in _UNSAFE_COMPOSITION_MARKERS):
        composition = ""
    return MultiPersonPlan(
        count_tags=count_tags or (f"{len(characters)}people",),
        common_tags=common_tags,
        characters=tuple(characters),
        interactions=interactions,
        composition=composition,
        spatial_mode=spatial_mode,
        background_mode=background_mode,
        relationship_tag=relationship_tag,
    )


def render_multi_person_character(
    character: MultiPersonCharacter,
    *,
    alias: str,
    resolved_identity: str = "",
    fixed_tags: str = "",
    grouped_contact: bool = False,
    explicit_positions: bool = False,
    identity_anchors: tuple[str, ...] = (),
    include_pose: bool = True,
    outfit_constraints: tuple[str, ...] = (),
) -> str:
    """Render one character as an Anima-friendly natural-language block.

    Args:
        character: Planned character fields.
        alias: Stable scene alias such as `Character A`.
        resolved_identity: Danbooru-corrected identity tag, when available.
        fixed_tags: Locally saved fixed-character tags, when available.
        grouped_contact: Whether to omit independent spatial placement because
            the characters form one overlapping physical interaction.
        explicit_positions: Whether the user explicitly requested relative
            placement.
        identity_anchors: Compact validated identity traits for this person.
        include_pose: Whether to include the per-character pose.

    Returns:
        A concise English block with stable spatial ownership.
    """
    label = str(alias or character.visual_label or character.role).strip()
    if explicit_positions and character.slot:
        label = f"{character.slot} {label}"
    identity = str(resolved_identity or character.danbooru_candidate or "").strip()
    details: list[str] = []
    if identity and not fixed_tags:
        details.append(identity)
    if identity_anchors:
        details.extend(identity_anchors)
    if not identity_anchors and not fixed_tags and character.appearance:
        details.append(character.appearance)
    if character.clothing:
        details.append(character.clothing)
    details.extend(outfit_constraints)
    if character.expression:
        details.append(character.expression)
    if include_pose and character.pose:
        details.append(character.pose)
    if character.props:
        details.extend(character.props)
    return f"{label}: {', '.join(part for part in details if part)}."


def _string_tuple(value: Any, limit: int, item_limit: int) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    result: list[str] = []
    for item in value:
        text = _clean_text(item, item_limit)
        if text:
            result.append(text)
    return tuple(result[:limit])


def _clean_text(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    return text[:limit].rstrip()


def _normalize_slot(value: Any) -> str:
    slot = _clean_text(value, 40).lower().replace("_", " ").replace("-", " ")
    slot = re.sub(r"\s+", " ", slot).strip()
    return slot if slot in _SAFE_SLOTS else ""
