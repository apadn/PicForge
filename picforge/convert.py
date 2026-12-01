"""转换引擎：解码 → 方向校正 → 色彩管理 → 缩放 → 透明处理 → 编码落盘。

设计目标：
    1. 画质优先：Lanczos 缩放、保留 ICC / EXIF、避免二次压缩色偏；
    2. 安全写入：先写临时文件再原子替换，失败不会留下半张图；
    3. 绝不覆盖输入文件本身（同目录同名时自动改名为 *_converted）。
"""

from __future__ import annotations

import io
import os
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageCms

from .formats import label_of, output_format
from .imageio import (
    ImageLoadError,
    apply_orientation,
    has_alpha,
    load_image,
    svg_size,
)

# ---------------------------------------------------------------------------
# 参数
# ---------------------------------------------------------------------------
RESIZE_MODES = (
    ("keep", "保持原始尺寸"),
    ("percent", "按百分比缩放"),
    ("long", "按长边像素"),
    ("width", "指定宽度"),
    ("height", "指定高度"),
    ("fit", "限制在边框内"),
)

ALPHA_MODES = (
    ("keep", "保留透明背景"),
    ("white", "透明转为白色"),
    ("black", "透明转为黑色"),
    ("custom", "透明转为自选颜色"),
)

ICC_MODES = (
    ("keep", "保留原始色彩配置"),
    ("srgb", "转换为 sRGB"),
    ("strip", "移除色彩配置"),
)

RENAME_MODES = (
    ("original", "保留原文件名"),
    ("prefix", "前缀 + 序号"),
    ("template", "自定义模板"),
)

CONFLICT_MODES = (
    ("rename", "自动追加序号"),
    ("overwrite", "覆盖同名文件"),
    ("skip", "跳过已存在文件"),
)

OUT_DIR_MODES = (
    ("source", "与原图相同目录"),
    ("custom", "指定输出文件夹"),
    ("subfolder", "原目录下新建子文件夹"),
)

TEMPLATE_TOKENS = ("name", "index", "date", "time", "w", "h", "format")


@dataclass
class Options:
    out_format: str = "jpg"
    quality: int = 92
    lossless: bool = False

    resize_mode: str = "keep"
    percent: int = 100
    long_edge: int = 2048
    width: int = 1920
    height: int = 1080
    fit_w: int = 1920
    fit_h: int = 1080

    alpha_mode: str = "keep"
    bg_color: tuple[int, int, int] = (255, 255, 255)

    keep_exif: bool = True
    icc_mode: str = "keep"

    out_dir_mode: str = "source"
    out_dir: str = ""
    subfolder: str = "converted"
    preserve_tree: bool = False

    rename_mode: str = "original"
    prefix: str = "image_"
    template: str = "{name}"
    start_index: int = 1
    digits: int = 3
    conflict: str = "rename"


# ---------------------------------------------------------------------------
# 尺寸
# ---------------------------------------------------------------------------
def compute_size(width: int, height: int, opts: Options) -> tuple[int, int]:
    """按参数计算目标像素尺寸，保持宽高比。"""
    width = max(1, int(width))
    height = max(1, int(height))
    mode = opts.resize_mode

    if mode == "percent":
        factor = max(1, int(opts.percent)) / 100.0
    elif mode == "long":
        target = max(1, int(opts.long_edge))
        factor = target / float(max(width, height))
    elif mode == "width":
        factor = max(1, int(opts.width)) / float(width)
    elif mode == "height":
        factor = max(1, int(opts.height)) / float(height)
    elif mode == "fit":
        box_w = max(1, int(opts.fit_w))
        box_h = max(1, int(opts.fit_h))
        factor = min(box_w / float(width), box_h / float(height), 1.0)
    else:  # keep
        return width, height

    out_w = max(1, int(round(width * factor)))
    out_h = max(1, int(round(height * factor)))
    return out_w, out_h


# ---------------------------------------------------------------------------
# 色彩 / 像素
# ---------------------------------------------------------------------------
def srgb_profile_bytes() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def to_srgb(img: Image.Image) -> tuple[Image.Image, bytes]:
    """把带 ICC 的图片转换到 sRGB，透明通道单独保留。"""
    icc = img.info.get("icc_profile")
    if not icc:
        out = img.copy()
        out.info["icc_profile"] = srgb_profile_bytes()
        return out, out.info["icc_profile"]
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        dst = ImageCms.createProfile("sRGB")
        alpha = img.getchannel("A") if has_alpha(img) else None
        base = img.convert("RGB")
        converted = ImageCms.profileToProfile(
            base,
            src,
            dst,
            outputMode="RGB",
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
        )
        if alpha is not None:
            if alpha.size != converted.size:
                alpha = alpha.resize(converted.size, Image.Resampling.LANCZOS)
            converted.putalpha(alpha)
        profile = srgb_profile_bytes()
        converted.info["icc_profile"] = profile
        return converted, profile
    except Exception:  # noqa: BLE001 - 色彩转换失败时退回原图
        out = img.copy()
        out.info["icc_profile"] = srgb_profile_bytes()
        return out, out.info["icc_profile"]


