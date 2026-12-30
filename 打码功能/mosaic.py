"""Local, line-delimited JSON worker for the Windows drop target."""
import base64
from contextlib import contextmanager
import io
import json
import math
import os
from pathlib import Path
import sys
import uuid

from PIL import Image, ImageOps


ROOT = Path(sys.executable).resolve().parent.parent / "models" / "ultralytics"
GRAPH = Path(__file__).resolve().parent.parent / "autofilter2.json"
OUTPUT = "P站打码"
BACKUP_OUTPUT = Path(__file__).resolve().parent / OUTPUT
MODELS = {}
TARGETS = {"penis": "男", "pussy": "女", "vagina": "女"}


def workflow():
    graph = json.loads(GRAPH.read_text(encoding="utf-8-sig"))
    nodes = {n["type"]: n["widgets_values_named"] for n in graph["nodes"]}
    name = nodes["UltralyticsDetectorProvider"]["model_name"]
    if name.replace("\\", "/") != "bbox/censor_detect_v1.0_s.pt":
        raise ValueError("原工作流已更换检测模型，请先核对模型类别")
    return ROOT / name, nodes["BboxDetectorCombined_v2"]["threshold"], nodes["GrowMask"]["expand"]


def detector(contour):
    if contour not in MODELS:
        path = ROOT / "segm/nsfw-anime-medium-x1280.pt" if contour else workflow()[0]
        if not path.is_file():
            raise FileNotFoundError(f"找不到模型 {path}")
        from ultralytics import YOLO

        model = YOLO(str(path))
        ids = [i for i, name in model.names.items() if name in TARGETS]
        if {TARGETS[model.names[i]] for i in ids} != {"男", "女"}:
            raise ValueError("模型类别不匹配，已停止处理")
        MODELS[contour] = model, ids
    return MODELS[contour]


def encoded(image, fmt):
    buf = io.BytesIO()
    image.save(buf, fmt)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def detect(image, contour, conf):
    import numpy as np

    model, ids = detector(contour)
    # Ultralytics expects BGR for NumPy input. PIL input is RGB.
    result = model.predict(image.convert("RGB"), classes=ids, conf=conf,
                           imgsz=1280 if contour else 640, verbose=False,
                           save=False, retina_masks=contour)[0]
    regions = []
    for i, (left, top, right, bottom, score, cls) in enumerate(result.boxes.data.tolist()):
        name = result.names[int(cls)]
        if name not in TARGETS:
            continue
        x, y = max(0, math.floor(left)), max(0, math.floor(top))
        r, b = min(image.width, math.ceil(right)), min(image.height, math.ceil(bottom))
        if r <= x or b <= y:
            continue
        region = dict(x=x, y=y, w=r-x, h=b-y, kind=TARGETS[name], score=score)
        if contour and result.masks is not None:
            crop = result.masks.data[i, y:b, x:r].cpu().numpy()
            if crop.shape == (b-y, r-x) and crop.any():
                region["mask"] = encoded(Image.fromarray((crop > 0).astype(np.uint8)*255), "PNG")
        regions.append(region)
    return regions


