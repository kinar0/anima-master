"""Request-local NAI character prompt planning and validation."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

try:
    from .nai_text import NaiTextRequest
except ImportError:
    from nai_text import NaiTextRequest

try:
    from .tag_cleaner import split_tags, display_tag_text, normalize_tag_key
    from .prompt_visibility import APPEARANCE_VISIBILITY_POLICY, VISUAL_FOCUS_POLICY
except ImportError:  # pragma: no cover - direct script-style imports.
    from tag_cleaner import split_tags, display_tag_text, normalize_tag_key
    from prompt_visibility import APPEARANCE_VISIBILITY_POLICY, VISUAL_FOCUS_POLICY


_R_SWITCH = re.compile(r"(?<!\S)-r(?=$|[\s,，;；])", re.I)
MAX_NAI_CHARACTERS = 22

NAI_WARDROBE_POLICY = """

衣柜权限：用户的明确修改优先。选定的命名服装或明确档案定义基础；保留仍可辨认的
未修改部分，并实施用户要求的全部修改。选定的命名服装仍适用且可见时，必须在该
穿着者的实际 prompt 中包含其已确认的 canonical 服装 tag；仅有中文服装名不能
充当 tag 锚点。已知且经过验证的可见组件应补入，不得猜测未知组件。只有用户未
说明服装时，保存的默认值才是软参考。表达可见部分，不要逐项列举完整组件清单。
不得恢复已移除/替换的衣物，不得分配其他穿着者的衣服；没有独立、证据充分且限定
维度的外貌修改时，不得复制供衣来源的外貌。仅有外貌参考绝不授予服装来源权限。
明确指定但尚未解析清楚的服装，不允许回退到默认服装。
"""


def nai_character_limit(model: str) -> int:
    """Match the selected generator model's character-caption limit."""
    name = str(model or "").casefold()
    if "v5" in name or "diffusion-5" in name:
        return MAX_NAI_CHARACTERS
    if "v4" in name or "diffusion-4" in name:
        return 6
    return 0
_DIRECTIONAL_ACTION_TAG_RE = re.compile(
    r"(?:source|target|mutual)#[a-z0-9][a-z0-9_]*(?:[ _-][a-z0-9_]+)*",
    re.I,
)
_CHARACTER_SCOPED_GAZE_RE = re.compile(
    r"^(?:"
    r"looking(?:\s|$)|glancing(?:\s|$)|gazing(?:\s|$)|staring(?:\s|$)|"
    r"eyes?\s+(?:looking|glancing|gazing|staring|directed|turned|averted|downcast)(?:\s|$)|"
    r"gaze(?:\s|$)|eye contact$|direct gaze$|averted gaze$|"
    r"sideways glance$"
    r")",
    re.I,
)
_CHARACTER_SCOPED_TAG_RE = re.compile(
    r"^(?:"
    # Per-instance sex/gender. Count tags such as 2girls do not match because
    # they start with a digit and remain valid global population anchors.
    r"(?:girl|boy|woman|man|female|male|futanari|androgynous)(?:\s|$)|"
    # Common appearance and anatomy forms, including Danbooru underscore tags
    # after normalization by _normalized_nai_tag().
    r"(?:long|short|medium|very long|blue|pink|red|green|yellow|black|white|"
    r"brown|blonde|grey|gray|purple|orange|aqua|silver|multicolored)\s+"
    r"(?:hair|eyes?|skin)(?:\s|$)|"
    r"(?:breasts?|chest|body|face|mouth|lips?|ears?|tail|horns?)\s+|"
    r"(?:twintails?|two side up|ponytail|braid|drill hair|sidelocks|ahoge|"
    r"heterochromia|freckles|fangs?|animal ears?|cat ears?|dog ears?|fox ears?|"
    r"large breasts?|small breasts?|flat chest|mature|child|teenager)(?:\s|$)|"
    # Clothing and worn accessories.
    r"(?:wearing|dressed in|undressed|nude|topless|bottomless)(?:\s|$)|"
    r"(?:school|military|maid|sailor|business)\s+uniform(?:\s|$)|"
    r"(?:shirt|blouse|jacket|coat|dress|skirt|pants|trousers|shorts|uniform|"
    r"swimsuit|bikini|underwear|bra|panties|stockings|socks|shoes|boots|gloves|"
    r"hat|cap|ribbon|necktie|tie|scarf|mask|veil|armor|apron|hoodie|sweater|"
    r"cardigan|kimono|robe)(?:\s|$)|"
    r"(?:white|black|blue|pink|red|green|yellow|brown|grey|gray|purple)\s+"
    r"(?:shirt|blouse|jacket|coat|dress|skirt|pants|trousers|shorts|uniform|"
    r"swimsuit|bikini|stockings|socks|shoes|boots|gloves|ribbon|necktie|tie)(?:\s|$)|"
    # Expression, pose, action, prop use and local character/environment contact.
    r"(?:smile|smiling|grin|grinning|blush|blushing|crying|tears|angry|"
    r"sad|surprised|embarrassed|expressionless|open mouth|closed mouth)(?:\s|$)|"
    r"(?:sit|sitting|stand|standing|kneel|kneeling|crouch|crouching|squat|"
    r"squatting|lie|lying|walk|walking|run|running|jump|jumping|lean|leaning|"
    r"bending|reaching|holding|carrying|touching|grabbing|"
    r"hug|hugging|kiss|kissing|point|pointing|wave|waving|arms?|hands?|legs?|"
    r"head|face)\b|"
    r"(?:on|against|under|inside|beside|behind|in front of)\s+"
    r"(?:a\s+|the\s+)?[a-z0-9]"
    r")",
    re.I,
)


