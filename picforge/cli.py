"""命令行与自检模式。

GUI 之外提供两条无界面通道：
    python -m picforge --cli --format webp --out D:\\out a.jpg b.png
    python -m picforge --selftest D:\\report

--selftest 会现场生成 HEIC / AVIF / JXL / RAW 以外的多格式样张，
完整跑一遍解码、缩放、透明、EXIF、ICC、命名与编码链路，并写出报告。
"""

from __future__ import annotations

import os
import platform
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageCms, ImageDraw  # noqa: E402

from .convert import Options, convert_one  # noqa: E402
from .formats import is_supported  # noqa: E402


# ---------------------------------------------------------------------------
# 公共
# ---------------------------------------------------------------------------
def _ensure_qt_app():
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(sys.argv[:1])
    return app


def _collect_inputs(paths: list[str]) -> list[str]:
    collected: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        path = os.path.abspath(raw)
        if os.path.isdir(path):
            for dirpath, _dirnames, filenames in os.walk(path):
                for filename in sorted(filenames):
                    full = os.path.join(dirpath, filename)
                    key = os.path.normcase(full)
                    if is_supported(full) and key not in seen:
                        seen.add(key)
                        collected.append(full)
        elif os.path.isfile(path) and is_supported(path):
            key = os.path.normcase(path)
            if key not in seen:
                seen.add(key)
                collected.append(path)
    return collected


def _format_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def run_cli(args) -> int:
    inputs = _collect_inputs(args.inputs)
    if not inputs:
        print("没有找到可转换的图片。")
        return 2

    opts = Options()
    opts.out_format = args.format
    opts.quality = args.quality
    opts.lossless = args.lossless
    opts.resize_mode = args.resize
    opts.percent = args.percent
    opts.long_edge = args.long_edge
    opts.width = args.width
    opts.height = args.height
    opts.fit_w = args.fit_w
    opts.fit_h = args.fit_h
    opts.alpha_mode = args.alpha
    opts.keep_exif = not args.no_exif
    opts.icc_mode = args.icc
    opts.out_dir_mode = "custom"
    opts.out_dir = os.path.abspath(args.out)
    opts.rename_mode = "template" if args.template else ("prefix" if args.prefix else "original")
    opts.prefix = args.prefix or "image_"
    opts.template = args.template or "{name}"
    opts.start_index = args.start
    opts.digits = args.digits
    opts.conflict = args.conflict
    os.makedirs(opts.out_dir, exist_ok=True)

    if opts.alpha_mode == "custom":
        opts.bg_color = (255, 255, 255)

    try:
        if any(p.lower().endswith((".svg", ".svgz")) for p in inputs):
            _ensure_qt_app()
    except Exception as exc:  # noqa: BLE001
        print(f"Qt 初始化失败：{exc}")

    sources = {os.path.normcase(os.path.abspath(p)) for p in inputs}
    planned: set[str] = set()
    done = failed = skipped = 0
    before = after = 0
    started = time.time()

    for index, path in enumerate(inputs, start=1):
        result = convert_one(
            {"path": path, "rel_dir": ""}, opts, index - 1, planned, sources
        )
        status = result.get("status")
        name = os.path.basename(path)
        if status == "done":
            done += 1
            src_size = os.path.getsize(path)
            out_size = int(result.get("out_size") or 0)
            before += src_size
            after += out_size
            print(
                f"[{index}/{len(inputs)}] 完成 {name} → "
                f"{os.path.basename(result.get('out_path', ''))}  "
                f"{_format_bytes(src_size)} → {_format_bytes(out_size)}"
            )
        elif status == "skipped":
            skipped += 1
            print(f"[{index}/{len(inputs)}] 跳过 {name}：{result.get('error')}")
        else:
            failed += 1
            print(f"[{index}/{len(inputs)}] 失败 {name}：{result.get('error')}")

    elapsed = time.time() - started
    ratio = (after - before) / before * 100.0 if before else 0.0
    print("-" * 60)
    print(
        f"完成 {done} · 失败 {failed} · 跳过 {skipped} · 用时 {elapsed:.1f}s\n"
        f"体积 {_format_bytes(before)} → {_format_bytes(after)} ({ratio:+.1f}%)"
    )
    return 0 if failed == 0 else 1


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------
class _Report:
    def __init__(self, path: str):
        self.path = path
        self.lines: list[str] = []
        self.passed = 0
        self.failed = 0
        self.skipped = 0

    def log(self, text: str = "") -> None:
        self.lines.append(text)
        try:
            print(text)
        except Exception:  # noqa: BLE001 - 无控制台时忽略
            pass

    def check(self, name: str, func) -> None:
        try:
            detail = func()
            self.passed += 1
            self.log(f"[PASS] {name}" + (f"  ({detail})" if detail else ""))
        except _SkipTest as exc:
            self.skipped += 1
            self.log(f"[SKIP] {name}  ({exc})")
        except Exception as exc:  # noqa: BLE001
            self.failed += 1
            self.log(f"[FAIL] {name}  ({type(exc).__name__}: {exc})")

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(self.lines) + "\n")


