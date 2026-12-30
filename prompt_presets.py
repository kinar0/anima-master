from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:
    from .nai_text import split_nai_text_tail
    from .tag_cleaner import join_prompt_parts
except ImportError:  # pragma: no cover - direct script-style imports.
    from nai_text import split_nai_text_tail
    from tag_cleaner import join_prompt_parts

DEFAULT_QUALITY_TAGS = "masterpiece, best quality, score_7, safe,"
DEFAULT_NEGATIVE_PROMPT = (
    "worst quality, low quality, score_1, score_2, score_3, artist name"
)
DEFAULT_CHARACTER_TAGS = ""
FIXED_CHARACTER_TAGS: dict[str, str] = {}
DEFAULT_ARTIST_TAGS = ""
LEGACY_HIDDEN_STYLE_KEYS = ("default_style_enabled", "default_style_name")
CHIYO_PRESET_ALIASES = {"chiyo", "chiyo_preset", "千代", "千代预设", "千代配置"}
CHIYO_CHARACTER_NAME = "狐莉"
CHIYO_CHARACTER_TAGS = (
    "1girl, solo, fox girl, (fox ears, inner ear hair), "
    "(white hair, medium hair, hair ornament, hair between eyes), "
    "(heterochromia, ice blue eye and amber eye), fang, black choker,"
)
CHIYO_ARTIST_TAGS = (
    "@yukisiannn, @kani biimu, @ixy, @shnva, @shiromochi sakura, @stmast,"
)
CHIYO_TURBO_ARTIST_TAGS = (
    "@yukisiannn, @kani biimu, @ixy, @shnva, @shiromochi sakura, @stmast, "
    "anime coloring, official art, clean lineart, delicate lineart, "
    "soft cel shading, subtle gradient shading, refined details, "
    "delicate facial features, detailed eyes, crisp silhouette,"
)
# Artist preset name. Renamed from "\u5343\u4ee3\u98ce\u683c" to "\u5343\u4ee3base" when the Chiyo
# family gained multiple profiles; the old names stay in the legacy tuple so
# existing configs keep resolving to the current preset.
CHIYO_ARTIST_PRESET_NAME = "\u5343\u4ee3base"
CHIYO_TURBO_ARTIST_PRESET_NAME = "\u5343\u4ee3turbo"
CHIYO_ARTIST_LEGACY_PRESET_NAMES = (
    "\u5343\u4ee3\u98ce\u683c",
    "\u5343\u4ee3\u753b\u98ce",
)

# Chiyo preset profiles. "base" keeps the long-standing behaviour; other
# profiles only declare what they change on top of it.
CHIYO_PROFILE_BASE = "base"
CHIYO_PROFILE_AESTHETIC = "aesthetic"
CHIYO_PROFILE_TURBO = "turbo"
# Disabled is represented by the empty string so truthiness means "a profile is
# active". Keep this empty, or `_is_chiyo_enabled` would report off as enabled.
CHIYO_PROFILE_OFF = ""
CHIYO_DEFAULT_PROFILE = CHIYO_PROFILE_BASE
CHIYO_BASE_CONFIG_SNAPSHOT_KEY = "chiyo_preset_base_snapshot"
CHIYO_VISIBLE_OVERRIDE_KEYS = (
    "unet_name",
    "clip_name",
    "vae_name",
    "steps",
    "cfg",
    "sampler_name",
    "scheduler",
    "quality_prefix",
    "negative_prompt",
    "custom_workflow_enabled",
    "custom_workflow_path",
    "custom_workflow_override_parameters",
)

# Config values accepted for each profile, so hand-edited configs keep working.
CHIYO_PROFILE_ALIASES: dict[str, str] = {
    "base": CHIYO_PROFILE_BASE,
    "chiyo": CHIYO_PROFILE_BASE,
    "\u5343\u4ee3base": CHIYO_PROFILE_BASE,
    "\u5343\u4ee3\u98ce\u683c": CHIYO_PROFILE_BASE,
    "\u5343\u4ee3\u753b\u98ce": CHIYO_PROFILE_BASE,
    "aesthetic": CHIYO_PROFILE_AESTHETIC,
    "\u5343\u4ee3aesthetic": CHIYO_PROFILE_AESTHETIC,
    "turbo": CHIYO_PROFILE_TURBO,
    "chiyo turbo": CHIYO_PROFILE_TURBO,
    "chiyo_turbo": CHIYO_PROFILE_TURBO,
    "\u5343\u4ee3turbo": CHIYO_PROFILE_TURBO,
    "off": CHIYO_PROFILE_OFF,
    "none": CHIYO_PROFILE_OFF,
    "": CHIYO_PROFILE_OFF,
}

