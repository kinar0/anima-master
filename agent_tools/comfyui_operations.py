from __future__ import annotations

import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

from comfyui_history import ComfyUIHistoryRunner, history_failed
from comfyui_http import ComfyUIHttpClient
from comfyui_sizes import (
    GENERATION_SIDE_MULTIPLE,
    MAX_GENERATION_SIDE,
    MIN_GENERATION_SIDE,
    generation_size,
    is_valid_generation_size,
)
from comfyui_workflows import (
    anima_img2img_workflow,
    remove_bg_workflow,
    upscale_workflow,
    workflow,
)
from PIL import Image, ImageOps
from nai_reference import nai_reference_config


def generate_payload(
    config: dict[str, Any],
    defaults: dict[str, Any],
    image_outputs: Path,
    args: Any,
    prompt: str,
    *,
    reference_image: Path | None = None,
) -> dict[str, Any]:
    if reference_image is not None:
        config = nai_reference_config(config)
    explicit_size = bool(getattr(args, "override_size", False))
    if explicit_size and ((args.width is None) != (args.height is None)):
        return {
            "ok": False,
            "error": "unsupported_size",
            "message": "width and height must be provided together",
        }
    width = int(
        args.width if args.width is not None else config.get("width", defaults["width"])
    )
    height = int(
        args.height
        if args.height is not None
        else config.get("height", defaults["height"])
    )
    if explicit_size and not is_valid_generation_size(width, height):
        return {
            "ok": False,
            "error": "unsupported_size",
            "requested_size": f"{width}x{height}",
            "min_side": MIN_GENERATION_SIDE,
            "max_side": MAX_GENERATION_SIDE,
            "side_multiple": GENERATION_SIDE_MULTIPLE,
        }
    width, height = generation_size(config, defaults["allowed_sizes"], width, height)
    steps = int(args.steps or config.get("steps", defaults["steps"]))
    cfg = float(args.cfg if args.cfg is not None else config.get("cfg", defaults["cfg"]))
    if getattr(args, "override_cfg", False):
        config = dict(config, _override_cfg=True)
    if getattr(args, "artist_sampler", "") or getattr(args, "artist_scheduler", ""):
        config = dict(config, _artist_sampler=getattr(args, "artist_sampler", "") or "",
                      _artist_scheduler=getattr(args, "artist_scheduler", "") or "")
    seed = int(args.seed if args.seed is not None else random.randint(1, 2**32 - 1))
    negative_prompt = str(
        args.negative_prompt
        if args.negative_prompt is not None
        else config.get("negative_prompt", defaults["negative_prompt"])
    )
    nai_characters = None
    if getattr(args, "nai_characters", None):
        try:
            nai_characters = json.loads(args.nai_characters)
        except (TypeError, ValueError) as exc:
            raise ValueError("nai_character_plan_invalid_json") from exc
    prompt_body = workflow(
        config,
        prompt,
        negative_prompt,
        width,
        height,
        steps,
        cfg,
        seed,
        override_size=explicit_size,
        nai_characters=nai_characters,
        user_id=getattr(args, "user_id", ""),
    )
    nai_inputs = [
        node["inputs"]
        for node in prompt_body.values()
        if isinstance(node, dict)
        and node.get("class_type") == "NovelAIGenerator"
        and isinstance(node.get("inputs"), dict)
    ]
    if getattr(args, "studio_free", False):
        if len(nai_inputs) != 1 or reference_image is not None:
            raise ValueError("studio_requires_nai_txt2img")
        node = nai_inputs[0]
        if (not str(node.get("model", "")).startswith("NAI Diffusion V5 ")
                or any(node.get(k) is not None for k in ("reference_image", "image", "mask"))
                or any(n.get("class_type", "").startswith("LoadImage") for n in prompt_body.values())):
            raise ValueError("studio_requires_nai_txt2img")
        width, height, steps = (node.get(k) for k in ("width", "height", "steps"))
        # Local build_common_parameters fixes n_samples=1. Validate the final graph,
        # not the size/steps originally requested by the UI.
        samples = node.get("n_samples", 1)
        if not (all(type(v) is int and v > 0 for v in (width, height, steps, samples))
                and width * height <= 1024 * 1024 and steps <= 28 and samples == 1):
            raise ValueError("studio_opus_limits")
        assert width * height <= 1024 * 1024 and steps <= 28 and samples == 1
        # Match the project's V5 workflow after local validation. Its optional
        # subscription lookup can fail before submission even for a valid size.
        node["limit_opus_free"] = False
    if reference_image is not None:
        if len(nai_inputs) != 1:
            raise ValueError("nai_reference_requires_one_generator")
        generator = nai_inputs[0]
        reference = generator.get("reference_image")
        if (
            generator.get("model") not in {"NAI Diffusion V4.5 Full", "NAI Diffusion V4.5 Curated"}
            or generator.get("limit_opus_free") is not False
            or not isinstance(reference, list) or len(reference) != 2 or reference[1] != 0
        ):
            raise ValueError("nai_reference_workflow_invalid")
        loader = prompt_body.get(str(reference[0]), {})
        if loader.get("class_type") != "LoadImage":
            raise ValueError("nai_reference_requires_load_image")
        client = ComfyUIHttpClient(config)
        schema = client.get_json("/object_info/NovelAIGenerator").get("NovelAIGenerator", {}).get("input", {})
        inputs = {**schema.get("required", {}), **schema.get("optional", {})}
        if (
            inputs.get("reference_image", [None])[0] != "IMAGE"
            or "reference_strength" not in inputs or "reference_fidelity" not in inputs
        ):
            raise ValueError("nai_reference_node_not_supported")
        loader["inputs"]["image"] = client.upload_image(reference_image)
    if len(nai_inputs) == 1:
        # Report retained workflow parameters instead of unrelated Anima
        # defaults when parameter overriding is disabled.
        effective = nai_inputs[0]
        if all(
            isinstance(effective.get(key), (int, float))
            for key in ("width", "height", "steps", "cfg_scale")
        ):
            width, height = int(effective["width"]), int(effective["height"])
            steps, cfg = int(effective["steps"]), float(effective["cfg_scale"])
    prompt_id, history = _run_prompt(config, image_outputs, prompt_body)
    status_payload = history_failed(history)
    if status_payload:
        return {
            "ok": False,
            "error": "workflow_failed",
            "prompt_id": prompt_id,
            "status": status_payload,
        }
    sample_output = getattr(args, "sample_output", None)
    if sample_output is not None:
        outputs, raw_image_count = ComfyUIHistoryRunner(config, image_outputs).save_sample(
            history, sample_output
        )
    else:
        outputs, raw_image_count = _save_history_images(config, image_outputs, history)
    return {
        "ok": bool(outputs),
        "operation": "comfyui_generate",
        "prompt_id": prompt_id,
        "seed": seed,
        "width": width,
        "height": height,
        "steps": steps,
        "cfg": cfg,
        "outputs": [str(path) for path in outputs],
        "raw_image_count": raw_image_count,
        **({"nai_reference_image": str(reference_image)} if reference_image is not None else {}),
        "error": None if outputs else "no image found in history",
    }


