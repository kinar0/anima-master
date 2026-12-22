"""-T/-t builds V5 character boxes from explicit controls without a language model."""
from __future__ import annotations

import re

try:
    from .artist_cfg import active_artist_cfg, active_artist_sampling
    from .prompt_background import framing_hidden_outfit_slots
    from .prompt_presets import (active_artist_tags, active_negative_prompt,
                                 active_quality_tags, active_style_tags, extract_artist_preset_switch)
    from .scene_shortcuts import DATE, _ALIASES, _NAME, _PIN, _SUIT, pin_axes
    from .tag_cleaner import join_prompt_parts
except ImportError:
    from artist_cfg import active_artist_cfg, active_artist_sampling
    from prompt_background import framing_hidden_outfit_slots
    from prompt_presets import (active_artist_tags, active_negative_prompt,
                                active_quality_tags, active_style_tags, extract_artist_preset_switch)
    from scene_shortcuts import DATE, _ALIASES, _NAME, _PIN, _SUIT, pin_axes
    from tag_cleaner import join_prompt_parts


# Leading command tokens may appear in any order before the visual text,
# so literal dialogue cannot activate direct mode.
_LEADING_FLAG_RE = re.compile(r"^\s*(?:(?:-[sS]\d+|-[rRtT])(?=$|[\s,，;；])[\s,，;；]*)+")
_DIRECT_TOKEN = re.compile(r"(?<!\S)-[tT](?=$|[\s,，;；])")
_R_TOKEN = re.compile(r"(?<!\S)-[rR](?=$|[\s,，;；])")
DIRECT = re.compile(r"^\s*(?:(?:-[sS]\d+|-[rR])\s+)*-[tT](?=$|[\s,，;；])")
_DETAIL = re.compile(rf"[|｜]\s*({_NAME})\s*[:：]")
_QUOTED_TEXT = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"|(?i:\btext\s*[:：])[\s\S]*')


def has_direct_flag(text: str) -> bool:
    """Return True when -T or -t appears as a leading command switch."""
    raw = str(text or "")
    prefix_match = _LEADING_FLAG_RE.match(raw)
    if prefix_match:
        return bool(_DIRECT_TOKEN.search(prefix_match.group(0)))
    return False


def has_mode_conflict(text: str) -> bool:
    """Return True when direct mode (-T/-t) and -r/-R are both requested."""
    raw = str(text or "")
    unquoted = _QUOTED_TEXT.sub(lambda m: " " * len(m[0]), raw)
    return has_direct_flag(raw) and bool(_R_TOKEN.search(unquoted))


def strip_direct_switch(text: str) -> tuple[bool, str]:
    """Strip a single leading -T/-t switch while preserving remaining text."""
    raw = str(text or "")
    prefix_match = _LEADING_FLAG_RE.match(raw)
    if not prefix_match:
        return False, raw.strip()
    prefix = prefix_match.group(0)
    if not _DIRECT_TOKEN.search(prefix):
        return False, raw.strip()
    cleaned_prefix = _DIRECT_TOKEN.sub(" ", prefix, count=1)
    cleaned_prefix = re.sub(r"\s+", " ", cleaned_prefix).strip()
    rest = raw[prefix_match.end():].lstrip()
    if rest.startswith((",", "，", ";", "；")):
        rest = rest[1:].lstrip()
    combined = f"{cleaned_prefix} {rest}".strip() if cleaned_prefix else rest
    return True, combined
_IDENTITY = {
    "千早爱音": "chihaya_anon, pink_hair, long_hair, ahoge, grey_eyes, subtle fang",
    "丰川祥子": "togawa_sakiko, blue_hair, long_hair, yellow_eyes, sidelocks, two_side_up",
}
_DATE_PARTS = {
    "千早爱音": (
        ("upper_body.primary", "grey plaid sleeveless pinafore dress over white long-sleeve collared inner blouse, sleeves down to wrists, buttoned wrist cuffs"),
        ("lower_body.skirt", "grey belt with buckle"),
        ("legwear", "short white socks"),
        ("footwear", "brown loafers"),
    ),
    "丰川祥子": (
        ("hair_accessory", "black hair ribbons"),
        ("upper_body.primary", "1.35::plain white collared dress_shirt::, long_sleeves, buttoned wrist cuffs, thin dark navy ribbon_bowtie at collar"),
        ("lower_body.skirt", "high-waisted calf-length solid plain dark navy pleated_skirt"),
        ("legwear", "bare lower legs, short white crew socks"),
        ("footwear", "black loafers"),
    ),
}