# Per-profile config overrides applied by `apply_config_preset`.
#
# `quality_prefix` needs the companion `preset_suppress_quality` flag because
# prompt_builder.py falls back to DEFAULT_QUALITY_TAGS on an empty string.
# `negative_prompt` needs no such flag: the subprocess reads it with
# `config.get("negative_prompt", default)`, which returns the empty string
# when the key is present, so persisting "" is enough to disable it.
CHIYO_PROFILES: dict[str, dict[str, Any]] = {
    CHIYO_PROFILE_BASE: {
        "unet_name": "anima_baseV10.safetensors",
        "cfg": 5.0,
        "preset_suppress_quality": False,
    },
    CHIYO_PROFILE_AESTHETIC: {
        "unet_name": "anima_aestheticV11.safetensors",
        "cfg": 3.0,
        "quality_prefix": "",
        "negative_prompt": "",
        "preset_suppress_quality": True,
    },
    CHIYO_PROFILE_TURBO: {
        "unet_name": "anima_baseV10.safetensors",
        "clip_name": "qwen_3_06b_base.safetensors",
        "vae_name": "qwen_image_vae.safetensors",
        "steps": 10,
        "cfg": 1.0,
        "sampler_name": "euler",
        "scheduler": "simple",
        "custom_workflow_enabled": True,
        "custom_workflow_path": ("variants/turbo/workflows/comfyui_00051_api.json"),
        "custom_workflow_override_parameters": False,
        "low_cfg_harness_enabled": True,
        "preset_suppress_quality": False,
    },
}
CHIYO_PROFILE_DISPLAY_NAMES: dict[str, str] = {
    CHIYO_PROFILE_BASE: "\u5343\u4ee3base",
    CHIYO_PROFILE_AESTHETIC: "\u5343\u4ee3aesthetic",
    CHIYO_PROFILE_TURBO: "\u5343\u4ee3turbo",
    CHIYO_PROFILE_OFF: "\u672a\u542f\u7528",
}
SENSUAL_MARKERS = (
    "ɬ",
    "色气",
    "涩气",
    "擦边",
    "边界感",
    "性感",
    "诱惑",
    "魅惑",
    "妖艳",
    "撩人",
    "暧昧",
    "挑逗",
    "诱人",
    "透明",
    "透视",
    "黑纱",
    "薄纱",
    "蕾丝",
    "吊带",
    "紧身",
    "露肩",
    "绝对领域",
    "小恶魔",
    "non-r18",
    "non r18",
    "suggestive",
    "seductive",
    "sexy",
    "sensual",
    "alluring",
    "see-through",
    "sheer",
    "transparent",
    "lace",
    "garter",
    "teasing",
)

RAW_PREFIXES = (
    "原样",
    "原样tags",
    "原样tag",
    "原样 tags",
    "原样 tag",
    "直接画",
    "直接出图",
    "直接生图",
    "直接tags",
    "直接tag",
    "直接 tags",
    "直接 tag",
    "不优化",
    "无优化",
    "无优化tags",
    "无优化tag",
    "无优化 tags",
    "无优化 tag",
    "不要优化",
    "跳过优化",
    "跳过提示词优化",
    "raw tags",
    "raw tag",
    "raw",
    "no optimize",
    "no optimization",
    "不用优化",
)

NO_STYLE_MARKERS = (
    "不用我的风格",
    "不要我的风格",
    "不使用我的风格",
    "不要画师词",
    "不用画师词",
    "不加画师词",
    "no artist",
    "no artist tags",
)

NO_CHARACTER_MARKERS = (
    "不要固定角色",
    "不用固定角色",
    "no fixed character",
)