def to_8bit(img: Image.Image) -> Image.Image:
    """把 16 位 / 32 位 / 浮点图转成 8 位，避免保存主流格式失败。"""
    mode = img.mode
    if mode in ("I;16", "I;16B", "I;16L", "I;16N"):
        arr = np.asarray(img, dtype=np.float32) / 257.0
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    if mode == "I":
        arr = np.asarray(img, dtype=np.float32)
        peak = float(arr.max()) if arr.size else 255.0
        if peak > 255:
            arr = arr * (255.0 / peak)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    if mode == "F":
        arr = np.asarray(img, dtype=np.float32)
        peak = float(arr.max()) if arr.size else 1.0
        arr = arr * 255.0 if peak <= 1.0 else arr * (255.0 / peak)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    if mode == "1":
        return img.convert("L")
    return img


def flatten(img: Image.Image, bg: tuple[int, int, int]) -> Image.Image:
    """把透明像素合成到指定背景色上。"""
    if has_alpha(img):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (bg[0], bg[1], bg[2], 255))
        canvas.alpha_composite(rgba)
        out = canvas.convert("RGB")
        canvas.close()
        if rgba is not img:
            rgba.close()
        return out
    if img.mode in ("RGB", "L"):
        return img
    return img.convert("RGB")


def keep_alpha(img: Image.Image, fmt_key: str) -> Image.Image:
    """保留透明通道时的模式规范化。"""
    if img.mode == "P":
        return img.convert("RGBA" if has_alpha(img) else "RGB")
    if img.mode in ("LA", "La"):
        return img.convert("RGBA")
    if img.mode in ("RGB", "RGBA", "L"):
        out = img
    else:
        out = img.convert("RGBA" if has_alpha(img) else "RGB")
    # WebP / AVIF / JXL 的灰度支持不完整，统一转 RGB(A)
    if fmt_key in ("webp", "avif", "jxl") and out.mode in ("L", "LA"):
        out = out.convert("RGB" if out.mode == "L" else "RGBA")
    return out


def filtered_exif(exif_bytes: bytes | None) -> bytes | None:
    """保留 EXIF，但移除 Orientation，避免看图软件二次旋转。"""
    if not exif_bytes:
        return None
    try:
        exif = Image.Exif()
        exif.load(exif_bytes)
        if 0x0112 in exif:
            del exif[0x0112]
        return exif.tobytes()
    except Exception:  # noqa: BLE001
        return None


def sane_dpi(dpi) -> tuple[int, int] | None:
    try:
        if isinstance(dpi, (tuple, list)) and len(dpi) >= 2:
            x = float(dpi[0])
            y = float(dpi[1])
            if 1 <= x <= 5000 and 1 <= y <= 5000:
                return int(round(x)), int(round(y))
    except (TypeError, ValueError):
        return None
    return None


# ---------------------------------------------------------------------------
# 命名与输出路径
# ---------------------------------------------------------------------------
_INVALID_CHARS = set('<>:"/\\|?*')
_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


def sanitize_stem(name: str) -> str:
    name = "".join("_" if (ch in _INVALID_CHARS or ord(ch) < 32) else ch for ch in str(name))
    name = name.strip().rstrip(" .")
    if not name:
        name = "image"
    if name.upper() in _RESERVED:
        name = "_" + name
    return name[:160]


def sanitize_dir(name: str) -> str:
    name = "".join("_" if (ch in _INVALID_CHARS or ord(ch) < 32) else ch for ch in str(name))
    name = name.strip().strip(" .")
    return name or "converted"


def validate_template(template: str) -> None:
    sample = {
        "name": "photo",
        "index": 1,
        "date": "20260101",
        "time": "120000",
        "w": 1920,
        "h": 1080,
        "format": "JPG",
    }
    try:
        template.format_map(sample)
    except KeyError as exc:
        raise ValueError(f"命名模板包含未知占位符 {{{exc.args[0]}}}") from None
    except (ValueError, IndexError) as exc:
        raise ValueError(f"命名模板格式有误：{exc}") from None