def edit_payload(
    config: dict[str, Any],
    image_outputs: Path,
    resolve_image: Callable[[str | None], Path],
    args: Any,
    prompt: str,
) -> dict[str, Any]:
    image = resolve_image(args.input)
    scale_factor = float(config.get("upscale_factor", 2.0))
    width, height = _image_size(
        image,
        int(config.get("max_image_side", 1024)),
        scale_factor,
    )
    image_name = ComfyUIHttpClient(config).upload_image(image)
    steps = int(args.steps or config.get("steps", 20))
    cfg = float(args.cfg or config.get("cfg", 4.0))
    denoise = float(args.denoise or config.get("edit_denoise", 0.55))
    seed = int(args.seed if args.seed is not None else random.randint(1, 2**32 - 1))
    prompt_body = anima_img2img_workflow(
        config, prompt, image_name, width, height, steps, cfg, seed, denoise
    )
    prompt_id, history = _run_prompt(config, image_outputs, prompt_body)
    status_payload = history_failed(history)
    if status_payload:
        return {
            "ok": False,
            "error": "workflow_failed",
            "prompt_id": prompt_id,
            "status": status_payload,
        }
    outputs, raw_image_count = _save_history_images(config, image_outputs, history)
    return {
        "ok": bool(outputs),
        "operation": "comfyui_edit",
        "prompt_id": prompt_id,
        "input": str(image),
        "uploaded_image": image_name,
        "seed": seed,
        "width": width,
        "height": height,
        "steps": steps,
        "cfg": cfg,
        "denoise": denoise,
        "scale": scale_factor,
        "outputs": [str(path) for path in outputs],
        "raw_image_count": raw_image_count,
        "error": None if outputs else "no image found in history",
    }


