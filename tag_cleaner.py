from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable

DEFAULT_MAX_CONTENT_TAGS = 65

QUALITY_BLOCKLIST = {
    "masterpiece",
    "best quality",
    "score 7",
    "score 6",
    "score 5",
    "score 4",
    "score 3",
    "score 2",
    "score 1",
    "safe",
    "worst quality",
    "low quality",
    "artist name",
}

CHARACTER_BLOCKLIST = {
    "1 girl",
    "1girl",
    "solo",
}

CHARACTER_IDENTITY_EXACT_BLOCKLIST = {
    "girl",
    "boy",
    "child",
    "teenager",
    "young adult",
    "adult",
    "mature",
    "loli",
    "shota",
    "petite",
    "aged down",
    "age regression",
    "vampire",
    "angel",
    "demon",
    "fox girl",
    "cat girl",
    "animal girl",
    "ahoge",
    "bangs",
    "blunt bangs",
    "sidelocks",
    "hair between eyes",
    "long hair",
    "short hair",
    "medium hair",
    "very long hair",
    "twintails",
    "low twintails",
    "braids",
    "side braid",
    "ponytail",
    "side ponytail",
    "one side up",
    "hair bun",
    "double bun",
    "heterochromia",
    "blue eyes",
    "red eyes",
    "green eyes",
    "pink eyes",
    "purple eyes",
    "yellow eyes",
    "golden eyes",
    "grey eyes",
    "gray eyes",
    "brown eyes",
    "black eyes",
    "black hair",
    "brown hair",
    "blonde hair",
    "white hair",
    "silver hair",
    "blue hair",
    "red hair",
    "pink hair",
    "purple hair",
    "green hair",
    "grey hair",
    "gray hair",
    "fox ears",
    "cat ears",
    "animal ears",
    "pointed ears",
    "tail",
    "fox tail",
    "cat tail",
    "wings",
    "angel wings",
    "demon wings",
    "horns",
    "halo",
    "fang",
    "freckles",
}

CHARACTER_IDENTITY_PATTERNS = (
    re.compile(
        r"\b(?:black|brown|blonde|white|silver|blue|red|pink|purple|green|grey|gray|orange|gold|golden|light|dark|ice blue|silver white)\s+hair\b"
    ),
    re.compile(
        r"\b(?:black|brown|blue|red|pink|purple|green|grey|gray|gold|golden|light|dark|ice blue|amber)\s+eyes?\b"
    ),
    re.compile(r"\b(?:ears?|tail|wings?|horns?|halo|fangs?|heterochromia)\b"),
    re.compile(r"\b(?:vampire|angel|demon|fox girl|cat girl|animal girl)\b"),
    re.compile(
        r"\b(?:loli|shota|teenager|young adult|adult|mature|aged down|age regression)\b"
    ),
)

MULTI_CHARACTER_BLOCKLIST = {
    "2girls",
    "3girls",
    "4girls",
    "5girls",
    "6+girls",
    "multiple girls",
    "2boys",
    "3boys",
    "4boys",
    "5boys",
    "6+boys",
    "multiple boys",
    "multiple people",
    "crowd",
    "group",
    "background characters",
    "extra girl",
    "extra person",
    "clone",
    "duplicate",
    "twins",
    # Futa pair tags encode a two-person relationship, not a lone futa
    # identity.  They must be dropped from single-character content streams
    # exactly like `2girls`, while `futanari` / `1futanari` (a lone futa)
    # stay in the identity path and are never filtered here.
    "futa with female",
    "futa with male",
    "female with futa",
    "female with futanari",
    "male with futa",
    "male with futanari",
}

NON_VISUAL_TAGS = {
    "holding nothing",
}

NAI_EMPHASIS_TOKEN_RE = re.compile(
    r"(?<![\\\w.])(?P<weight>[-+]?(?:\d+(?:\.\d*)?|\.\d+))::|(?<!\\)::"
)