def _validated_directional_action_tag(value: Any) -> str:
    tag = str(value or "").strip()
    if len(tag) > 80 or not _DIRECTIONAL_ACTION_TAG_RE.fullmatch(tag):
        raise ValueError("nai_character_plan_invalid_interaction_tag")
    return tag


def _normalized_nai_tag(value: Any) -> str:
    normalized = re.sub(r"[_\s-]+", " ", str(value or "").strip().casefold())
    return normalized.strip(" ()")


def _is_character_scoped_tag(value: Any) -> bool:
    """Return whether a tag belongs to one NAI character instance."""
    normalized = _normalized_nai_tag(value)
    return bool(
        _CHARACTER_SCOPED_GAZE_RE.match(normalized)
        or _CHARACTER_SCOPED_TAG_RE.match(normalized)
    )


def strip_nai_character_switch(prompt: str) -> tuple[bool, str]:
    """Recognize a standalone -r in the optimizable part of a request."""
    text = str(prompt or "")
    enabled = bool(_R_SWITCH.search(text))
    if enabled:
        text = _R_SWITCH.sub(" ", text)
        return True, re.sub(r"\s+", " ", text).strip(" ,，;；")
    return False, text.strip()


def resolve_nai_canvas(
    config: dict[str, Any],
    requested_size: tuple[int, int],
    *,
    explicit_size: bool = False,
    plugin_root: Path | None = None,
) -> dict[str, Any]:
    """Use the NAI workflow canvas unless this request overrides its size."""
    width, height = (int(requested_size[0]), int(requested_size[1]))
    if width <= 0 or height <= 0:
        raise ValueError("nai_canvas_invalid_size")
    source = "request" if explicit_size else "configuration"
    model = ""
    if bool(config.get("custom_workflow_enabled", False)):
        path_text = str(config.get("custom_workflow_path") or "").strip()
        if path_text:
            path = Path(path_text).expanduser()
            if not path.is_absolute():
                path = (plugin_root or Path(__file__).resolve().parent) / path
            try:
                raw = json.loads(path.read_text(encoding="utf-8-sig"))
                graph = raw.get("prompt", raw) if isinstance(raw, dict) else {}
                if not isinstance(graph, dict):
                    graph = {}
                generators = [
                    node.get("inputs", {})
                    for node in graph.values()
                    if isinstance(node, dict)
                    and node.get("class_type") == "NovelAIGenerator"
                ]
                if len(generators) == 1:
                    model = str(generators[0].get("model") or "")
                    graph_width = int(generators[0]["width"])
                    graph_height = int(generators[0]["height"])
                    if (not explicit_size
                        and not bool(config.get("custom_workflow_override_parameters", False))
                        and graph_width > 0 and graph_height > 0):
                        width, height = graph_width, graph_height
                        source = "nai_workflow"
            except (OSError, TypeError, ValueError, KeyError):
                # Workflow validation still reports the real error at submission.
                pass
    divisor = math.gcd(width, height) or 1
    return {
        "width": width,
        "height": height,
        "aspect_ratio": f"{width // divisor}:{height // divisor}",
        "orientation": "landscape" if width > height else "portrait" if width < height else "square",
        "source": source,
        "model": model,
        "character_limit": nai_character_limit(model) if model else MAX_NAI_CHARACTERS,
    }


