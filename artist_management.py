from __future__ import annotations

import hashlib
import json
import re

try:
    from .artist_gallery import sample_prompt
    from .prompt_presets import DEFAULT_NEGATIVE_PROMPT, active_artist_preset_name, artist_presets
except ImportError:  # pragma: no cover
    from artist_gallery import sample_prompt
    from prompt_presets import DEFAULT_NEGATIVE_PROMPT, active_artist_preset_name, artist_presets


try:
    from .artist_cfg import cfg_overrides, uniform_cfg, parse_cfg, sampling_overrides, sampling_name
except ImportError:
    from artist_cfg import cfg_overrides, uniform_cfg, parse_cfg, sampling_overrides, sampling_name


def snapshot(config):
    groups = artist_presets(config)
    negatives = artist_presets({"artist_presets": config.get("artist_negative_prompts")})
    sampling = {field: sampling_overrides(config, field) for field in ("sampler", "scheduler")}
    result = {
        "groups": [
            {"name": name, "positive": positive, "negative": negatives.get(name, ""), "cfg": cfg_overrides(config).get(name),
             **{field: sampling[field].get(name, "") for field in sampling}}
            for name, positive in groups.items()
        ],
        "default": {
            "name": "", "positive": str(config.get("default_artist_tags") or ""),
            "negative": str(config.get("negative_prompt", DEFAULT_NEGATIVE_PROMPT)),
        },
        "cfg": uniform_cfg(config),
        **{field: config.get(f"artist_{field}", "") for field in sampling},
        "active": active_artist_preset_name(config),
        "sample_prompt": sample_prompt(config),
    }
    result["revision"] = hashlib.sha256(json.dumps(
        [result, negatives], ensure_ascii=False, sort_keys=True
    ).encode("utf-8")).hexdigest()
    return result


def edit(config, payload):
    if not isinstance(payload, dict):
        raise ValueError("修改请求无效。")
    current = snapshot(config)
    if payload.get("revision") != current["revision"]:
        raise ValueError("画师组已被修改，请刷新后重试。")
    action = payload.get("action")
    if action == "sample_prompt":
        prompt = payload.get("sample_prompt")
        if not isinstance(prompt, str) or len(prompt) > 16000 or "\x00" in prompt:
            raise ValueError("共用提示词必须是最多 16000 字符的文本，不能包含空字符。")
        return {"artist_sample_prompt": prompt.strip()}, ""
    if action == "cfg_all":
        value = payload.get("cfg")
        return {"artist_cfg": -1.0 if value in (None, "") else parse_cfg(value),
                "artist_cfg_scales": [], "artist_cfg_apply_all": False}, ""
    if action == "sampling_all":
        updates = {"artist_sampling_apply_all": False}
        for field in ("sampler", "scheduler"):
            updates[f"artist_{field}"] = sampling_name(payload.get(field, ""))
            updates[f"artist_{field}s"] = []
        return updates, ""
    groups = artist_presets(config)
    negatives = artist_presets({"artist_presets": config.get("artist_negative_prompts")})
    scales = cfg_overrides(config)
    sampling = {field: sampling_overrides(config, field) for field in ("sampler", "scheduler")}
    name = payload.get("name")
    if not isinstance(name, str) or name != name.strip() or len(name) > 100:
        raise ValueError("画师组名称无效。")
    active = current["active"]
    if action == "activate":
        if name and name not in groups:
            raise ValueError("画师组不存在。")
        return {"active_artist_preset": name}, ""
    if action == "delete":
        if name not in groups:
            raise ValueError("只能删除已保存的画师组。")
        del groups[name]
        negatives.pop(name, None)
        scales.pop(name, None)
        for values in sampling.values():
            values.pop(name, None)
        if active == name:
            active = ""
    elif action in {"create", "update"}:
        positive, negative = payload.get("positive"), payload.get("negative")
        if not all(isinstance(value, str) and len(value) <= 16000 for value in (positive, negative)):
            raise ValueError("正面与负面 tags 必须是最多 16000 字符的文本。")
        if not name and action == "update":
            updates = {"default_artist_tags": positive, "negative_prompt": negative}
            if "cfg" in payload:
                updates["artist_cfg"] = -1.0 if payload["cfg"] in (None, "") else parse_cfg(payload["cfg"])
            for field in ("sampler", "scheduler"):
                if field in payload:
                    updates[f"artist_{field}"] = sampling_name(payload[field])
            return updates, ""
        if action == "create":
            if (not name or name.lower() in {"默认", "默认画师", "默认画师组", "default"}
                    or re.search(r"[=＝:：\x00-\x1f]", name) or name in groups):
                raise ValueError("名称已存在、为保留名称或包含非法字符。")
        elif name not in groups:
            raise ValueError("画师组不存在。")
        if not positive.strip():
            raise ValueError("画师组需要填写正面画师 tags。")
        if "cfg" in payload:
            if payload["cfg"] in (None, ""):
                scales.pop(name, None)
            else:
                scales[name] = parse_cfg(payload["cfg"])
        for field, values in sampling.items():
            if field in payload:
                value = sampling_name(payload[field])
                if value:
                    values[name] = value
                else:
                    values.pop(name, None)
        groups[name] = positive
        if negative:
            negatives[name] = negative
        else:
            negatives.pop(name, None)
    else:
        raise ValueError("未知画师组操作。")
    return {
        "artist_presets": [f"{key}={value}" for key, value in groups.items()],
        "artist_negative_prompts": [f"{key}={value}" for key, value in negatives.items()],
        "artist_cfg_scales": [f"{key}={value:g}" for key, value in scales.items()],
        **{f"artist_{field}s": [f"{key}={value}" for key, value in values.items()]
           for field, values in sampling.items()},
        "active_artist_preset": active,
    }, name if action == "delete" else ""