def build_stem(item: dict, opts: Options, index: int, width: int, height: int) -> str:
    if opts.rename_mode == "prefix":
        number = max(0, int(opts.start_index)) + index
        stem = f"{opts.prefix}{number:0{max(1, int(opts.digits))}d}"
    elif opts.rename_mode == "template":
        now = time.localtime()
        ctx = {
            "name": os.path.splitext(os.path.basename(item["path"]))[0],
            "index": max(0, int(opts.start_index)) + index,
            "date": time.strftime("%Y%m%d", now),
            "time": time.strftime("%H%M%S", now),
            "w": width,
            "h": height,
            "format": label_of(item["path"]),
        }
        try:
            stem = opts.template.format_map(ctx)
        except (KeyError, ValueError, IndexError):
            stem = ctx["name"]
    else:
        stem = os.path.splitext(os.path.basename(item["path"]))[0]
    return sanitize_stem(stem)


def output_directory(item: dict, opts: Options) -> str:
    src_dir = os.path.dirname(item["path"])
    if opts.out_dir_mode == "subfolder":
        return os.path.join(src_dir, sanitize_dir(opts.subfolder))
    if opts.out_dir_mode == "custom" and opts.out_dir:
        base = opts.out_dir
        rel = item.get("rel_dir") or ""
        if opts.preserve_tree and rel:
            base = os.path.join(base, rel)
        return base
    return src_dir


def resolve_output_path(
    item: dict,
    opts: Options,
    index: int,
    width: int,
    height: int,
    planned: set[str],
    sources: set[str],
) -> tuple[str, bool]:
    """返回 (输出路径, 是否应跳过)。"""
    out_dir = output_directory(item, opts)
    stem = build_stem(item, opts, index, width, height)
    ext = opts.out_format
    candidate = os.path.join(out_dir, f"{stem}.{ext}")

    def key(p: str) -> str:
        return os.path.normcase(os.path.abspath(p))

    src_key = key(item["path"])
    exists = os.path.exists(candidate)

    def is_collision(p: str) -> bool:
        k = key(p)
        return k in planned or k in sources or os.path.exists(p)

    # 任何情况下都不能覆盖本批次正在读取的输入文件
    if key(candidate) == src_key:
        candidate = os.path.join(out_dir, f"{stem}_converted.{ext}")

    if opts.conflict == "skip" and (exists or key(candidate) in planned):
        return candidate, True

    if opts.conflict == "rename" or key(candidate) in sources or key(candidate) == src_key:
        counter = 1
        base_stem = stem
        while is_collision(candidate):
            candidate = os.path.join(out_dir, f"{base_stem}_{counter}.{ext}")
            counter += 1
            if counter > 99999:
                break
    elif opts.conflict == "overwrite":
        # 同批次内部仍要避免互相覆盖
        if key(candidate) in planned:
            counter = 1
            base_stem = stem
            while key(candidate) in planned:
                candidate = os.path.join(out_dir, f"{base_stem}_{counter}.{ext}")
                counter += 1

    planned.add(key(candidate))
    return candidate, False


# ---------------------------------------------------------------------------
# 编码
# ---------------------------------------------------------------------------
def save_image(
    img: Image.Image,
    path: str,
    opts: Options,
    exif: bytes | None,
    icc: bytes | None,
    dpi: tuple[int, int] | None,
) -> None:
    fmt = output_format(opts.out_format)
    q = max(1, min(100, int(opts.quality)))
    params: dict = {}

    if fmt.key == "jpg":
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        if dpi:
            params["dpi"] = dpi
        params.update(
            quality=q,
            optimize=True,
            progressive=True,
            subsampling=0 if q >= 95 else (1 if q >= 90 else 2),
        )
    elif fmt.key == "png":
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        if dpi:
            params["dpi"] = dpi
        params.update(compress_level=6, optimize=img.width * img.height < 30_000_000)
    elif fmt.key == "webp":
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        params.update(
            quality=q,
            method=6,
            lossless=bool(opts.lossless),
            alpha_quality=100,
            exact=False,
        )
    elif fmt.key == "avif":
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        if dpi:
            params["dpi"] = dpi
        params.update(
            quality=100 if opts.lossless else q,
            lossless=bool(opts.lossless),
            speed=5,
            subsampling="4:4:4" if (opts.lossless or q >= 95) else "4:2:0",
        )
    elif fmt.key == "tiff":
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        if dpi:
            params["dpi"] = dpi
        params.update(compression="tiff_adobe_deflate")
    elif fmt.key == "jxl":
        if icc:
            params["icc_profile"] = icc
        params.update(quality=q, lossless=bool(opts.lossless), effort=7)
    elif fmt.key == "bmp":
        params = {}
    else:
        raise ValueError(f"不支持的输出格式：{fmt.key}")

    tmp = os.path.join(
        os.path.dirname(path),
        f".~picforge_{os.getpid()}_{time.time_ns()}_{os.path.basename(path)}",
    )
    try:
        img.save(tmp, format=fmt.pillow_format, **params)
        os.replace(tmp, path)
    except TypeError:
        # 个别编码器不接受某些关键字，退化为最小参数集重试
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        minimal: dict = {}
        if fmt.pillow_format in ("JPEG", "WEBP", "AVIF", "JXL"):
            minimal["quality"] = 100 if opts.lossless else q
        img.save(tmp, format=fmt.pillow_format, **minimal)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# 单张转换