def _nai_emphasis_spans(text: str) -> list[tuple[int, int]]:
    """Locate complete numeric emphasis groups, including nested groups."""
    stack: list[int] = []
    spans: list[tuple[int, int]] = []
    for token in NAI_EMPHASIS_TOKEN_RE.finditer(text):
        if token.group("weight") is not None:
            stack.append(token.start())
        elif stack:
            start = stack.pop()
            if not stack:
                spans.append((start, token.end()))
    return spans


def split_outside_nai_emphasis(text: str, separators: str = r",") -> list[str]:
    """Split a stream without changing commas or scope inside NAI weights."""
    spans = iter(_nai_emphasis_spans(text))
    span = next(spans, None)
    parts: list[str] = []
    start = 0
    for separator in re.finditer(separators, text):
        while span is not None and separator.start() >= span[1]:
            span = next(spans, None)
        if span is not None and span[0] <= separator.start() < span[1]:
            continue
        parts.append(text[start:separator.start()])
        start = separator.end()
    parts.append(text[start:])
    return parts


def split_tags(text: str) -> list[str]:
    """Split mixed LLM output into tag-like fragments."""
    cleaned = str(text or "")
    # LLMs sometimes wrap the whole stream in a Markdown fence.  Remove the
    # fence and its optional language label, not the tag content inside it.
    cleaned = re.sub(r"```(?:[a-z0-9_+.-]+)?[ \t]*(?:\r?\n)?", "", cleaned, flags=re.I)
    cleaned = re.sub(
        r"^(?:positive|prompt|tags|提示词|正向提示词)\s*[:：]",
        "",
        cleaned.strip(),
        flags=re.I,
    )
    parts = []
    for fragment in split_outside_nai_emphasis(cleaned, r"[,，、;\n]"):
        part = fragment.strip()
        parts.append(part)
    return [part for part in parts if part]


def normalize_tag_key(tag: str) -> str:
    """Normalize a tag for duplicate and blocklist checks."""
    value = str(tag or "").strip().lower()
    if (
        value.startswith("(")
        and value.endswith(")")
        and value.count("(") == 1
        and value.count(")") == 1
    ):
        value = value[1:-1].strip()
    value = re.sub(r":\s*[\d.]+$", "", value)
    # Matching may treat underscores and spaces alike; this key is never
    # rendered back into the supplied prompt text.
    value = value.replace("_", " ")
    value = re.sub(r"\s+", " ", value)
    return value


def _strip_wrapping_brackets(text: str) -> str:
    value = str(text or "").strip()
    pairs = {"(": ")", "[": "]", "{": "}"}
    changed = True
    while changed and len(value) >= 2:
        changed = False
        left = value[0]
        right = pairs.get(left)
        if right and value.endswith(right):
            value = value[1:-1].strip()
            changed = True
    return value


def canonical_tag_text(tag: str) -> str:
    """Compatibility entry point: preserve supplied spelling and syntax."""
    return str(tag or "")


def display_tag_text(tag: str) -> str:
    """Preserve supplied text; rendering must not rewrite prompt syntax."""
    return str(tag or "")


def is_character_identity_tag(key: str) -> bool:
    """Return whether a tag describes a fixed character's identity/body."""
    compact = normalize_tag_key(key).replace("_", " ")
    if not compact:
        return False
    if compact in CHARACTER_IDENTITY_EXACT_BLOCKLIST:
        return True
    return any(pattern.search(compact) for pattern in CHARACTER_IDENTITY_PATTERNS)


