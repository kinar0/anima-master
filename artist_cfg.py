"""Artist sampling overrides, independent of prompt optimization."""
from __future__ import annotations

import math
import re

try:
    from .prompt_presets import active_artist_preset_name, artist_preset_list, artist_presets
except ImportError:
    from prompt_presets import active_artist_preset_name, artist_preset_list, artist_presets


def parse_cfg(value):
    if isinstance(value, bool):
        raise ValueError("CFG 必须是 0–30 的有限数字；留空继承。")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("CFG 必须是 0–30 的有限数字；留空继承。") from None
    if not math.isfinite(number) or not 0 <= number <= 30:
        raise ValueError("CFG 必须是 0–30 的有限数字；留空继承。")
    return number


def cfg_overrides(config):
    values = artist_presets({"artist_presets": config.get("artist_cfg_scales")})
    result = {}
    for name, value in values.items():
        try:
            result[name] = parse_cfg(value)
        except ValueError:
            continue
    # Preserve numeric zero in dictionary-style configuration.
    if isinstance(config.get("artist_cfg_scales"), dict):
        for name, value in config["artist_cfg_scales"].items():
            try:
                result[str(name).strip()] = parse_cfg(value)
            except ValueError:
                continue
    return result


def uniform_cfg(config):
    try:
        return parse_cfg(config.get("artist_cfg", -1))
    except ValueError:
        return None


def active_artist_cfg(config, preset_index=None):
    name = selected_artist_name(config, preset_index)
    return cfg_overrides(config).get(name, uniform_cfg(config)) if name else uniform_cfg(config)


def selected_artist_name(config, preset_index=None):
    name = active_artist_preset_name(config)
    if preset_index is not None:
        entries = artist_preset_list(config)
        if 1 <= preset_index <= len(entries):
            name = entries[preset_index - 1][0]
            if preset_index == 1 and str(config.get("default_artist_tags") or "").strip():
                name = ""
        else:
            name = ""
    return name


def sampling_name(value):
    """Accept native node identifiers; empty means inherit."""
    if not isinstance(value, str) or (value.strip() and not re.fullmatch(r"[a-z0-9_]+", value.strip())):
        raise ValueError("采样器和调度器须填写节点中的英文标识，留空继承。")
    return value.strip()


def sampling_overrides(config, field):
    values = artist_presets({"artist_presets": config.get(f"artist_{field}s")})
    result = {}
    for name, value in values.items():
        try:
            result[name] = sampling_name(value)
        except ValueError:
            continue
    return result


def active_artist_sampling(config, preset_index=None):
    name = selected_artist_name(config, preset_index)
    result = {}
    for field in ("sampler", "scheduler"):
        try:
            uniform = sampling_name(config.get(f"artist_{field}", ""))
        except ValueError:
            uniform = ""
        result[field] = sampling_overrides(config, field).get(name, uniform) if name else uniform
    return result


_NAI_SAMPLERS = {
    "k_euler": "euler", "k_euler_ancestral": "euler_ancestral",
    "k_dpmpp_2m": "dpmpp_2m", "k_dpmpp_sde": "dpmpp_sde",
    "k_dpmpp_2m_sde": "dpmpp_2m_sde", "k_dpmpp_2s_ancestral": "dpmpp_2s_ancestral",
}


def workflow_sampling_names(sampler, scheduler, *, nai):
    """Translate shared algorithm names without guessing unsupported algorithms."""
    sampler, scheduler = sampling_name(sampler), sampling_name(scheduler)
    if nai:
        reverse = {value: key for key, value in _NAI_SAMPLERS.items()}
        sampler = reverse.get(sampler, sampler)
        if sampler and sampler not in {*_NAI_SAMPLERS, "ddim_v3"}:
            raise ValueError("artist_sampler_not_supported_by_nai")
        if scheduler and scheduler not in {"native", "karras", "exponential", "polyexponential"}:
            raise ValueError("artist_scheduler_not_supported_by_nai")
    else:
        sampler = _NAI_SAMPLERS.get(sampler, sampler)
        if sampler == "ddim_v3" or sampler.startswith("k_"):
            raise ValueError("artist_sampler_not_supported_by_comfyui")
        if scheduler == "native":
            raise ValueError("artist_scheduler_not_supported_by_comfyui")
    return sampler, scheduler


def apply_all_cfg(config):
    result = dict(config)
    if result.get("artist_cfg_apply_all"):
        if result.get("artist_cfg", -1) != -1:
            parse_cfg(result.get("artist_cfg"))
        result["artist_cfg_scales"] = []
        result["artist_cfg_apply_all"] = False
    if result.get("artist_sampling_apply_all"):
        for field in ("sampler", "scheduler"):
            sampling_name(result.get(f"artist_{field}", ""))
            result[f"artist_{field}s"] = []
        result["artist_sampling_apply_all"] = False
    return result