def apply_config_preset(config: dict[str, Any]) -> dict[str, Any]:
    """Return a config copy with an optional user-facing preset applied."""
    result = dict(config or {})
    result.pop(CHIYO_BASE_CONFIG_SNAPSHOT_KEY, None)
    for key in LEGACY_HIDDEN_STYLE_KEYS:
        result.pop(key, None)
    profile = resolve_chiyo_profile(result)
    result.pop("chiyo_preset_enabled", None)
    result.pop("preset_profile", None)
    result.pop("preset_suppress_quality", None)
    result["chiyo_preset"] = profile
    if not profile:
        return result

    # Profile overrides win over the incoming config on purpose: keys such as
    # `unet_name` and `cfg` always carry a schema default, so a
    # "keep the user value" merge would make the override dead code.
    for key, value in CHIYO_PROFILES.get(profile, {}).items():
        result[key] = value
    preset_artist_name = (
        CHIYO_TURBO_ARTIST_PRESET_NAME
        if profile == CHIYO_PROFILE_TURBO
        else CHIYO_ARTIST_PRESET_NAME
    )
    preset_artist_tags = (
        CHIYO_TURBO_ARTIST_TAGS if profile == CHIYO_PROFILE_TURBO else CHIYO_ARTIST_TAGS
    )
    result["default_artist_tags"] = _install_preset_artist_block(
        result.get("default_artist_tags"), preset_artist_tags
    )
    presets = _normalize_chiyo_artist_presets(artist_presets(result))
    presets.setdefault(CHIYO_ARTIST_PRESET_NAME, CHIYO_ARTIST_TAGS)
    if profile == CHIYO_PROFILE_TURBO:
        presets.setdefault(CHIYO_TURBO_ARTIST_PRESET_NAME, CHIYO_TURBO_ARTIST_TAGS)
    result["artist_presets"] = presets
    active_artist = str(result.get("active_artist_preset") or "").strip()
    if active_artist in CHIYO_ARTIST_LEGACY_PRESET_NAMES:
        result["active_artist_preset"] = preset_artist_name
    elif active_artist in {
        CHIYO_ARTIST_PRESET_NAME,
        CHIYO_TURBO_ARTIST_PRESET_NAME,
    }:
        result["active_artist_preset"] = preset_artist_name
    elif not active_artist:
        result["active_artist_preset"] = preset_artist_name
    fixed_characters = fixed_character_tags(result)
    fixed_characters.setdefault(CHIYO_CHARACTER_NAME, CHIYO_CHARACTER_TAGS)
    result["fixed_characters"] = fixed_characters
    return result