def clean_content_tags(
    text: str,
    max_tags: int = DEFAULT_MAX_CONTENT_TAGS,
    strip_character_tags: bool = True,
    protected_core_tags: tuple[str, ...] = (),
    allow_multi_character: bool = False,
    trusted_structured: bool = False,
) -> str:
    """Clean LLM-generated content tags before final prompt composition.

    A valid seven-field response has already separated roster, identity,
    character details, shared tags, and narrative.  In that trusted structured
    path we only remove reserved quality/artist tags; the
    host must not reinterpret or truncate the writer's visual choices.
    """
    tags = split_tags(text)
    cleaned: list[str] = []
    artist_re = re.compile(r"^@\S+")
    protected = {normalize_tag_key(tag) for tag in protected_core_tags}
    parenthesized_core_re = re.compile(
        r"^[a-z0-9.'!:+-]+(?: [a-z0-9.'!:+-]+)* \([a-z0-9.'! :+\-]{2,60}\)$",
        re.I,
    )
    for tag in tags:
        tag = canonical_tag_text(tag)
        key = normalize_tag_key(tag)
        if not key:
            continue
        if key in QUALITY_BLOCKLIST:
            continue
        if (
            not trusted_structured
            and strip_character_tags
            and key in CHARACTER_BLOCKLIST
        ):
            continue
        if (
            not trusted_structured
            and strip_character_tags
            and is_character_identity_tag(key)
        ):
            continue
        if (
            not trusted_structured
            and not allow_multi_character
            and key in MULTI_CHARACTER_BLOCKLIST
        ):
            continue
        if (
            not trusted_structured
            and protected
            and parenthesized_core_re.fullmatch(key)
            and key not in protected
        ):
            continue
        if artist_re.match(tag.strip()):
            continue
        if not trusted_structured and len(tag) > 80:
            continue
        cleaned.append(tag)

    if trusted_structured:
        return _retain_content_fragments(text, cleaned)

    semantic_keys = [
        normalize_tag_key(_strip_wrapping_brackets(tag)) for tag in cleaned
    ]
    has_closed_eyes = any(
        key in {"closed eyes", "eyes closed"} for key in semantic_keys
    )
    semantic_cleaned: list[str] = []
    for tag, key in zip(cleaned, semantic_keys, strict=True):
        if key in NON_VISUAL_TAGS:
            continue
        if has_closed_eyes and "looking" in key and "viewer" in key:
            continue
        semantic_cleaned.append(tag)
    return _retain_content_fragments(text, semantic_cleaned[:max_tags])


def transform_prompt_tags(text: str, transform: Callable[[str], str | None]) -> str:
    """Apply semantic removals/replacements without reformatting other text.

    Splitting and normalized keys are for decisions only. Unchanged fragments,
    their punctuation, whitespace and repeats retain the original spelling.
    """
    value = str(text or "")
    fragments = split_outside_nai_emphasis(value, r"[,，、;\n]")
    result: list[str] = []
    offset = 0
    changed = False
    previous_separator = ""
    for fragment in fragments:
        key = fragment.strip()
        replacement = transform(key) if key else key
        if replacement is None:
            changed = True
        else:
            rendered = fragment
            if replacement != key:
                changed = True
                start = len(fragment) - len(fragment.lstrip())
                rendered = fragment[:start] + replacement + fragment[len(fragment.rstrip()):]
            if result:
                result.append(previous_separator)
            result.append(rendered)
        offset += len(fragment)
        previous_separator = value[offset:offset + 1]
        offset += len(previous_separator)
    return "".join(result).strip() if changed else value


def _retain_content_fragments(text: str, retained: list[str]) -> str:
    remaining = Counter(retained)

    def keep(tag: str) -> str | None:
        if remaining[tag]:
            remaining[tag] -= 1
            return tag
        return None
    return transform_prompt_tags(text, keep)


def join_prompt_parts(parts: list[str], separator: str = ", ") -> str:
    """Append opaque prompt blocks, adding only a missing boundary delimiter."""
    result = ""
    for part in parts:
        value = str(part or "")
        if not value.strip():
            continue
        if not result:
            result = value
            continue
        if result.rstrip().endswith((",", "，", ";", "；")):
            if "\n" in separator:
                glue = "\n"
            else:
                glue = "" if result[-1].isspace() or value[0].isspace() else " "
        elif value.lstrip().startswith((",", "，", ";", "；")):
            glue = ""
        else:
            glue = separator
        result += glue + value
    return result