_GENDER_TAG_GIRL = re.compile(r"(?<!\w)(?:\d*\s*girls?|woman|women|female)(?!\w)", re.I)
_GENDER_TAG_BOY = re.compile(r"(?<!\w)(?:\d*\s*boys?|man|men|male)(?!\w)", re.I)


def _infer_actor_subject(raw: dict, canonical: str | None, identity: str, detail: str) -> str:
    explicit = str(raw.get("subject") or "").strip().lower()
    if explicit in {"girl", "boy", "other"}:
        return explicit
    if explicit in {"none", "auto"}:
        return ""
    combined = f"{identity}, {detail}"
    if _GENDER_TAG_BOY.search(combined) and not _GENDER_TAG_GIRL.search(combined):
        return "boy"
    if _GENDER_TAG_GIRL.search(combined) and not _GENDER_TAG_BOY.search(combined):
        return "girl"
    if canonical in DATE:
        return "girl"
    return ""


def _build_count_tag(subjects: list[str]) -> str:
    if not subjects or any(s not in {"girl", "boy"} for s in subjects):
        return ""
    girls = subjects.count("girl")
    boys = subjects.count("boy")
    parts = []
    if girls:
        parts.append("1girl" if girls == 1 else f"{girls}girls")
    if boys:
        parts.append("1boy" if boys == 1 else f"{boys}boys")
    if len(subjects) == 1:
        parts.append("solo")
    return ", ".join(parts)


def _build_studio_actor_rows(studio_actors: list[dict], description: str) -> tuple[list[dict], list[str]]:
    rows = []
    subjects: list[str] = []
    seen_names: set[str] = set()
    for raw in studio_actors:
        if not isinstance(raw, dict):
            raise ValueError("scene_direct_syntax")
        name = str(raw.get("name") or "").strip()
        if not name or name in seen_names:
            raise ValueError("scene_position_ambiguous" if name in seen_names else "scene_direct_syntax")
        seen_names.add(name)
        try:
            x = float(raw.get("x", 50))
            y = float(raw.get("y", 50))
        except (TypeError, ValueError) as exc:
            raise ValueError("scene_position_invalid") from exc
        if not (0 <= x <= 100 and 0 <= y <= 100):
            raise ValueError("scene_position_invalid")
        identity = str(raw.get("identity_tags") or "").strip()
        outfit = str(raw.get("outfit_tags") or "").strip()
        detail = str(raw.get("detail") or "").strip()
        negative = str(raw.get("negative_prompt") or "").strip()
        canonical = _ALIASES.get(re.sub(r"[\s_-]", "", name.casefold()))
        if not identity and canonical in _IDENTITY:
            identity = _IDENTITY[canonical]
        if raw.get("use_date_outfit") and canonical in DATE:
            hidden = framing_hidden_outfit_slots(description + ", " + detail)
            outfit = join_prompt_parts([value for slot, value in _DATE_PARTS[canonical] if slot not in hidden])
            if not negative:
                negative = DATE[canonical].negative
        subject = _infer_actor_subject(raw, canonical, identity, detail)
        subjects.append(subject)
        subject_prefix = subject if subject in {"girl", "boy"} and not re.search(rf"(?<!\w){subject}(?!\w)", f"{identity}, {detail}", re.I) else ""
        parts = [subject_prefix, identity, outfit, detail]
        row_name = str(raw.get("tag_name") or (DATE[canonical].aliases[1] if canonical in DATE else name)).strip()
        rows.append({
            "name": row_name,
            "x": round(x / 100, 4),
            "y": round(y / 100, 4),
            "prompt": join_prompt_parts(parts),
            "negative_prompt": negative,
        })
    if not rows:
        raise ValueError("scene_direct_syntax")
    return rows, subjects