class _SkipTest(Exception):
    pass


def _make_samples(src_dir: str) -> dict[str, str]:
    os.makedirs(src_dir, exist_ok=True)
    samples: dict[str, str] = {}

    # 带透明的渐变样张
    w, h = 800, 600
    import numpy as np

    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[..., 0] = (xx / w * 255).astype(np.uint8)
    arr[..., 1] = (yy / h * 200 + 30).astype(np.uint8)
    arr[..., 2] = 220
    arr[..., 3] = np.clip(255 - (xx / w) * 255, 0, 255).astype(np.uint8)
    rgba = Image.fromarray(arr, "RGBA")
    draw = ImageDraw.Draw(rgba)
    draw.ellipse((80, 80, 360, 360), fill=(255, 255, 255, 220))
    draw.rectangle((420, 220, 720, 480), fill=(20, 30, 90, 160))
    draw.text((96, 400), "PicForge", fill=(255, 255, 255, 255))

    samples["png"] = os.path.join(src_dir, "alpha.png")
    rgba.save(samples["png"])

    samples["webp_src"] = os.path.join(src_dir, "alpha.webp")
    rgba.save(samples["webp_src"], quality=90)

    samples["avif"] = os.path.join(src_dir, "alpha.avif")
    rgba.save(samples["avif"], quality=80)

    samples["jxl"] = os.path.join(src_dir, "alpha.jxl")
    rgba.save(samples["jxl"], quality=90)

    samples["tiff"] = os.path.join(src_dir, "alpha.tiff")
    rgba.save(samples["tiff"])

    samples["bmp_src"] = os.path.join(src_dir, "plain.bmp")
    rgba.convert("RGB").save(samples["bmp_src"])

    # 带 EXIF Orientation=6 与 sRGB 配置的照片
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "PicForge"
    exif[0x0110] = "SelfTest Camera"
    photo = Image.new("RGB", (400, 200), (35, 120, 180))
    pd = ImageDraw.Draw(photo)
    pd.rectangle((20, 20, 180, 180), fill=(250, 220, 60))
    pd.ellipse((240, 40, 360, 160), fill=(240, 60, 60))
    samples["jpg"] = os.path.join(src_dir, "oriented.jpg")
    photo.save(samples["jpg"], quality=95, exif=exif.tobytes(), icc_profile=profile)

    samples["heic"] = os.path.join(src_dir, "photo.heic")
    try:
        photo.save(samples["heic"], quality=85)
    except Exception:  # noqa: BLE001
        samples.pop("heic", None)

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320" '
        'viewBox="0 0 480 320">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#ff7a59"/><stop offset="1" stop-color="#3b5bdb"/>'
        "</linearGradient></defs>"
        '<rect width="480" height="320" fill="url(#g)"/>'
        '<circle cx="150" cy="160" r="84" fill="#ffffff" opacity="0.85"/>'
        '<text x="270" y="172" font-size="34" fill="#101322">PicForge</text>'
        "</svg>"
    )
    samples["svg"] = os.path.join(src_dir, "vector.svg")
    with open(samples["svg"], "w", encoding="utf-8") as handle:
        handle.write(svg)
    return samples