def build_nai_character_plan_prompt(
    user_prompt: str, final_prompt: str, canvas: dict[str, Any],
    *, noun_mappings: tuple[tuple[str, str], ...] = (), vocabulary_context: str = "",
) -> str:
    """Describe the NAI instance contract once, followed by request evidence."""
    width, height = int(canvas["width"]), int(canvas["height"])
    noun_rule = ""
    if noun_mappings or vocabulary_context:
        noun_rule = (
            "\n词汇参考（来源短语 => canonical tag）：\n"
            + "\n".join(f"- {alias} => {tag}" for alias, tag in noun_mappings)
            + ("\n" + vocabulary_context if vocabulary_context else "")
            + "\n只使用符合请求且归属正确的映射；也可改用自然语言或带方向的动作 tag 表达该含义。"
            "把同一个已映射概念表达为 tag 时，优先使用提供的 canonical 拼写；不得编造复数、"
            "同义词或近似拼写。只有意图表达的视觉含义确实不同时，才选择其他 tag，"
            "不能仅为修饰或加强已映射概念而换词。这不是必须逐项使用的 tag 清单。\n"
        )
    return (
        "根据请求和本地证据，设计完整、连贯的 NAI 图像。保留明确的身份、人数、服装、"
        "动作、表情、道具和实例差异。通过相关的可见锚点表达抽象主题。使用简洁的英文 "
        "Danbooru tags 和连贯的自然语言；保留有依据的权重，不凑固定 tag 数量，不重复近义词。\n"
        "只输出 JSON，使用以下 schema：\n"
        '{"composition_analysis":{"viewpoint":"...","layout":"...",'
        '"relations":"..."},"global_prompt":"英文人数/场景/镜头 tags，用户语言的场景级自然语言描述","characters":['
        '{"name":"canonical 角色 tag 或简短身份",'
        '"anchor_id":"匹配的本地目标锚点，或留空",'
        '"source_text":"请求原文中的准确分句或分句数组，或留空",'
        '"prompt":"girl / boy / other, 身份, 英文可见细节 tags, 用户语言的完整实例描述",'
        '"interaction_tags":[],"position_reason":"...","x":0.5,"y":0.5}]}\n'
        "仍须完成完整的构图和位置复核，并在可提供时给出分析/理由。这些解释字段是诊断元数据；"
        "不得仅为通过校验而编造缺失说明。实际的全局/实例提示词和数值位置承载画面内容。\n"
        "在现有 prompt 字符串内保留互补的两种语言层：\n"
        "global_prompt 和每个实例的 prompt 都必须同时包含英文视觉 tags，以及用户语言的连贯描述句。"
        "用户语言只适用于自然语言描述：绝不把 tag 层翻成中文关键词。中文描述补充英文 tags，"
        "两者不能相互替代。适用的可见外貌、服装、表情、姿势/动作及场景/镜头细节，都要在正确"
        "作用域中使用英文 tags。只有身份、性别和 interaction_tags 不能满足英文可见细节层要求。"
        "只有人数和 copyright 也不能满足全局英文层要求：global_prompt 中须包含适用的英文取景"
        "和背景 tags。例如 '3girls, upper_body, simple_background, 三人上半身入镜。' "
        "同时保留英文取景和中文场景描述。例如 'white_shirt, sitting, 穿着白衬衫坐着。' "
        "具备两层；'girl, character_a, 白衬衫，坐着' 则不具备。中文描述必须是完整句子，"
        "不能是翻译后的逗号分隔关键词清单。英文 tags 与自然语言描述之间用 ASCII 逗号分隔；"
        "先写英文 tags，再写用户语言的句子。不得只用句号将最后一个 tag 与中文句子连在一起。"
        "两层保留在同一个现有字符串内，不新增字段。根据实际场景选择准确 tags，不凑固定数量，"
        "也不要求用遍词汇参考；没有可靠 tag 的含义用自然语言表达。不得把示例内容照抄到无关场景。\n"
        "实例与证据：\n"
        "每个可见实例单独建立一项，包括匿名人物，以及同一身份在不同画格中的每次出现。"
        "不得跨画格合并提示词或位置，无文字页面也一样。身份级证据行是可复用的参考，"
        "不是 characters 数组长度上限：两个身份在两个画格共同出现，需要四个实例对象，"
        "各自具有独立的 prompt 和中心。多画格中的一个实例，即使没有外貌/服装修改，"
        "source_text 也可引用该实例所在画格的准确请求分句；附加的共享要求可作为单独摘录，"
        "但不得把其他画格的局部场景收集进本实例。不得因 viewer、引用名字或画外服装来源"
        "而添加可见人物。name 与 prompt 使用相同的已确认 canonical 拼写；匿名人物用简短"
        "身份，不编造 canonical tag。为同一身份应用不同的局部衣柜方案时，提供匹配的 "
        "anchor_id；绝不按数组顺序选择。关联不确定时留空，这不妨碍实例本身有效；宿主随后"
        "会放弃应用有歧义的档案数据。对于本地记录了服装修改或外貌变化的重复身份，"
        "source_text 必须准确引用适用的请求分句，或用准确分句数组分别保留共享与局部要求。"
        "其他情况下可以留空，除非像前述那样用于标明实例所在画格。引用必须保留原语言，"
        "不得翻译、转述或拼接不连续文本。用户指定的实例差异优先于身份级基线。区分实际人物"
        "与描绘此人的照片、海报或图案；同一身份可以同时用于两者。描述每次可见用途及其媒介/"
        "位置，不得把仅作参考的来源变成额外人物。独立物件框使用描述性 name，不需要 "
        "canonical 人物或本地锚点。\n"
        "作用域与人数：\n"
        "global_prompt 包含总人数、已确认的 copyright、共享场景/环境物件、整图镜头/取景、"
        "用户要求的光照、颜色和布局。还须包含场景级自然语言描述，说明谁在哪里、谁对谁做什么，"
        "用名字或位置指代，不写个体外貌或服装。中文请求的这部分描述用中文。分析和位置理由"
        "是元数据，不能代替这部分实际生成文本。每个可见实例只计数一次：已知性别的单人用 "
        "1girl/1boy；同一性别多人用 Ngirls/Nboys；混合群体用 Ngirls, Mboys；性别未知时用 "
        "Npeople。每个实例使用不带数字的性别 tag girl、boy 或 other，绝不使用人数 tag。"
        "只使用最终人数，不列中间计数：三个女性实例用 3girls，不能列出 1girls, 2girls, 3girls。"
        "先遵循用户明确指定的性别，其次遵循可靠的身份事实；不得从称谓、服装、姿势或胸部大小"
        "推断性别变化。个体条件只放入该实例自己的 prompt：身份、可见外貌、服装/配饰、表情、"
        "姿势、持有/使用的道具、身体/头部朝向、视线及局部环境接触。自身动作和接受动作的状态"
        "也放在其中；全局自然语言把这些动作连接为同一场景。共享的实例条件也必须在每个适用的 "
        "prompt 中重复，绝不放在全局，即使全员穿同一套命名服装也一样。共享的床可放全局；"
        "躺在床上属于床上那个人的条件。某画格专属的镜头/裁切放在该实例；只有整页取景放全局。"
        "脸朝向与眼睛视线分别表达。共穿同套衣服不代表共享个人配饰。区分套装衣物与穿着者的"
        "发饰和其他个人物品；绝不能只因两人穿同款制服就转移这些物品。把误放在全局的实例条件"
        "重新分配到正确实例，保留其有依据的含义，不把全部证据复制进每个框。\n"
        "构图：\n"
        "放置实例前，综合理解镜头、相对高度/深度、朝向和接触。使用实际画布宽高比，"
        "遵守明确的左右关系与画格边界。先确定请求的视觉重点：画面必须实际展现哪个特征、"
        "表情或接触？用户未限定镜头时，比较近景裁切、斜视和过肩视角，选择让重点可辨、"
        "接触容易描绘的视角。细小面部细节通常需要受影响的脸朝相机可见且占据足够画面，"
        "不能藏在主动方后面。主动方可以背向或部分出框。不得仅为显示更多档案 tags 而优先"
        "展示主动方的脸、采用全身取景或对称肖像。相互对视不要求两张脸都完整朝相机展示；"
        "区分人物视线与相机方向。x/y 表示各可见区域的中心，范围 [0,1]，x 从左到右、"
        "y 从上到下；不得按姿势词套用固定坐标模板。视角需要时，区分水平分离与垂直分离。"
        "涉及接触时，检查投影后的身体和肢体在当前取景及比例下能否相接；不能把他们摆成"
        "互不相连的人物。使用空间推理：在脑中搭建三维场景，再通过所要求的镜头投影到实际"
        "画布。所选位置必须让所有要求的动作在目标时刻、目标画格内同时可行，不能只把人物"
        "分散到画面中。逐项动作确定主动方、接受方、相关身体部位、接触点，以及支撑表面或"
        "道具。共同推敲身体比例、朝向、肢体可达范围、相对高度、深度与遮挡；中心点本身不能"
        "描述姿势。同一参与者的多个动作必须一起检查，避免实现一个接触后另一个接触无法达到。"
        "根据这个联合布局选择中心，不能先各自选孤立位置、再仅用自然语言声称发生接触。"
        "身体重叠时可能需要相近或重叠的中心；不得强制等间距、中心互异或对称左右槽位。"
        "同样，位置分离必须支持用户要求的距离、不同组或不同画格；不得把无关人物拉到一起。"
        "屏幕 y 是投影后的垂直位置，不是深度坐标；深度还须结合镜头、比例和遮挡判断。"
        "使用连续归一化坐标，保留布局需要的足够小数精度（通常 2-3 位）；不得吸附到十分位"
        "或网格。坐标指每个实例可见区域的中心，不是头、手或接触点；画格内实例的坐标也仍以"
        "整张画布为参照。初稿无法支持每项要求的动作时，综合调整未被限定的间距、比例、姿势"
        "和取景，同时保留明确的镜头、左右、画格和裁切要求。不得静默删除动作或覆盖明确约束；"
        "确实不兼容的要求须在 relations 中简短标明，不得声称不可能的接触已经成立。坐标用于"
        "引导构图，不是精确解剖定位；保留有意裁切。composition_analysis 和 position_reason "
        "保持简短，但须说明所选位置支持哪些动作或分离约束。\n"
        "互动：\n"
        "根据语义识别可见人物间的明确动作，包括常见示例以外的动作。允许的前缀恰为 "
        "source#、target#、mutual#。每个有方向的动作在主动方使用 source#tag，接受方使用 "
        "target#tag；不同实例必须使用同一个动作 tag。只有真正相互进行的动作，才在所有"
        "参与者上使用 mutual#tag；同一实例的同一动作不得混用有向角色和相互角色。"
        "方向以每一项动作的语义为单位独立确定，不是角色在整幅画面中的固定身份。先逐动作"
        "明确谁做该动作、动作作用于谁，再逐实例汇总；同一实例可以对不同动作同时使用 source#"
        "和 target#。不得沿用主导动作、强势/被动印象或支撑身体的人来统一其他动作的方向。"
        "例如 A 坐在 B 腿上、B 揉 A 的臀部：sitting_on_lap 的坐者 A 是 source，提供腿部"
        "支撑的 B 是 target；hand_on_ass 的伸手者 B 是 source，臀部所有者 A 是 target。"
        "因此 A 的 interaction_tags 为 [source#sitting_on_lap, target#hand_on_ass]，"
        "B 为 [target#sitting_on_lap, source#hand_on_ass]。另一例：C 喂 D、D 拥抱 C，"
        "C 为 [source#feeding, target#hug]，D 为 [target#feeding, source#hug]。"
        "只有原文中的动作方向确实相反时才交换；C 喂 D 且 C 拥抱 D 时，C 的两项均为 source，"
        "D 的两项均为 target。不同动作反向不等于同一动作相互进行，不得因此改用 mutual。"
        "示例只说明关系，不向无关请求添加这些动作。"
        "interaction_tags 的每项在 # 后只能有一个英文 Danbooru 动作 tag（tag 内允许空格），"
        "绝不能是多个 tags 或句子。这些带方向标签只放在 interaction_tags。将每个普通动作 "
        "tag 视为对当前实例自身的独立断言来判断。source 前缀授予主动性，不授予动作身体位置"
        "的所有权。独立的身体位置/状态 tags 只属于受影响身体部位的所有者，绝不能自动分给"
        "双方，也不能自动分给接触肢体的所有者。删除不安全的独立 tag，同时在明确指名的自然"
        "语言和配对方向 tags 中保留动作。有效配对互动的 canonical 动作只通过 interaction_tags "
        "表达，不得在任一参与者或全局把同一个动作重复为独立普通 tag 或加权普通 tag，避免"
        "第二次产生无方向的自身动作断言。不得用另一个同义身体状态 tag 或编造复合词替代被"
        "省略的普通 tag，否则会重新产生相同的不安全自身动作。保留完整的指名自然语言，以及"
        "其他不同且归属正确的身体状态 tags。单人动作和方向提示无法配对的动作保留普通 tags。"
        "单人动作、靠近、单向注视或涉及画外人物时，interaction_tags 留空。实际实例 prompt "
        "中也须写明谁对谁做什么、方向和接触，明确谁的肢体接触谁的身体部位。复核每项要求的"
        "动作，不能只检查主导动作。明确的自然语言优先于有歧义或编造的 tag。区分不同组的"
        "接受方，绝不从位置或数组顺序推断动作方向。\n"
        "写作与复核：\n"
        "描述性自然语言使用用户的语言。中文请求必须在每个实际实例 prompt 中，以简洁但"
        "完整的中文描述保留用户原始中文细节，覆盖该实例可见的外貌、服装、表情、姿势、"
        "动作和关系，不设一句话限制。不得把全部自然语言翻成英文，也不得只输出 tags。"
        "用名字或位置指代其他参与者，绝不在本实例的 prompt 中描述其他人的外貌、身体特征"
        "或服装。先写自然语言描述，再选择细节 tags，并根据描述中明确的所有者和状态派生 "
        "tags。不得把整个互动概括成主动方身上的身体状态 tag。完整请求仍无法消除所有者歧义"
        "时，保留原始分句，不得编造限定归属的 tag 来解决歧义。仅在 source_text、analysis "
        "或 position_reason 中使用中文不满足本要求。自然语言旁边保留英文准确拼写的 "
        "canonical tags 和身份。参考仅用于用户要求的方面；仅借用服装、姿势或画风时，保留"
        "目标身份。只有不需要环境时，才默认使用 simple background 和 white background。"
        "补足请求或动作需要的场景，不带冲突的白背景 tags；用户明确指定简单/白背景时以其"
        "为准。不得编造无关地点或天气。只有用户要求时才加入光照描述；不得默认添加柔光/"
        "电影光照，也不得给明确的黑暗添加光源。尊重明确的缺失要求、朴素背景、无妆和中性"
        "表情，不加润色。没有用户明确的正向证据时，不得编造性征。质量与画师 tags 由宿主"
        "提供；不要输出。输出前，对照实际 prompt 字符串复核场景完整性、tag 归属、位置、"
        "可见性和动作配对，不能只检查分析。逐个比对 tags 与自然语言中的外貌、衣物状态、"
        "表情、视线、姿势/接触、镜头、背景和光照维度。除了情感，还要检查物理前提：为表达"
        "抗拒、挑逗或兴奋所选的表情，仍须允许所述接触成立，并让焦点细节可见。需要可接近的"
        "张嘴状态的接触，不能同时添加闭嘴或咬紧牙关。改用兼容的眼睛、眉毛、身体紧张或姿态"
        "表达情绪。检查实际全局与实例字符串均保留英文视觉 tag 层和用户语言的完整描述；"
        "中文关键词或仅身份使用英文都不够。再次在脑中投影最终布局：验证所有要求的动作能在"
        "这些位置、比例和朝向下共存，包括每个共享参与者的肢体可达范围，以及每项要求的接触"
        "或分离。用同一个布局核对坐标、全局场景描述和实例 prompt；输出前修正差异。每项"
        "要求的动作和必要接触，既要有位置支持，也必须写在实际全局场景描述和相关实例描述"
        "中。分析或 position_reason 正确，不能弥补这些生成字符串中缺失的动作。全局场景"
        "描述先写焦点互动及其接触点，再补上下文，确保主视觉目的不会退化为泛泛姿势，也不会"
        "仅留在分析中。保留有依据的具体状态；删除与之矛盾的泛泛断言和冗余近义词。在本地"
        "权限范围内补正遗漏、颠倒角色和缺少的配对方。将复核后的关系记录在 "
        "composition_analysis.relations，以简短的主动方/动作/接受方/身体所有者陈述覆盖每项"
        "要求的互动，并标明仍未解决的所有者。逐项将原文、实际自然语言和 interaction_tags "
        "中的该动作 source/target 对照；双方配对齐全仍可能方向颠倒，不能只凭配对通过就结束"
        "复核。尤其检查同一角色在不同动作中角色互换的情况；只纠正写反的动作，保留其他"
        "动作的正确方向，不把整个人物的方向标签一起翻转。\n"
        + APPEARANCE_VISIBILITY_POLICY + VISUAL_FOCUS_POLICY
        + f"\n实际画布：{width}x{height} 像素，宽高比 "
        f"{canvas['aspect_ratio']} ({canvas['orientation']}); "
        f"宽/高={width / height:.4f}。"
        f"此模型最多使用 {canvas.get('character_limit', MAX_NAI_CHARACTERS)} 个实例。\n"
        + noun_rule
        + f"\n用户请求：\n{user_prompt}\n"
        f"本地角色证据：\n{final_prompt}"
    )