def maybe_materialize_chiyo_preset(
    config: Any,
    *,
    base_config: dict[str, Any] | None = None,
    snapshot_path: Path | None = None,
) -> dict[str, Any]:
    """Persist visible Chiyo preset fields back into plugin config when enabled.

    Args:
        config: Original AstrBot config object or plain dict.
        base_config: Effective config snapshot that should drive this load cycle.
        snapshot_path: Plugin-data JSON file used to preserve base field values.

    Returns:
        The normalized visible config used for the current plugin load.
    """
    current = dict(base_config if base_config is not None else config or {})
    persisted = dict(config or {}) if hasattr(config, "save_config") else current
    updated = dict(current)
    for key in LEGACY_HIDDEN_STYLE_KEYS:
        updated.pop(key, None)

    profile = resolve_chiyo_profile(current)
    updated["chiyo_preset"] = profile
    updated.pop("chiyo_preset_enabled", None)
    updated.pop("preset_profile", None)
    updated.pop("preset_suppress_quality", None)

    snapshot_value = current.get(CHIYO_BASE_CONFIG_SNAPSHOT_KEY)
    snapshot = dict(snapshot_value) if isinstance(snapshot_value, dict) else {}
    if not snapshot and snapshot_path is not None and snapshot_path.exists():
        try:
            loaded_snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            if isinstance(loaded_snapshot, dict):
                snapshot = loaded_snapshot
        except (OSError, ValueError, TypeError):
            snapshot = {}
    updated.pop(CHIYO_BASE_CONFIG_SNAPSHOT_KEY, None)
    if profile:
        if not snapshot:
            snapshot = {
                key: current[key]
                for key in CHIYO_VISIBLE_OVERRIDE_KEYS
                if key in current
            }
        if snapshot_path is None:
            updated[CHIYO_BASE_CONFIG_SNAPSHOT_KEY] = snapshot
        else:
            snapshot_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = snapshot_path.with_suffix(snapshot_path.suffix + ".tmp")
            temporary_path.write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary_path.replace(snapshot_path)
        for key in CHIYO_VISIBLE_OVERRIDE_KEYS:
            if key in snapshot:
                updated[key] = snapshot[key]
        for key, value in CHIYO_PROFILES.get(profile, {}).items():
            if key in CHIYO_VISIBLE_OVERRIDE_KEYS:
                updated[key] = value
    elif isinstance(snapshot_value, dict):
        for key in CHIYO_VISIBLE_OVERRIDE_KEYS:
            if key in snapshot:
                updated[key] = snapshot[key]
        updated.pop(CHIYO_BASE_CONFIG_SNAPSHOT_KEY, None)
        if snapshot_path is not None:
            snapshot_path.unlink(missing_ok=True)
    elif snapshot:
        for key in CHIYO_VISIBLE_OVERRIDE_KEYS:
            if key in snapshot:
                updated[key] = snapshot[key]
        if snapshot_path is not None:
            snapshot_path.unlink(missing_ok=True)

    if _is_chiyo_enabled(current):
        preset_artist_name = (
            CHIYO_TURBO_ARTIST_PRESET_NAME
            if profile == CHIYO_PROFILE_TURBO
            else CHIYO_ARTIST_PRESET_NAME
        )
        preset_artist_tags = (
            CHIYO_TURBO_ARTIST_TAGS
            if profile == CHIYO_PROFILE_TURBO
            else CHIYO_ARTIST_TAGS
        )
        updated["default_artist_tags"] = _install_preset_artist_block(
            updated.get("default_artist_tags"),
            preset_artist_tags,
        )
        presets = _normalize_chiyo_artist_presets(artist_presets(updated))
        presets.setdefault(CHIYO_ARTIST_PRESET_NAME, CHIYO_ARTIST_TAGS)
        if profile == CHIYO_PROFILE_TURBO:
            presets.setdefault(
                CHIYO_TURBO_ARTIST_PRESET_NAME,
                CHIYO_TURBO_ARTIST_TAGS,
            )
        updated["artist_presets"] = [f"{name}={tags}" for name, tags in presets.items()]
        active_artist = str(updated.get("active_artist_preset") or "").strip()
        if active_artist in CHIYO_ARTIST_LEGACY_PRESET_NAMES:
            updated["active_artist_preset"] = preset_artist_name
        elif active_artist in {
            CHIYO_ARTIST_PRESET_NAME,
            CHIYO_TURBO_ARTIST_PRESET_NAME,
        }:
            updated["active_artist_preset"] = preset_artist_name
        elif not active_artist:
            updated["active_artist_preset"] = preset_artist_name
        fixed_characters = fixed_character_tags(updated)
        fixed_characters.setdefault(CHIYO_CHARACTER_NAME, CHIYO_CHARACTER_TAGS)
        updated["fixed_characters"] = [
            f"{name}={tags}" for name, tags in fixed_characters.items()
        ]

    if hasattr(config, "save_config") and updated != persisted:
        config.save_config(replace_config=updated)
    return updated


def _install_preset_artist_block(existing: Any, addition: str) -> str:
    """Install a built-in block once; never split or edit the user's block."""
    value = str(existing or "")
    if value.endswith(addition):
        return value
    return join_prompt_parts([value, addition])


def merge_tag_text(existing: Any, addition: str) -> str:
    """Append the supplied blocks without parsing, rewriting or deduplicating."""
    return join_prompt_parts([str(existing or ""), addition])


def resolve_chiyo_profile(config: dict[str, Any]) -> str:
    """Return the selected Chiyo profile id, or an empty string when disabled.

    Accepts the current `chiyo_preset` selector, the legacy
    `chiyo_preset_enabled` boolean, and legacy `preset_profile` aliases so old
    configs keep working after the single-switch design was replaced by a
    multi-profile selector.

    Args:
        config: Plugin configuration mapping.

    Returns:
        A key of `CHIYO_PROFILES` (`base`, `aesthetic`, or `turbo`), or `""`
        when no Chiyo profile is active.
    """
    selector = str(config.get("chiyo_preset") or "").strip()
    if selector:
        resolved = CHIYO_PROFILE_ALIASES.get(selector.lower())
        if resolved is not None:
            return resolved
        if selector in CHIYO_PROFILE_ALIASES:
            return CHIYO_PROFILE_ALIASES[selector]
        if selector.lower() in CHIYO_PROFILES:
            return selector.lower()
        # Unknown non-empty selector: treat as disabled rather than guessing.
        return ""
    if "chiyo_preset_enabled" in config:
        return CHIYO_DEFAULT_PROFILE if config.get("chiyo_preset_enabled") else ""
    preset = str(config.get("preset_profile") or "").strip()
    if not preset:
        return ""
    return CHIYO_PROFILE_ALIASES.get(
        preset.lower(), CHIYO_PROFILE_ALIASES.get(preset, "")
    )