def _strip_studio_controls(body: str) -> str:
    """Strip leading pin/outfit tokens and trailing | name: detail blocks for studio payloads."""
    text = body.strip()
    while text:
        pair = text.split(maxsplit=1)
        word = pair[0]
        if _PIN.fullmatch(word) or _SUIT.fullmatch(word) or re.fullmatch(r"[^@\s|｜]+[@＠]\d{1,3}(?:\.\d+)?(?:[,，]\d{1,3}(?:\.\d+)?)?", word):
            text = pair[1].strip() if len(pair) > 1 else ""
        else:
            break
    if "|" in text or "｜" in text:
        text = re.split(r"[|｜]\s*[^:：|｜]{1,30}\s*[:：]", text, maxsplit=1)[0].strip()
    return text


def direct_plan(text: str, config: dict, *, studio_actors: list[dict] | None = None) -> tuple[str, dict]:
    index, body, error = extract_artist_preset_switch(text, config)
    if error:
        raise ValueError("scene_direct_syntax")
    if has_mode_conflict(body):
        raise ValueError("scene_mode_conflict")
    is_direct, body = strip_direct_switch(body)
    if not is_direct:
        raise ValueError("scene_direct_syntax")
    if studio_actors is not None:
        description = _strip_studio_controls(body)
        rows, subjects = _build_studio_actor_rows(studio_actors, description)
        pins = {r["name"]: {"x": r["x"], "y": r["y"]} for r in rows}
        outfits = [r["name"] for r in rows]
        count_tag = _build_count_tag(subjects)
        result = join_prompt_parts([
            active_quality_tags(config), active_artist_tags(config, index), active_style_tags(config),
            count_tag, description,
        ])
        return result, {
            "nai_direct_mode": True, "nai_r_mode": False,
            "prompt_output_mode": "direct_character_boxes", "prompt_llm_attempt_count": 0,
            "nai_characters": rows, "nai_character_count": len(rows),
            "nai_global_prompt": result, "scene_positions": pins, "scene_outfits": sorted(outfits),
            "negative_prompt": active_negative_prompt(config, index),
            "artist_cfg": active_artist_cfg(config, index),
            "artist_sampling": active_artist_sampling(config, index),
        }
    pins, outfits, both = {}, set(), False
    # Only the leading control words are parsed. Everything after them is literal.
    while body:
        pair = body.split(maxsplit=1)
        word = pair[0]
        match = _PIN.fullmatch(word)
        suit = _SUIT.fullmatch(word)
        if match:
            who = _ALIASES[match["who"]]
            if who in pins:
                raise ValueError("scene_position_ambiguous")
            pins[who] = {"x": .5, "y": .5, **pin_axes(match)}
        elif suit:
            if suit["who"]:
                outfits.add(_ALIASES[suit["who"]])
            else:
                both = True
        else:
            break
        body = pair[1] if len(pair) > 1 else ""
    if not pins or not outfits.issubset(pins) or re.search(rf"(?:{_NAME})[@＠]", body):
        raise ValueError("scene_direct_syntax")
    if both:
        outfits.update(pins)
    fields = _DETAIL.split(body)
    description = fields[0].strip()
    details = {}
    for name, value in zip(fields[1::2], fields[2::2]):
        who = _ALIASES[name]
        if who not in pins or who in details:
            raise ValueError("scene_direct_syntax")
        details[who] = value.strip()
    rows = []
    for who, xy in pins.items():
        detail = details.get(who, "")
        parts = ["girl", _IDENTITY[who]]
        if who in outfits:
            hidden = framing_hidden_outfit_slots(description + ", " + detail)
            parts.extend(value for slot, value in _DATE_PARTS[who] if slot not in hidden)
        rows.append({
            "name": DATE[who].aliases[1], **xy,
            "prompt": join_prompt_parts([*parts, detail]),
            "negative_prompt": DATE[who].negative if who in outfits else "",
        })
    result = join_prompt_parts([
        active_quality_tags(config), active_artist_tags(config, index), active_style_tags(config),
        "1girl, solo" if len(rows) == 1 else "2girls", "bang_dream!", description,
    ])
    return result, {
        "nai_direct_mode": True, "nai_r_mode": False,
        "prompt_output_mode": "direct_character_boxes", "prompt_llm_attempt_count": 0,
        "nai_characters": rows, "nai_character_count": len(rows),
        "nai_global_prompt": result, "scene_positions": pins, "scene_outfits": sorted(outfits),
        "negative_prompt": active_negative_prompt(config, index),
        "artist_cfg": active_artist_cfg(config, index),
        "artist_sampling": active_artist_sampling(config, index),
    }