def upscale_payload(
    config: dict[str, Any],
    image_outputs: Path,
    resolve_image: Callable[[str | None], Path],
    args: Any,
) -> dict[str, Any]:
    image = resolve_image(args.input)
    image_name = ComfyUIHttpClient(config).upload_image(image)
    scale = float(args.scale or config.get("upscale_factor", 2.0))
    prompt_body = upscale_workflow(config, image_name, scale)
    prompt_id, history = _run_prompt(config, image_outputs, prompt_body)
    status_payload = history_failed(history)
    if status_payload:
        return {
            "ok": False,
            "error": "workflow_failed",
            "prompt_id": prompt_id,
            "status": status_payload,
        }
    outputs, raw_image_count = _save_history_images(config, image_outputs, history)
    return {
        "ok": bool(outputs),
        "operation": "comfyui_upscale",
        "prompt_id": prompt_id,
        "input": str(image),
        "uploaded_image": image_name,
        "scale": scale,
        "outputs": [str(path) for path in outputs],
        "raw_image_count": raw_image_count,
        "error": None if outputs else "no image found in history",
    }


def remove_bg_payload(
    config: dict[str, Any],
    image_outputs: Path,
    resolve_image: Callable[[str | None], Path],
    args: Any,
) -> dict[str, Any]:
    image = resolve_image(args.input)
    image_name = ComfyUIHttpClient(config).upload_image(image)
    prompt_body = remove_bg_workflow(config, image_name)
    prompt_id, history = _run_prompt(config, image_outputs, prompt_body)
    status_payload = history_failed(history)
    if status_payload:
        return {
            "ok": False,
            "error": "workflow_failed",
            "prompt_id": prompt_id,
            "status": status_payload,
        }
    outputs, raw_image_count = _save_history_images(config, image_outputs, history)
    return {
        "ok": bool(outputs),
        "operation": "comfyui_remove_bg",
        "prompt_id": prompt_id,
        "input": str(image),
        "uploaded_image": image_name,
        "outputs": [str(path) for path in outputs],
        "raw_image_count": raw_image_count,
        "error": None if outputs else "no image found in history",
    }


def _run_prompt(
    config: dict[str, Any], image_outputs: Path, prompt_body: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    return ComfyUIHistoryRunner(config, image_outputs).run_prompt(prompt_body)


def _save_history_images(
    config: dict[str, Any], image_outputs: Path, history: dict[str, Any]
) -> tuple[list[Path], int]:
    return ComfyUIHistoryRunner(config, image_outputs).save_history_images(history)


def _image_size(
    path: Path,
    max_side: int,
    scale_factor: float = 1.0,
) -> tuple[int, int]:
    """Return the edit canvas after input limiting and configured scaling."""
    if scale_factor <= 0:
        raise ValueError("upscale_factor must be greater than zero")
    image = ImageOps.exif_transpose(Image.open(path))
    width, height = image.size
    resize_factor = scale_factor
    if max(width, height) > max_side > 0:
        resize_factor *= max_side / max(width, height)
    width = max(64, (int(width * resize_factor) // 8) * 8)
    height = max(64, (int(height * resize_factor) // 8) * 8)
    return width, height