def chiyo_profile_display_name(config: dict[str, Any]) -> str:
    """Return the human-readable name of the active Chiyo profile.

    Args:
        config: Plugin configuration mapping.

    Returns:
        A display label such as `千代base`, `千代aesthetic`, `千代turbo`, or
        `未启用`.
    """
    profile = resolve_chiyo_profile(config)
    return CHIYO_PROFILE_DISPLAY_NAMES.get(
        profile, CHIYO_PROFILE_DISPLAY_NAMES[CHIYO_PROFILE_OFF]
    )


def _is_chiyo_enabled(config: dict[str, Any]) -> bool:
    return bool(resolve_chiyo_profile(config))


def _normalize_chiyo_artist_presets(presets: dict[str, str]) -> dict[str, str]:
    """Merge legacy Chiyo artist preset names into the current name."""
    source = dict(presets or {})
    current = source.get(CHIYO_ARTIST_PRESET_NAME, "").strip()
    for legacy_name in CHIYO_ARTIST_LEGACY_PRESET_NAMES:
        legacy = source.get(legacy_name, "").strip()
        if legacy and not current:
            current = legacy
    has_current_slot = CHIYO_ARTIST_PRESET_NAME in source
    result: dict[str, str] = {}
    inserted_current = False
    for name, value in source.items():
        if name in CHIYO_ARTIST_LEGACY_PRESET_NAMES:
            if not has_current_slot and not inserted_current and current:
                result[CHIYO_ARTIST_PRESET_NAME] = current
                inserted_current = True
            continue
        if name == CHIYO_ARTIST_PRESET_NAME:
            if current:
                result[CHIYO_ARTIST_PRESET_NAME] = current
                inserted_current = True
            continue
        result[name] = value
    if current and not inserted_current:
        result[CHIYO_ARTIST_PRESET_NAME] = current
    return result


def artist_presets(config: dict[str, Any]) -> dict[str, str]:
    """Return configured artist tag presets keyed by preset name."""
    presets: dict[str, str] = {}
    configured = config.get("artist_presets")
    if isinstance(configured, dict):
        for name, tags in configured.items():
            name_text = str(name or "").strip()
            tags_text = str(tags or "")
            if name_text and tags_text.strip():
                presets[name_text] = tags_text
    elif isinstance(configured, list):
        for item in configured:
            text = str(item or "")
            if not text:
                continue
            candidates = [
                (text.find(separator), separator)
                for separator in ("=", "＝", "：", ":")
                if separator in text
            ]
            if not candidates:
                continue
            _, separator = min(candidates)
            name, tags = text.split(separator, 1)
            name_text = name.strip()
            tags_text = tags
            if name_text and tags_text.strip():
                presets[name_text] = tags_text
    return presets


def freeze_legacy_sorted_artist_presets_once(
    raw_config: dict[str, Any],
    *,
    marker_path: Path,
) -> tuple[dict[str, Any], bool]:
    """Sort pre-existing artist presets by name once before using insertion order."""
    updated = dict(raw_config or {})
    if marker_path.exists():
        return updated, False
    presets = artist_presets(updated)
    if presets:
        updated["artist_presets"] = [
            f"{name}={presets[name]}" for name in sorted(presets)
        ]
    return updated, True


