"""图像解码层：统一把各种输入格式读成 Pillow 图像。

- HEIC / HEIF : pillow-heif (libheif)
- AVIF         : Pillow 原生 libavif
- JXL          : pillow-jxl-plugin (libjxl)
- RAW          : rawpy (LibRaw)
- SVG          : Qt QSvgRenderer 矢量渲染（无第三方 cairo 依赖）
- 其它         : Pillow
"""

from __future__ import annotations

import gzip
import io
import os

from PIL import Image, ImageOps

import pillow_heif
import pillow_jxl  # noqa: F401  导入即注册 JXL 插件
import PIL.AvifImagePlugin  # noqa: F401  确保 AVIF 插件注册
import PIL.Jpeg2KImagePlugin  # noqa: F401

from .formats import ext_of, is_raw, is_svg

# 允许处理高像素图片（约 4 亿像素），同时保留对异常文件的兜底保护
Image.MAX_IMAGE_PIXELS = 400_000_000

try:
    pillow_heif.register_heif_opener(thumbnails=False)
except TypeError:  # 兼容旧版本参数
    pillow_heif.register_heif_opener()

try:
    import rawpy
except Exception:  # pragma: no cover - 缺少 rawpy 时 RAW 功能降级
    rawpy = None

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


class ImageLoadError(Exception):
    """解码失败时抛出，携带用户可读的信息。"""


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _read_all(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _open_with_pillow(path: str) -> Image.Image:
    """打开并完整载入图片，兼容中文/特殊字符路径。"""
    last_error: Exception | None = None
    try:
        img = Image.open(path)
        img.load()
        return img
    except Exception as exc:  # noqa: BLE001 - 需要兜底重试
        last_error = exc
    try:
        img = Image.open(io.BytesIO(_read_all(path)))
        img.load()
        return img
    except Exception:
        raise ImageLoadError(f"无法识别的图片或文件已损坏（{type(last_error).__name__}）") from last_error


def has_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA", "PA", "RGBa", "La"):
        return True
    if img.mode == "P" and "transparency" in img.info:
        return True
    return "transparency" in img.info


# ---------------------------------------------------------------------------
# SVG 渲染
# ---------------------------------------------------------------------------
def _svg_payload(path: str) -> bytes:
    data = _read_all(path)
    if ext_of(path) == ".svgz" or data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except OSError:
            pass
    return data


def _svg_renderer(path: str) -> QSvgRenderer:
    renderer = QSvgRenderer(QByteArray(_svg_payload(path)))
    if not renderer.isValid():
        raise ImageLoadError("SVG 文件无法解析")
    return renderer


def svg_size(path: str) -> tuple[int, int]:
    renderer = _svg_renderer(path)
    size = renderer.defaultSize()
    if size.width() > 0 and size.height() > 0:
        return int(size.width()), int(size.height())
    box = renderer.viewBoxF()
    if box.width() > 0 and box.height() > 0:
        return max(1, int(box.width())), max(1, int(box.height()))
    return 1024, 1024


def render_svg(path: str, size: tuple[int, int] | None = None) -> Image.Image:
    """把 SVG 矢量渲染为位图，按目标尺寸输出，避免二次放大失真。"""
    renderer = _svg_renderer(path)
    default_w, default_h = svg_size(path)
    target_w, target_h = size or (default_w, default_h)
    # 限制极端尺寸，避免内存被恶意文件撑爆
    limit = 32767
    target_w = max(1, min(int(target_w), limit))
    target_h = max(1, min(int(target_h), limit))

    qimage = QImage(target_w, target_h, QImage.Format_ARGB32_Premultiplied)
    qimage.fill(Qt.transparent)
    painter = QPainter(qimage)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    try:
        renderer.render(painter, QRectF(0, 0, target_w, target_h))
    finally:
        painter.end()

    rgba = qimage.convertToFormat(QImage.Format_RGBA8888)
    buffer = bytes(rgba.constBits())
    img = Image.frombuffer(
        "RGBA", (rgba.width(), rgba.height()), buffer, "raw", "RGBA", rgba.bytesPerLine(), 1
    ).copy()
    img.info["dpi"] = (96, 96)
    return img


# ---------------------------------------------------------------------------
# RAW 解码
# ---------------------------------------------------------------------------
def _open_raw(path: str):
    if rawpy is None:
        raise ImageLoadError("缺少 RAW 解码组件（rawpy）")
    try:
        return rawpy.imread(path)
    except Exception:
        try:
            return rawpy.imread(io.BytesIO(_read_all(path)))
        except Exception as exc:  # noqa: BLE001
            raise ImageLoadError(f"RAW 文件无法解码：{exc}") from exc


def _load_raw(path: str) -> Image.Image:
    raw = _open_raw(path)
    try:
        array = raw.postprocess(
            use_camera_wb=True,
            output_bps=8,
            output_color=rawpy.ColorSpace.sRGB,
            no_auto_bright=False,
            gamma=(2.222, 4.5),
            demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,
            half_size=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise ImageLoadError(f"RAW 图像处理失败：{exc}") from exc
    finally:
        try:
            raw.close()
        except Exception:
            pass
    img = Image.fromarray(array)
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGB")
    return img


# ---------------------------------------------------------------------------
# 对外接口
# ---------------------------------------------------------------------------
def probe_size(path: str) -> tuple[int, int, str]:
    """快速读取宽高（不解码整张图），返回 (宽, 高, 格式标签)。

    失败时抛出异常，由调用方决定如何展示。
    """
    if is_svg(path):
        w, h = svg_size(path)
        return w, h, "SVG"
    if is_raw(path):
        raw = _open_raw(path)
        try:
            sizes = raw.sizes
            width = getattr(sizes, "width", None) or sizes[0]
            height = getattr(sizes, "height", None) or sizes[1]
        finally:
            try:
                raw.close()
            except Exception:
                pass
        return int(width), int(height), "RAW"
    img = _open_with_pillow(path)
    try:
        fmt = (img.format or ext_of(path).lstrip(".")).upper()
        return img.width, img.height, fmt
    finally:
        img.close()


def load_image(path: str, svg_target: tuple[int, int] | None = None) -> Image.Image:
    """解码任意受支持格式，返回载入内存的 Pillow 图像。"""
    try:
        if is_svg(path):
            return render_svg(path, svg_target)
        if is_raw(path):
            return _load_raw(path)
        img = _open_with_pillow(path)
        # 多帧图像取第一帧（GIF / APNG / HEIC 连拍等）
        try:
            img.seek(0)
        except (EOFError, ValueError, AttributeError):
            pass
        return img
    except ImageLoadError:
        raise
    except MemoryError as exc:
        raise ImageLoadError("内存不足，图片尺寸过大") from exc
    except Exception as exc:  # noqa: BLE001
        raise ImageLoadError(f"读取失败：{exc}") from exc


def apply_orientation(img: Image.Image) -> Image.Image:
    """按 EXIF Orientation 旋转像素，保证方向正确（会移除该标签）。"""
    try:
        return ImageOps.exif_transpose(img)
    except Exception:
        return img