def _convert(src: str, out_dir: str, **overrides) -> dict:
    opts = Options()
    opts.out_dir_mode = "custom"
    opts.out_dir = out_dir
    for key, value in overrides.items():
        setattr(opts, key, value)
    os.makedirs(out_dir, exist_ok=True)
    return convert_one(
        {"path": src, "rel_dir": ""},
        opts,
        0,
        set(),
        {os.path.normcase(os.path.abspath(src))},
    )


def _open_size(path: str) -> tuple[int, int]:
    with Image.open(path) as img:
        img.load()
        return img.size


def run_selftest(root: str) -> int:
    _ensure_qt_app()

    stamp = time.strftime("%Y%m%d_%H%M%S")
    work = os.path.join(os.path.abspath(root), f"PicForge_selftest_{stamp}")
    src_dir = os.path.join(work, "samples")
    out_dir = os.path.join(work, "output")
    os.makedirs(src_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    report = _Report(os.path.join(work, "selftest_report.txt"))
    report.log("PicForge 自检报告")
    report.log(f"时间：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    report.log(f"系统：{platform.platform()}")
    report.log(f"Python：{sys.version.split()[0]}")
    report.log(f"工作目录：{work}")
    report.log("-" * 72)

    try:
        from importlib.metadata import version

        import pillow_heif
        import rawpy

        report.log(
            f"libheif {pillow_heif.libheif_version()} · "
            f"jxl-plugin {version('pillow-jxl-plugin')} · LibRaw {rawpy.libraw_version}"
        )
    except Exception as exc:  # noqa: BLE001
        report.log(f"依赖版本读取失败：{exc}")
    report.log("-" * 72)

    samples = _make_samples(src_dir)
    png = samples["png"]

    # 1. 各输入格式 → PNG
    expected = {
        "png": (800, 600),
        "webp_src": (800, 600),
        "avif": (800, 600),
        "jxl": (800, 600),
        "tiff": (800, 600),
        "bmp_src": (800, 600),
        "heic": (400, 200),
        "svg": (480, 320),
    }
    for key, size in expected.items():
        if key not in samples:
            continue
        src = samples[key]

        def _decode(src=src, size=size, key=key):
            result = _convert(src, os.path.join(out_dir, f"decode_{key}"), out_format="png")
            assert result["status"] == "done", result.get("error")
            got = _open_size(result["out_path"])
            assert got == size, f"尺寸 {got} != {size}"
            return f"{got[0]}×{got[1]}"

        report.check(f"解码 {key.upper()} → PNG", _decode)

    # 2. 方向校正 + EXIF 保留
    def _orientation():
        result = _convert(
            samples["jpg"],
            os.path.join(out_dir, "orientation"),
            out_format="png",
            keep_exif=True,
        )
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            img.load()
            assert img.size == (200, 400), f"方向未校正，尺寸 {img.size}"
            exif = img.getexif()
            assert 0x0112 not in exif, "Orientation 标签未移除"
            assert str(exif.get(0x0110, "")).startswith("SelfTest"), "EXIF 拍摄设备丢失"
        return "200×400，EXIF 保留"

    report.check("EXIF 方向校正与元数据保留", _orientation)

    # 3. ICC 保留
    def _icc():
        result = _convert(
            samples["jpg"], os.path.join(out_dir, "icc"), out_format="png", icc_mode="keep"
        )
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            profile = img.info.get("icc_profile")
            assert profile and len(profile) > 100, "ICC 配置未写入"
        return f"{len(profile)} bytes"

    report.check("ICC 色彩配置保留", _icc)

    # 4. ICC 转 sRGB
    def _srgb():
        result = _convert(
            samples["jpg"], os.path.join(out_dir, "srgb"), out_format="jpg", icc_mode="srgb"
        )
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            assert img.info.get("icc_profile"), "sRGB 配置未写入"
        return "已嵌入 sRGB"

    report.check("色彩配置转换为 sRGB", _srgb)

    # 5. 透明保留（WEBP）
    def _alpha_webp():
        result = _convert(png, os.path.join(out_dir, "alpha_webp"), out_format="webp", quality=92)
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            img.load()
            assert img.mode == "RGBA", f"模式 {img.mode}"
            assert img.getpixel((img.width - 2, img.height - 2))[3] < 40, "透明通道丢失"
        return "alpha 保留"

    report.check("透明背景保留（PNG → WEBP）", _alpha_webp)

    # 6. 透明转白底（JPG）
    def _flatten():
        result = _convert(
            png,
            os.path.join(out_dir, "flatten"),
            out_format="jpg",
            quality=95,
            alpha_mode="white",
        )
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            img.load()
            assert img.mode == "RGB", img.mode
            pixel = img.getpixel((img.width - 2, img.height - 2))
            assert min(pixel) > 244, f"背景未变白：{pixel}"
        return "白底合成"

    report.check("透明转白底（PNG → JPG）", _flatten)

    # 7. 长边缩放
    def _resize():
        result = _convert(
            png,
            os.path.join(out_dir, "resize"),
            out_format="webp",
            resize_mode="long",
            long_edge=400,
            quality=88,
        )
        assert result["status"] == "done", result.get("error")
        got = _open_size(result["out_path"])
        assert got == (400, 300), f"尺寸 {got}"
        return "800×600 → 400×300"

    report.check("按长边等比缩放", _resize)

    # 8. 批量命名模板
    def _naming():
        result = _convert(
            samples["jxl"],
            os.path.join(out_dir, "naming"),
            out_format="png",
            rename_mode="prefix",
            prefix="shot_",
            start_index=5,
            digits=3,
        )
        assert result["status"] == "done", result.get("error")
        assert os.path.basename(result["out_path"]) == "shot_005.png", result["out_path"]
        return "shot_005.png"

    report.check("前缀 + 序号命名", _naming)

    # 9. 跳过已存在
    def _skip():
        target_dir = os.path.join(out_dir, "skip")
        first = _convert(png, target_dir, out_format="png")
        assert first["status"] == "done", first.get("error")
        second = _convert(png, target_dir, out_format="png", conflict="skip")
        assert second["status"] == "skipped", second["status"]
        return "同名文件已跳过"

    report.check("同名文件跳过策略", _skip)

    # 10. 16 位输入降位
    def _16bit():
        import numpy as np

        arr = (np.linspace(0, 65535, 800 * 600, dtype=np.uint16)).reshape(600, 800)
        img16 = Image.fromarray(arr)
        path = os.path.join(src_dir, "gray16.png")
        img16.save(path)
        result = _convert(path, os.path.join(out_dir, "depth16"), out_format="png")
        assert result["status"] == "done", result.get("error")
        with Image.open(result["out_path"]) as img:
            assert img.mode in ("L", "RGB"), img.mode
        return "16 位 → 8 位"

    report.check("16 位灰度图处理", _16bit)

    # 11. 大图（3000 万像素级）
    def _large():
        import numpy as np

        arr = np.zeros((4000, 7500, 3), dtype=np.uint8)
        arr[..., 0] = 90
        arr[..., 1] = 130
        arr[..., 2] = 200
        img = Image.fromarray(arr, "RGB")
        path = os.path.join(src_dir, "large.jpg")
        img.save(path, quality=88)
        del img
        result = _convert(
            path, os.path.join(out_dir, "large"), out_format="jpg", quality=85
        )
        assert result["status"] == "done", result.get("error")
        assert _open_size(result["out_path"]) == (7500, 4000)
        return "7500×4000"

    report.check("高分辨率图片处理", _large)

    # 12. 全部输出格式
    for out_format in ("jpg", "png", "webp", "avif", "tiff", "bmp", "jxl"):
        def _encode(out_format=out_format):
            result = _convert(
                png,
                os.path.join(out_dir, f"encode_{out_format}"),
                out_format=out_format,
                quality=88,
            )
            assert result["status"] == "done", result.get("error")
            with Image.open(result["out_path"]) as img:
                img.load()
            return f"{_format_bytes(result['out_size'])}"

        report.check(f"编码输出 {out_format.upper()}", _encode)

    report.log("-" * 72)
    total = report.passed + report.failed + report.skipped
    report.log(
        f"结果：{report.passed} 通过 / {report.failed} 失败 / {report.skipped} 跳过（共 {total} 项）"
    )
    report.save()
    try:
        print(f"报告已写入：{report.path}")
    except Exception:  # noqa: BLE001
        pass
    return 0 if report.failed == 0 else 1