# ---------------------------------------------------------------------------
def _fail(message: str) -> dict:
    return {"status": "failed", "error": message, "out_path": "", "out_size": 0}


def convert_one(
    item: dict,
    opts: Options,
    index: int,
    planned: set[str],
    sources: set[str],
) -> dict:
    path = item["path"]
    fmt = output_format(opts.out_format)
    img: Image.Image | None = None
    replaced: list[Image.Image] = []

    def track(new_img: Image.Image) -> Image.Image:
        replaced.append(new_img)
        return new_img

    try:
        # 1) 解码（SVG 直接按目标尺寸矢量渲染）
        pre_resized = False
        if path.lower().endswith((".svg", ".svgz")):
            base_w, base_h = svg_size(path)
            target_w, target_h = compute_size(base_w, base_h, opts)
            img = load_image(path, svg_target=(target_w, target_h))
            pre_resized = True
        else:
            img = load_image(path)

        orig_w, orig_h = img.size
        orig_exif = img.info.get("exif")
        orig_icc = img.info.get("icc_profile")
        orig_dpi = img.info.get("dpi")

        # 2) 位深 / 方向
        img = track(to_8bit(img))
        oriented = apply_orientation(img)
        if oriented is not img:
            img = track(oriented)

        # 3) 色彩管理
        out_icc: bytes | None = None
        if img.mode in ("CMYK", "YCbCr"):
            if orig_icc:
                img, out_icc = to_srgb(img)
            else:
                img = track(img.convert("RGB"))
        if opts.icc_mode == "srgb":
            if out_icc is None:
                img, out_icc = to_srgb(img)
        elif opts.icc_mode == "keep":
            out_icc = out_icc or orig_icc
        else:
            out_icc = None

        # 4) 缩放
        if not pre_resized:
            target_w, target_h = compute_size(img.width, img.height, opts)
            if (target_w, target_h) != img.size:
                img = track(
                    img.resize(
                        (target_w, target_h),
                        Image.Resampling.LANCZOS,
                        reducing_gap=3.0,
                    )
                )

        # 5) 透明处理 / 模式规范化
        if not fmt.supports_alpha:
            img = track(flatten(img, opts.bg_color))
        elif opts.alpha_mode == "keep":
            img = track(keep_alpha(img, fmt.key))
        else:
            img = track(flatten(img, opts.bg_color))

        final_w, final_h = img.size

        # 6) 输出路径（命名可能用到最终尺寸）
        out_path, should_skip = resolve_output_path(
            item, opts, index, final_w, final_h, planned, sources
        )
        if should_skip:
            return {
                "status": "skipped",
                "error": "目标文件已存在",
                "out_path": out_path,
                "out_size": os.path.getsize(out_path) if os.path.exists(out_path) else 0,
            }

        # 7) 元数据
        exif = filtered_exif(orig_exif) if (opts.keep_exif and fmt.supports_exif) else None
        icc = out_icc if fmt.supports_icc else None
        dpi = sane_dpi(orig_dpi)

        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        save_image(img, out_path, opts, exif, icc, dpi)

        return {
            "status": "done",
            "error": "",
            "out_path": out_path,
            "out_size": os.path.getsize(out_path),
        }
    except ImageLoadError as exc:
        return _fail(str(exc))
    except PermissionError:
        return _fail("没有写入权限，请更换输出目录")
    except OSError as exc:
        return _fail(f"文件读写失败：{exc}")
    except MemoryError:
        return _fail("内存不足，图片尺寸过大")
    except Exception as exc:  # noqa: BLE001 - 单张失败不影响整批
        return _fail(f"转换失败：{exc}")
    finally:
        for image in reversed(replaced):
            try:
                image.close()
            except Exception:
                pass
        if img is not None:
            try:
                img.close()
            except Exception:
                pass