def write_artist_presets_order_marker(marker_path: Path, count: int) -> None:
    """Record that existing artist presets have been frozen in their sorted order."""
    marker_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = marker_path.with_suffix(marker_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(
            {"frozen_sorted_order": True, "count": int(count)},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary_path.replace(marker_path)


def active_artist_preset_name(config: dict[str, Any]) -> str:
    """Return the configured active artist preset name, if valid."""
    name = str(config.get("active_artist_preset") or "").strip()
    if name and name in artist_presets(config):
        return name
    return ""


def active_quality_tags(config: dict[str, Any]) -> str:
    """Return the effective positive quality prefix for the active preset."""
    if config.get("preset_suppress_quality"):
        return ""
    return str(config.get("quality_prefix") or DEFAULT_QUALITY_TAGS)


def active_negative_prompt(
    config: dict[str, Any], preset_index: int | None = None
) -> str:
    """Select a group's complete negative prompt, falling back to the default."""
    name = active_artist_preset_name(config)
    if preset_index is not None:
        entries = artist_preset_list(config)
        if not 1 <= preset_index <= len(entries):
            name = ""
        elif str(config.get("default_artist_tags") or "").strip() and preset_index == 1:
            name = ""
        else:
            name = entries[preset_index - 1][0]
    negatives = artist_presets(
        {"artist_presets": config.get("artist_negative_prompts")}
    )
    if name in negatives:
        return negatives[name]
    return str(config.get("negative_prompt", DEFAULT_NEGATIVE_PROMPT))


def artist_preset_list(config: dict[str, Any]) -> list[tuple[str, str]]:
    """Return ordered artist entries matching the display list order.

    The default artist tags (when non-empty) come first, followed by saved
    presets in insertion order. This mirrors the ``/anm 查看画师组`` listing and
    is used to resolve the ``-sN`` switch where N is 1-based.
    """
    entries: list[tuple[str, str]] = []
    default_tags = str(config.get("default_artist_tags") or DEFAULT_ARTIST_TAGS)
    if default_tags.strip():
        entries.append(("默认", default_tags))
    presets = artist_presets(config)
    entries.extend(presets.items())
    return entries


def active_artist_tags(
    config: dict[str, Any], preset_index: int | None = None
) -> str:
    """Return artist tags currently used for prompt composition.

    When ``preset_index`` (1-based) is given, return the Nth artist string
    from the display-ordered artist list instead of the enabled preset.
    Out-of-range indexes resolve to an empty string.
    """
    if preset_index is not None:
        entries = artist_preset_list(config)
        if 1 <= preset_index <= len(entries):
            return entries[preset_index - 1][1]
        return ""
    presets = artist_presets(config)
    name = str(config.get("active_artist_preset") or "").strip()
    if name and name in presets:
        return presets[name]
    return str(config.get("default_artist_tags") or DEFAULT_ARTIST_TAGS)


_ARTIST_PRESET_SWITCH_RE = re.compile(
    r"(?<!\S)-[sS](?P<index>\d+)(?=$|\s|[，,；;:：])"
)


def extract_artist_preset_switch(
    prompt: str, config: dict[str, Any]
) -> tuple[int | None, str, str | None]:
    """Extract a ``-sN`` / ``-SN`` artist preset switch from prompt text.

    The switch is detected as a standalone token (leading word boundary) and
    cleaned away from the prompt, mirroring the existing size-switch handling.

    Returns:
        Tuple of (1-based preset index, cleaned prompt, user-facing error).
    """
    text = str(prompt or "").strip()
    visual, _ = split_nai_text_tail(text)
    match = _ARTIST_PRESET_SWITCH_RE.search(visual)
    if not match:
        return None, text, None
    raw_index = match.group("index")
    index = int(raw_index)
    cleaned = (text[: match.start()] + " " + text[match.end() :]).strip()
    # Consume only the delimiter belonging to the removed command switch.
    if not text[:match.start()].strip():
        cleaned = text[match.end():].lstrip()
        if cleaned.startswith((",", "，", ";", "；", ":", "：")):
            cleaned = cleaned[1:].lstrip()
    if index < 1:
        return None, cleaned, f"画师组序号 {raw_index} 无效，应为正整数。"
    entries = artist_preset_list(config)
    if not entries:
        return None, cleaned, "当前没有可用的画师串（默认画师 tags 未配置且无已保存画师组）。"
    if index > len(entries):
        names = "、".join(name for name, _ in entries)
        return (
            None,
            cleaned,
            f"画师组序号 {index} 越界：当前共 {len(entries)} 个画师串（{names}）。",
        )
    return index, cleaned, None


def style_presets(config: dict[str, Any]) -> dict[str, str]:
    """Return configured style tag presets keyed by preset name."""
    presets: dict[str, str] = {}
    configured = config.get("style_presets")
    if isinstance(configured, dict):
        for name, tags in configured.items():
            name_text = str(name or "").strip()
            tags_text = str(tags or "")
            if name_text and tags_text.strip():
                presets[name_text] = tags_text
    elif isinstance(configured, list):
        for item in configured:
            text = str(item or "")
            if not text:
                continue
            candidates = [
                (text.find(separator), separator)
                for separator in ("=", "＝", "：", ":")
                if separator in text
            ]
            if not candidates:
                continue
            _, separator = min(candidates)
            name, tags = text.split(separator, 1)
            name_text = name.strip()
            tags_text = tags
            if name_text and tags_text.strip():
                presets[name_text] = tags_text
    return presets


def active_style_preset_name(config: dict[str, Any]) -> str:
    """Return the configured active style preset name, if valid."""
    name = str(config.get("active_style_preset") or "").strip()
    if name and name in style_presets(config):
        return name
    return ""


def active_style_tags(config: dict[str, Any]) -> str:
    """Return style tags currently used for prompt composition."""
    presets = style_presets(config)
    name = str(config.get("active_style_preset") or "").strip()
    if name and name in presets:
        return presets[name]
    return str(config.get("style_tags") or "")


def fixed_character_tags(config: dict[str, Any]) -> dict[str, str]:
    """Return built-in and user-configured fixed character tags."""
    characters = {name: str(tags) for name, tags in FIXED_CHARACTER_TAGS.items()}
    configured = config.get("fixed_characters")
    if isinstance(configured, dict):
        for name, tags in configured.items():
            name_text = str(name or "").strip()
            tags_text = str(tags or "")
            if name_text and tags_text.strip():
                characters[name_text] = tags_text
    elif isinstance(configured, list):
        for item in configured:
            text = str(item or "")
            if not text:
                continue
            candidates = [
                (text.find(separator), separator)
                for separator in ("=", "＝", "：", ":")
                if separator in text
            ]
            if not candidates:
                continue
            _, separator = min(candidates)
            name, tags = text.split(separator, 1)
            name_text = name.strip()
            tags_text = tags
            if name_text and tags_text.strip():
                characters[name_text] = tags_text
    return characters


def selected_fixed_character(
    prompt: str, config: dict[str, Any]
) -> tuple[str, str] | None:
    """Return the explicitly requested fixed character, if any."""
    matches = mentioned_fixed_characters(prompt, config)
    return next(iter(matches.items()), None)


def mentioned_fixed_characters(
    prompt: str, config: dict[str, Any]
) -> dict[str, str]:
    """Return every locally saved character explicitly mentioned by the user.

    Values are intentionally left untouched.  Character entries are commonly
    authored in chat and may mix a Danbooru name with natural-language identity
    descriptions; the prompt LLM is better suited to interpret that text than a
    strict tag parser.
    """
    text = str(prompt or "")
    text_lower = text.lower()
    if any(marker.lower() in text_lower for marker in NO_CHARACTER_MARKERS):
        return {}

    return {
        name: tags
        for name, tags in fixed_character_tags(config).items()
        if name and name in text
    }


def strip_raw_prefix(prompt: str) -> tuple[bool, str]:
    """Strip raw-mode prefixes from a prompt.

    Args:
        prompt: User prompt.

    Returns:
        Pair of raw-mode flag and stripped prompt text.
    """
    text = str(prompt or "").strip()
    lowered = text.lower()
    for prefix in RAW_PREFIXES:
        if lowered.startswith(prefix.lower()):
            return True, text[len(prefix) :].lstrip()
    return False, text


def wants_default_style(prompt: str, default: bool = True) -> bool:
    """Return whether default style tags should be applied."""
    text = str(prompt or "").lower()
    if any(marker.lower() in text for marker in NO_STYLE_MARKERS):
        return False
    return default


def wants_sensual_mode(prompt: str, config: dict[str, Any]) -> bool:
    """Return whether prompt should get extra expressive visual language."""
    if not bool(config.get("sensual_mode_enabled", True)):
        return False
    text = str(prompt or "").lower()
    configured = config.get("sensual_mode_markers")
    markers = SENSUAL_MARKERS
    if isinstance(configured, list) and configured:
        markers = tuple(str(item).lower() for item in configured if str(item).strip())
    return any(marker.lower() in text for marker in markers)


def looks_like_danbooru_tags(text: str) -> bool:
    """Return whether text resembles a comma-separated Danbooru tag stream."""
    values = [part.strip() for part in str(text or "").split(",") if part.strip()]
    if len(values) < 2:
        return False
    tag_like_count = sum(value.isascii() for value in values)
    if tag_like_count == len(values):
        return True
    return len(values) >= 6 and tag_like_count / len(values) >= 0.8
