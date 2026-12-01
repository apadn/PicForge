"""图片格式注册表：扩展名识别、类型标签、文件对话框过滤串。

所有判断都只依赖文件内容/扩展名，不访问网络。
"""

from __future__ import annotations

import os
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# RAW 扩展名（由 rawpy / LibRaw 解码）
# ---------------------------------------------------------------------------
RAW_EXTS: tuple[str, ...] = (
    # Canon
    ".cr2", ".cr3", ".crw", ".ciff",
    # Nikon
    ".nef", ".nrw",
    # Sony
    ".arw", ".sr2", ".srf",
    # Fujifilm
    ".raf",
    # Panasonic / Leica
    ".rw2", ".raw", ".rwl",
    # Olympus / OM System
    ".orf",
    # Pentax
    ".pef", ".ptx",
    # Samsung
    ".srw",
    # Adobe / 通用
    ".dng",
    # Hasselblad
    ".3fr", ".fff",
    # Phase One
    ".iiq", ".cap", ".eip",
    # Kodak
    ".dcr", ".dcs", ".kdc",
    # Minolta
    ".mrw", ".mdc",
    # Sigma
    ".x3f",
    # Epson / Casio / 其它
    ".erf", ".bay", ".mos", ".gpr", ".cs1", ".dc2", ".qtk", ".r3d",
)


@dataclass(frozen=True)
class Family:
    """一类输入格式。"""

    key: str
    label: str
    exts: tuple[str, ...]


# 顺序即文件对话框中的展示顺序
FAMILIES: tuple[Family, ...] = (
    Family("jpeg", "JPEG", (".jpg", ".jpeg", ".jpe", ".jfif", ".jif", ".jfi")),
    Family("png", "PNG", (".png", ".apng")),
    Family("webp", "WEBP", (".webp",)),
    Family("avif", "AVIF", (".avif", ".avifs")),
    Family("heif", "HEIC", (".heic", ".heif", ".hif", ".heics", ".heifs")),
    Family("jxl", "JXL", (".jxl",)),
    Family("raw", "RAW", RAW_EXTS),
    Family("tiff", "TIFF", (".tif", ".tiff")),
    Family("bmp", "BMP", (".bmp", ".dib", ".rle")),
    Family("svg", "SVG", (".svg", ".svgz")),
    Family("gif", "GIF", (".gif",)),
    Family("jp2", "JPEG 2000", (".jp2", ".j2k", ".jpx", ".jpf", ".jpm", ".mj2")),
    Family("tga", "TGA", (".tga", ".icb", ".vda", ".vst")),
    Family("psd", "PSD", (".psd", ".psb")),
    Family("ico", "ICO", (".ico",)),
    Family("pnm", "PNM", (".ppm", ".pgm", ".pbm", ".pnm")),
    Family("pcx", "PCX", (".pcx",)),
    Family("qoi", "QOI", (".qoi",)),
    Family("dds", "DDS", (".dds",)),
    Family("hdr", "HDR", (".hdr",)),
)

_EXT_TO_FAMILY: dict[str, Family] = {}
for _family in FAMILIES:
    for _ext in _family.exts:
        _EXT_TO_FAMILY[_ext] = _family

ALL_EXTS: tuple[str, ...] = tuple(_EXT_TO_FAMILY.keys())


def ext_of(path: str) -> str:
    """返回小写扩展名（含点）。"""
    return os.path.splitext(path)[1].lower()


def family_of(path: str) -> Family | None:
    return _EXT_TO_FAMILY.get(ext_of(path))


def label_of(path: str) -> str:
    family = family_of(path)
    return family.label if family else (ext_of(path).lstrip(".").upper() or "未知")


def is_supported(path: str) -> bool:
    return ext_of(path) in _EXT_TO_FAMILY


def is_raw(path: str) -> bool:
    family = family_of(path)
    return bool(family and family.key == "raw")


def is_svg(path: str) -> bool:
    family = family_of(path)
    return bool(family and family.key == "svg")


def supported_extensions_text() -> str:
    """用于界面提示的支持格式文本。"""
    labels = [f.label for f in FAMILIES if f.key != "raw"]
    labels.insert(6, "RAW")
    return " / ".join(labels)


def file_dialog_filter() -> str:
    patterns = " ".join(f"*{ext}" for ext in ALL_EXTS)
    return (
        f"图片文件 ({patterns});;"
        "常用图片 (*.jpg *.jpeg *.png *.webp *.heic *.heif *.avif *.jxl "
        "*.tif *.tiff *.bmp *.svg *.raw *.dng);;"
        "所有文件 (*.*)"
    )


# ---------------------------------------------------------------------------
# 输出格式
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class OutputFormat:
    key: str
    label: str
    description: str
    supports_alpha: bool
    supports_exif: bool
    supports_icc: bool
    lossless_capable: bool
    pillow_format: str


OUTPUT_FORMATS: tuple[OutputFormat, ...] = (
    OutputFormat("jpg", "JPG", "通用照片格式，体积小、兼容性最好", False, True, True, False, "JPEG"),
    OutputFormat("png", "PNG", "无损输出，支持透明背景", True, True, True, True, "PNG"),
    OutputFormat("webp", "WEBP", "体积小，支持透明与无损", True, True, True, True, "WEBP"),
    OutputFormat("avif", "AVIF", "新一代高压缩格式，支持透明", True, True, True, True, "AVIF"),
    OutputFormat("tiff", "TIFF", "印刷/存档用无损格式", True, True, True, True, "TIFF"),
    OutputFormat("bmp", "BMP", "无压缩位图，兼容性极强", False, False, False, False, "BMP"),
    OutputFormat("jxl", "JXL", "JPEG XL，兼顾质量与体积", True, False, True, True, "JXL"),
)

_OUTPUT_BY_KEY: dict[str, OutputFormat] = {f.key: f for f in OUTPUT_FORMATS}


def output_format(key: str) -> OutputFormat:
    return _OUTPUT_BY_KEY[key]


def output_ext(key: str) -> str:
    return key


def output_filter() -> str:
    return ";;".join(f"{f.label} 图片 (*.{f.key})" for f in OUTPUT_FORMATS)
