"""Offline regression checks. All input is synthetic and non-figurative."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, PngImagePlugin

import mosaic


def sample():
    yy, xx = np.indices((200, 312))
    return Image.fromarray(np.stack([xx % 256, yy, (xx + yy) % 256], axis=2).astype("uint8"))


def box(x):
    return dict(x=x, y=20, w=48, h=60, kind="补")


class Checks(unittest.TestCase):
    def test_runtime_falls_back_after_denied_cache_write(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(mosaic.os.environ):
            first = Path(directory) / "blocked"
            second = Path(directory) / "可写"
            create = Path.open
            denied = []

            def probe(path, mode="r", *args, **kwargs):
                if mode == "xb" and path.parent == first / "Ultralytics":
                    denied.append(path)
                    raise PermissionError(13, "拒绝访问")
                return create(path, mode, *args, **kwargs)

            with patch.object(mosaic, "runtime_candidates", return_value=[first, second]), \
                    patch.object(Path, "open", probe):
                self.assertEqual(mosaic.prepare_runtime(), second)
            self.assertEqual(len(denied), 1)
            for key, subdir in (("YOLO_CONFIG_DIR", ""), ("TORCHINDUCTOR_CACHE_DIR", "torch"),
                                ("TMP", "tmp"), ("TEMP", "tmp")):
                self.assertEqual(Path(mosaic.os.environ[key]), second / subdir)
            self.assertFalse(any(p.is_file() for p in Path(directory).rglob("*")))

    def test_runtime_error_does_not_kill_worker(self):
        import io
        import json
        request = '{"defaults":true}\n'
        with patch("sys.stdin", io.StringIO(request * 2)), patch("sys.stdout", io.StringIO()) as output, \
                patch.object(mosaic, "prepare_runtime", side_effect=[PermissionError("denied"), Path("ok")]):
            mosaic.serve()
        error, success = map(json.loads, output.getvalue().splitlines())
        self.assertIn("denied", error["error"])
        self.assertEqual(Path(success["settingsPath"]), Path("ok/settings.json"))

    def test_both_label_sets(self):
        labels = [
            ["nipple_f", "penis", "pussy"],
            ["anus", "nipple", "penis", "vagina", "female face", "male face", "pubic hair"],
        ]
        for contour, names in enumerate(labels):
            # Return every class even when a backend ignores classes=.
            result = SimpleNamespace(names=dict(enumerate(names)), masks=None,
                boxes=SimpleNamespace(data=np.array([
                    [i*40, 0, i*40+32, 50, .8, i] for i in range(len(names))
                ])))
            with patch.object(mosaic, "detector") as load:
                load.return_value = (load, [1+contour, 2+contour])
                load.predict.return_value = [result]
                src = sample()
                regions = mosaic.detect(src, contour, .2)
                self.assertEqual([b["kind"] for b in regions], ["男", "女"])
                self.assertEqual(load.predict.call_args.kwargs["classes"], [1+contour, 2+contour])
                image, block = mosaic.render(src, regions, 0, 1)
                self.assertEqual(block, 4)
                for i, name in enumerate(names):
                    crop = (i*40, 0, i*40+32, 50)
                    diff = image.crop(crop).tobytes() != src.crop(crop).tobytes()
                    self.assertEqual(diff, name in {"penis", "pussy", "vagina"})

    def test_contours_overlap_and_alpha(self):
        src = sample().convert("RGBA")
        part = Image.new("L", (48, 60))
        part.paste(255, (0, 0, 10, 60))
        a = dict(box(40), mask=mosaic.encoded(part, "PNG"))
        img, _ = mosaic.render(src, [box(24), a], 0, 1.2)
        self.assertEqual(img.mode, "RGBA")
        self.assertEqual(img.getpixel((80, 30)), src.getpixel((80, 30)))
        self.assertNotEqual(img.getpixel((60, 30)), src.getpixel((60, 30)))
        self.assertEqual(img.getpixel((100, 100)), src.getpixel((100, 100)))

    def test_size_and_growth(self):
        try:
            import cv2
        except ImportError:
            self.skipTest("Run with ComfyUI Python for mask growth")
        image = sample().resize((1201, 700))
        result, size = mosaic.render(image, [box(30)], 10, 1)
        self.assertEqual(size, 13)
        self.assertEqual(result.crop((0,0,20,700)).tobytes(), image.crop((0,0,20,700)).tobytes())
        self.assertNotEqual(result.crop((20,20,30,80)).tobytes(), image.crop((20,20,30,80)).tobytes())

    def test_denied_source_folder_redirects_then_edits_and_withdraws(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory).resolve() / "input" / "示例.png"
            src.parent.mkdir()
            sample().save(src)
            original = src.read_bytes()
            primary = src.parent / mosaic.OUTPUT
            backup = src.parent.parent / "program" / mosaic.OUTPUT
            job = dict(path=str(src), grow=0, scale=1.2, regions=[box(0)])
            mkdir = Path.mkdir

            def restricted(path, *args, **kwargs):
                if path == primary:
                    raise PermissionError(13, "拒绝访问", str(path))
                return mkdir(path, *args, **kwargs)

            with patch.object(mosaic, "BACKUP_OUTPUT", backup):
                with patch.object(Path, "mkdir", restricted):
                    first = mosaic.process(job)
                    self.assertTrue(first["alternate"])
                    dest = Path(first["out"])
                    self.assertEqual(dest.parent, backup)
                    self.assertTrue(dest.is_file())
                    if mosaic.os.name == "nt":
                        self.assertNotEqual(mosaic.process(job)["out"], first["out"])
                job.update(first, regions=[box(80)])
                updated = mosaic.process(job)
                self.assertEqual(updated["out"], str(dest))
                self.assertFalse(primary.exists())
                job.update(updated, withdraw=True)
                self.assertNotIn("out", mosaic.process(job))
                self.assertFalse(dest.exists())
                self.assertEqual(len(list(backup.glob("*.bak"))), 1)
            self.assertEqual(src.read_bytes(), original)

    def test_existing_output_directory_denies_file_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory).resolve() / "source.png"
            sample().save(src)
            primary = src.parent / mosaic.OUTPUT
            primary.mkdir()
            backup = src.parent / "program" / mosaic.OUTPUT
            create = Path.open
            denied = []

            def restricted(path, mode="r", *args, **kwargs):
                if mode == "xb" and path.parent == primary:
                    denied.append(path)
                    raise PermissionError(13, "拒绝访问")
                return create(path, mode, *args, **kwargs)

            job = dict(path=str(src), grow=0, scale=1.2, regions=[box(0)])
            with patch.object(mosaic, "BACKUP_OUTPUT", backup), \
                    patch.object(Path, "open", restricted):
                first = mosaic.process(job)
                self.assertEqual(len(denied), 1)
                self.assertEqual(Path(first["out"]).parent, backup)
                with patch.object(mosaic.os, "replace", side_effect=PermissionError("locked")):
                    with self.assertRaisesRegex(OSError, "未更新成品"):
                        mosaic.process({**job, **first})
                self.assertEqual(list(backup.iterdir()), [Path(first["out"])])
                self.assertEqual(list(primary.iterdir()), [])

    def test_second_item_denied_then_next_item_succeeds(self):
        import io
        import json
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            src = folder / "sample.png"
            sample().save(src)
            backup = folder / "backup" / mosaic.OUTPUT
            calls = []
            original = Path.open

            def restricted(path, mode="r", *args, **kwargs):
                if mode == "xb":
                    calls.append(path.parent)
                    if len(calls) == 2:
                        raise PermissionError(13, "拒绝访问")
                return original(path, mode, *args, **kwargs)

            request = json.dumps(dict(path=str(src), grow=0, scale=1.2, regions=[box(20)])) + "\n"
            with patch("sys.stdin", io.StringIO(request * 3)), patch("sys.stdout", io.StringIO()) as output, \
                    patch.object(mosaic, "prepare_runtime", return_value=folder), \
                    patch.object(mosaic, "BACKUP_OUTPUT", backup), patch.object(Path, "open", restricted):
                mosaic.serve()
            results = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual([r["alternate"] for r in results], [False, True, False])
            self.assertEqual(len(calls), 4)
            self.assertFalse(list(folder.rglob("*.tmp")))

    def test_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "图片 & [1].png"
            meta = PngImagePlugin.PngInfo()
            meta.add_text("prompt", "private")
            sample().save(src, pnginfo=meta)
            original = src.read_bytes()
            job = dict(path=str(src), grow=0, scale=1.2, regions=[])
            self.assertNotIn("out", mosaic.process(job))
            self.assertFalse((src.parent / mosaic.OUTPUT).exists())
            job["regions"] = [box(0)]
            first = mosaic.process(job)
            self.assertFalse(first["alternate"])
            out = Path(first["out"])
            with Image.open(out) as image:
                self.assertNotIn("prompt", image.info)
                self.assertEqual(image.size, sample().size)
            if mosaic.os.name == "nt":
                self.assertNotEqual(first["out"], mosaic.process(job)["out"])
            job.update(first, regions=[box(80)])
            result = mosaic.process(job)
            self.assertEqual(first["out"], result["out"])
            self.assertEqual(src.read_bytes(), original)
            out.write_bytes(b"external change")
            with self.assertRaises(ValueError):
                mosaic.process(job)
            self.assertEqual(out.read_bytes(), b"external change")
            src.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                mosaic.process(job)


if __name__ == "__main__":
    unittest.main()