def reconcile_nai_instance_population(plan: dict[str, Any]) -> dict[str, Any] | None:
    """Count accepted instances, never unique identities or comic panels.

    Gender comes only from each instance's standalone gender tag; any unknown
    or conflicting instance uses a neutral total instead of guessing identity.
    """
    genders = []
    for character in plan["characters"]:
        values = {normalize_tag_key(part) for part in split_tags(character["prompt"])} & {"girl", "boy", "other"}
        genders.append(next(iter(values)) if len(values) == 1 else "other")
    if not genders:
        population = ["no humans"]
    elif "other" in genders:
        population = [f"{len(genders)}people"]
    else:
        population = [f"{count}{gender if count == 1 else gender + 's'}"
                      for gender in ("girl", "boy") if (count := genders.count(gender))]
    previous, retained = [], []
    for part in split_tags(plan["global_prompt"]):
        key = normalize_tag_key(part)
        if key == "no humans" or re.fullmatch(r"\d+\s*(?:girls?|boys?|others?|people|persons?)", key):
            previous.append(part)
        else:
            retained.append(part)
    plan["global_prompt"] = ", ".join((*population, *retained))
    if [normalize_tag_key(part) for part in previous] == population:
        return None
    return {"previous": previous, "current": population, "instance_count": len(genders)}