def render(image, regions, grow, scale):
    if not 0 <= grow <= 100 or not 1 <= scale <= 4:
        raise ValueError("扩边或颗粒参数超出范围")
    mask = Image.new("L", image.size)
    for region in regions:
        x, y, w, h = (region[k] for k in ("x", "y", "w", "h"))
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x+w > image.width or y+h > image.height:
            raise ValueError("区域超出图片范围")
        box = (x, y, x+w, y+h)
        if region.get("mask"):
            with Image.open(io.BytesIO(base64.b64decode(region["mask"]))) as part:
                mask.paste(255, box, part)
        else:
            mask.paste(255, box)
    if not mask.getbbox():
        raise ValueError("遮罩为空")
    if grow:
        import cv2
        import numpy as np

        # Distance to nearest foreground pixel gives a round margin for all regions.
        dist = cv2.distanceTransform(255 - np.asarray(mask), cv2.DIST_L2, 5)
        mask = Image.fromarray((dist <= grow).astype(np.uint8)*255)
    block = max(4, math.ceil(max(image.size) * scale / 100))
    # Use a single grid so overlaps cannot restore source pixels. Fold small
    # edge remainders into the grid rather than leaving narrow strips.
    grid = tuple(max(1, side // block) for side in image.size)
    mosaic = image.resize(grid, Image.Resampling.BOX).resize(image.size, Image.Resampling.NEAREST)
    return Image.composite(mosaic, image, mask), block


def stamp(path):
    s = path.stat()
    return f"{s.st_size}/{s.st_mtime_ns}/{s.st_ino}"


def output_dirs(src):
    # Never export finished work into the temporary cache, even if that was
    # the only writable location for the model at startup.
    yield src.parent / OUTPUT
    yield BACKUP_OUTPUT
    if os.environ.get("LOCALAPPDATA"):
        yield Path(os.environ["LOCALAPPDATA"]) / "PixivMosaic" / OUTPUT


def previous_output(src, job):
    dest = Path(job["out"])
    if (dest.parent not in output_dirs(src) or dest.suffix != ".png"
            or dest.resolve() != dest or not dest.is_file() or stamp(dest) != job["stamp"]):
        raise ValueError("上次成品已变动，请重新添加原图")
    return dest


@contextmanager
def staged_file(folder):
    # On Windows tempfile._mkstemp_inner can retry PermissionError TMP_MAX
    # times when os.access() says a restricted directory is writable.
    path = folder / f".mosaic-{uuid.uuid4().hex}.tmp"
    handle = path.open("xb")
    try:
        with handle:
            yield handle
    finally:
        path.unlink(missing_ok=True)


def write_png(image, src, job, folder):
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve() != folder:
        raise PermissionError("成品目录指向其他位置")
    with staged_file(folder) as f:
        temp = Path(f.name)
        image.info.clear()
        image.save(f, "PNG", compress_level=2)
        f.close()  # Windows requires a closed handle before rename.
        if job.get("out"):
            dest = previous_output(src, job)
            os.replace(temp, dest)
            return dest
        for n in range(1, 100000):
            suffix = "" if n == 1 else f" ({n})"
            dest = folder / f"{src.stem}{suffix}.png"
            try:
                # On Windows rename never replaces an existing path.
                temp.rename(dest)
                return dest
            except FileExistsError:
                continue
        raise ValueError("同名成品过多")


def save(image, src, job):
    if job.get("out"):
        # An edit must update the same file, or the old version could be posted.
        dest = previous_output(src, job)
        try:
            return write_png(image, src, job, dest.parent)
        except OSError as exc:
            raise OSError(f"未更新成品，请检查文件是否被占用或只读：{dest}（{exc}）") from exc
    errors = []
    for folder in dict.fromkeys(output_dirs(src)):
        try:
            return write_png(image, src, job, folder)
        except OSError as exc:
            errors.append(f"{folder}（{exc}）")
    raise OSError("无法保存成品，请检查目录权限或磁盘空间：" + "、".join(errors))


def process(job):
    src = Path(job["path"]).resolve(strict=True)
    if OUTPUT in src.parts:
        raise ValueError("请拖入原图，跳过成品目录")
    source = stamp(src)
    if job.get("source") and source != job["source"]:
        raise ValueError("原图已变动，请重新添加")
    with Image.open(src) as raw:
        if getattr(raw, "n_frames", 1) != 1:
            raise ValueError("仅支持单帧图片")
        alpha = "A" in raw.getbands() or "transparency" in raw.info
        image = ImageOps.exif_transpose(raw).convert("RGBA" if alpha else "RGB")
    if job.get("preview"):
        image.thumbnail((1600, 1600))
        image.info.clear()
        return {"preview": encoded(image, "PNG")}
    if job.get("withdraw"):
        dest = previous_output(src, job)
        # Move only the generated PNG from this session, never the original.
        dest.rename(dest.with_suffix(f".{uuid.uuid4().hex[:12]}.bak"))
        return dict(source=source, width=image.width, height=image.height, regions=[])
    regions = job.get("regions")
    if regions is None:
        regions = detect(image, job["contour"], job["conf"])
    data = dict(source=source, width=image.width, height=image.height, regions=regions)
    if regions:
        result, block = render(image, regions, job["grow"], job["scale"])
        dest = save(result, src, job)
        data.update(out=str(dest), stamp=stamp(dest), block=block,
                    alternate=dest.parent != src.parent / OUTPUT)
    elif job.get("out"):
        raise ValueError("没有有效区域，保留上次成品。请手动框选或在目录中移走误判成品")
    return data


def runtime_candidates():
    yield Path(__file__).resolve().parent / ".runtime"
    for key in ("LOCALAPPDATA", "TEMP", "TMP"):
        if os.environ.get(key):
            yield Path(os.environ[key]) / "PixivMosaic"


def prepare_runtime():
    # Existing directories can be readable but unwritable. Probe the actual
    # locations used by each library before importing the model dependencies.
    for root in dict.fromkeys(runtime_candidates()):
        try:
            for folder in (root, root / "Ultralytics", root / "torch", root / "tmp"):
                folder.mkdir(parents=True, exist_ok=True)
                with staged_file(folder) as probe:
                    probe.write(b"ok")
        except OSError:
            continue
        os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false",
                          YOLO_CONFIG_DIR=str(root), TORCHINDUCTOR_CACHE_DIR=str(root / "torch"),
                          TEMP=str(root / "tmp"), TMP=str(root / "tmp"))
        return root
    raise PermissionError("无法写入程序缓存目录，请检查打码功能目录或系统临时目录的写入权限")


def serve():
    config = None
    channel = sys.stdout
    sys.stdout = sys.stderr
    for line in sys.stdin:
        try:
            job = json.loads(line)
            if config is None:
                config = prepare_runtime()
            if job.get("defaults"):
                _, conf, grow = workflow()
                reply = dict(conf=conf, grow=grow, settingsPath=str(config / "settings.json"))
            else:
                reply = process(job)
        except Exception as exc:
            reply = {"error": str(exc) or type(exc).__name__}
        print(json.dumps(reply, ensure_ascii=True), file=channel, flush=True)


if __name__ == "__main__":
    serve()