def _nai_interaction_issues_by_action(plan: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """Report uncertain action groups, without inferring semantic counterparts."""
    actions: dict[str, dict[str, set[int]]] = {}
    for index, character in enumerate(plan["characters"]):
        for tag in character.get("interaction_tags", ()):
            direction, _, action = tag.casefold().partition("#")
            roles = actions.setdefault(_normalized_nai_tag(action), {})
            roles.setdefault(direction, set()).add(index)
    result = {}
    for action, roles in actions.items():
        issues = []
        sources, targets = roles.get("source", set()), roles.get("target", set())
        mutual = roles.get("mutual", set())
        if any(not (targets - {index}) for index in sources):
            issues.append(f"source#{action} 缺少另一可见实例上的 target#{action}")
        if any(not (sources - {index}) for index in targets):
            issues.append(f"target#{action} 缺少另一可见实例上的 source#{action}")
        if mutual and len(mutual) < 2:
            issues.append(f"mutual#{action} 至少需要两个可见参与者")
        if mutual & (sources | targets):
            issues.append(f"{action} 给同一实例同时分配了相互角色和有向角色")
        if issues:
            result[action] = tuple(issues)
    return result


def nai_interaction_validation_issues(plan: dict[str, Any]) -> tuple[str, ...]:
    """Diagnose direction pairs; these hints do not determine plan validity."""
    return tuple(issue for issues in _nai_interaction_issues_by_action(plan).values()
                 for issue in issues)


def downgrade_nai_interaction_tags(plan: dict[str, Any]) -> tuple[str, ...]:
    """Drop uncertain direction hints, preserving prose and other action groups.

    Different source/target tag names can describe a valid interaction. Without
    semantic evidence we neither equate those names nor invent a counterpart.
    Remove the disputed action's hints as a group so no half-pair survives.
    Call only on parsed plans, whose direction tags were appended as bare items.
    """
    uncertain = _nai_interaction_issues_by_action(plan)
    for character in plan["characters"]:
        dropped = [tag for tag in character.get("interaction_tags", ())
                   if _normalized_nai_tag(tag.partition("#")[2]) in uncertain]
        if not dropped:
            continue
        character["interaction_tags"] = [
            tag for tag in character["interaction_tags"] if tag not in dropped
        ]
        # Exact emitted items only: ordinary action tags, Chinese relationships,
        # immutable lettering tokens and weighted syntax stay untouched.
        character["prompt"] = ", ".join(
            part for part in split_tags(character["prompt"]) if part not in dropped
        )
        plan["dropped_interaction_tags"].extend(dropped)
    _remove_redundant_nai_action_tags(plan)
    return tuple(issue for issues in uncertain.values() for issue in issues)


def _remove_redundant_nai_action_tags(plan: dict[str, Any]) -> None:
    """Project accepted directions once, without guessing action/body ownership.

    Run after uncertain groups are dropped. Only exact actions represented by
    this instance's remaining direction hints suppress ordinary duplicates;
    prose, unrelated states and uninvolved instances remain untouched.
    """
    def key(tag: str) -> str:
        return _normalized_nai_tag(normalize_tag_key(tag))

    all_actions: set[str] = set()
    dropped = plan.setdefault("dropped_redundant_action_tags", [])
    for index, character in enumerate(plan["characters"]):
        actions = {key(tag.partition("#")[2])
                   for tag in character.get("interaction_tags", ())}
        all_actions.update(actions)
        retained = []
        for part in split_tags(character["prompt"]):
            if key(part) in actions:
                dropped.append({"character_index": index, "tag": part})
            else:
                retained.append(part)
        character["prompt"] = ", ".join(retained)
    retained_global = []
    for part in split_tags(plan["global_prompt"]):
        if key(part) in all_actions:
            dropped.append({"character_index": None, "tag": part})
            plan["dropped_global_character_tags"].append(part)
        else:
            retained_global.append(part)
    plan["global_prompt"] = ", ".join(retained_global)


def missing_nai_noun_tags(
    plan: dict[str, Any], tags: tuple[str, ...],
    *, character_scoped_tags: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Report exact mapped-tag coverage for diagnostics, never plan validity."""
    def key(value: str) -> str:
        return re.sub(r"\s+", "_", str(value or "").replace("\\", "").strip().casefold())

    global_keys = {key(part) for part in split_tags(plan["global_prompt"])}
    character_keys = {
        key(part)
        for character in plan["characters"]
        for part in split_tags(character["prompt"])
    }
    # parse_nai_character_plan emits only validated interaction_tags into the
    # character prompt. Their action is already conditioned with its direction;
    # an ordinary duplicate is unnecessary for exact coverage diagnostics.
    character_keys.update(
        key(part.partition("#")[2])
        for character in plan["characters"]
        for part in split_tags(character["prompt"])
        if _DIRECTIONAL_ACTION_TAG_RE.fullmatch(part)
    )
    scoped_keys = {key(tag) for tag in character_scoped_tags}
    return tuple(
        tag for tag in tags
        if key(tag) not in (
            character_keys
            if key(tag) in scoped_keys or _is_character_scoped_tag(tag)
            else character_keys | global_keys
        )
    )


def parse_nai_character_plan(
    raw: str, *, character_limit: int = MAX_NAI_CHARACTERS,
    character_scoped_tags: tuple[str, ...] = (),
    text_request: NaiTextRequest = NaiTextRequest(),
) -> dict[str, Any]:
    """Validate model output before any NAI workflow is submitted."""
    value = str(raw or "").strip()
    if value.startswith("```"):
        value = re.sub(r"^```(?:json)?\s*|\s*```$", "", value, flags=re.I).strip()
    try:
        data = json.loads(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("nai_character_plan_invalid_json") from exc
    if not isinstance(data, dict):
        raise ValueError("nai_character_plan_invalid_structure")
    global_prompt = data.get("global_prompt")
    characters = data.get("characters")
    analysis = data.get("composition_analysis")
    auxiliary_diagnostics = []
    if not isinstance(analysis, dict):
        analysis = {}
    missing_analysis = [key for key in ("viewpoint", "layout", "relations") if
        not isinstance(analysis.get(key), str) or not analysis[key].strip()
    ]
    if missing_analysis:
        auxiliary_diagnostics.append("missing_composition_analysis: " + ", ".join(missing_analysis))
    if not isinstance(global_prompt, str) or not global_prompt.strip():
        raise ValueError("nai_character_plan_missing_global_prompt")
    global_prompt = text_request.protect(global_prompt)
    if not isinstance(characters, list) or not (0 if text_request.texts else 1) <= len(characters) <= character_limit:
        raise ValueError("nai_character_plan_character_count")
    cleaned: list[dict[str, Any]] = []
    dropped_interaction_tags: list[str] = []
    for item in characters:
        if not isinstance(item, dict):
            raise ValueError("nai_character_plan_invalid_character")
        name, prompt = item.get("name"), item.get("prompt")
        if not isinstance(name, str) or not name.strip() or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("nai_character_plan_invalid_character")
        try:
            x, y = float(item["x"]), float(item["y"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("nai_character_plan_invalid_position") from exc
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            raise ValueError("nai_character_plan_invalid_position")
        raw_interaction_tags = item.get("interaction_tags", [])
        interaction_tags: list[str] = []

        def collect_interaction_tag(tag: Any) -> None:
            if len(interaction_tags) >= 8:
                dropped_interaction_tags.append(str(tag)[:80])
                return
            try:
                validated = _validated_directional_action_tag(tag)
            except ValueError:
                dropped_interaction_tags.append(str(tag)[:80])
                return
            if validated not in interaction_tags:
                interaction_tags.append(validated)

        if isinstance(raw_interaction_tags, list):
            for tag in raw_interaction_tags:
                collect_interaction_tag(tag)
        elif raw_interaction_tags:
            dropped_interaction_tags.append(str(raw_interaction_tags)[:80])
        character_prompt = text_request.protect(prompt.strip())
        # Only the explicit array can supply direction tags. Strip copies from
        # the prose field so an empty array really means no interaction tag.
        prompt_parts = []
        for part in split_tags(character_prompt):
            if re.match(r"^(?:source|target|mutual)#", part, re.I):
                if part not in interaction_tags:
                    dropped_interaction_tags.append(part[:80])
            else:
                count = re.fullmatch(r"\d+\s*(girls?|boys?|others?|people|persons?)", part.strip(), re.I)
                if count:
                    gender = count.group(1).casefold()
                    part = "girl" if gender.startswith("girl") else "boy" if gender.startswith("boy") else "other"
                prompt_parts.append(part)
        character_prompt = ", ".join(prompt_parts)
        if name.casefold() not in character_prompt.casefold():
            character_prompt = f"{name.strip()}, {character_prompt}"
        if interaction_tags:
            character_prompt += ", " + ", ".join(interaction_tags)
        position_reason = item.get("position_reason")
        if not isinstance(position_reason, str) or not position_reason.strip():
            auxiliary_diagnostics.append(f"missing_position_reason: characters[{len(cleaned)}]")
            position_reason = ""
        evidence = {}
        for field in ("anchor_id", "source_text"):
            value = item.get(field, "")
            if field == "source_text" and isinstance(value, list):
                if not 1 <= len(value) <= 12 or any(not isinstance(clause, str) or not clause.strip() for clause in value):
                    evidence["invalid_instance_evidence"] = True
                    continue
                evidence[field] = [clause.strip() for clause in value]
            elif not isinstance(value, str):
                evidence["invalid_instance_evidence"] = True
            elif value.strip():
                evidence[field] = value.strip()
        cleaned.append({
            **evidence, "name": name.strip(), "prompt": character_prompt,
            "interaction_tags": interaction_tags,
            "position_reason": position_reason.strip(), "x": x, "y": y,
        })
    # Exact character identity tags belong to the instance boxes even if the
    # writer copied them from local evidence.
    global_parts = split_tags(global_prompt)
    names = {re.sub(r"[\s_]+", "", item["name"].casefold()) for item in cleaned}
    dropped_global_character_tags: list[str] = []
    retained_global_parts: list[str] = []
    scoped_keys = {_normalized_nai_tag(tag) for tag in character_scoped_tags}
    for part in global_parts:
        if _is_character_scoped_tag(part) or _normalized_nai_tag(part) in scoped_keys:
            dropped_global_character_tags.append(part)
            continue
        retained_global_parts.append(part)
    global_parts = retained_global_parts
    global_parts = [
        part for part in global_parts
        if re.sub(r"[\s_]+", "", part.casefold()) not in names
        and not re.match(r"^(?:source|target|mutual)#", part, re.I)
    ]
    global_clean = ", ".join(part for part in global_parts if part)
    if not global_clean:
        raise ValueError("nai_character_plan_missing_global_prompt")
    result = {
        "identity_review": data.get("identity_review", []),
        "composition_analysis": {
            key: analysis[key].strip() if isinstance(analysis.get(key), str) else ""
            for key in ("viewpoint", "layout", "relations")
        },
        "auxiliary_diagnostics": auxiliary_diagnostics,
        "global_prompt": global_clean,
        "characters": cleaned,
        "dropped_interaction_tags": dropped_interaction_tags,
        "dropped_global_character_tags": dropped_global_character_tags,
    }
    if text_request.texts:
        regions, issues = text_request.validate_regions(data.get("text_regions"), cleaned, global_clean)
        result.update(text_regions=regions, text_validation_errors=issues)
        if not issues:
            dropped = []
            result["global_prompt"], removed = text_request.remove_misplaced_references(result["global_prompt"], None, regions)
            if removed:
                dropped.append({"character_index": None, "ids": removed})
            for index, row in enumerate(cleaned):
                row["prompt"], removed = text_request.remove_misplaced_references(row["prompt"], index, regions)
                if removed:
                    dropped.append({"character_index": index, "ids": removed})
            result["dropped_text_references"] = dropped
    return result


def preserve_nai_global_artist_tags(global_prompt: str, artist_tags: str) -> str:
    """Restore configured artist anchors after the NAI layout LLM rewrites globals."""
    configured = split_tags(artist_tags)
    if not configured:
        return global_prompt

    def artist_key(value: str) -> str:
        # Ignore punctuation, escaping, separators and a trailing weight so a
        # model's malformed copy of the same artist can be replaced.
        value = value.strip().replace("\\", "")
        value = re.sub(r":\s*[-+]?(?:\d+(?:\.\d*)?|\.\d+)\)?$", "", value)
        return re.sub(r"[^a-z0-9]+", "", value.casefold())

    configured_keys = {artist_key(tag) for tag in configured}
    retained = [
        part for part in split_tags(global_prompt)
        if artist_key(part) not in configured_keys
    ]
    return ", ".join([*(display_tag_text(tag) for tag in configured), *retained])
