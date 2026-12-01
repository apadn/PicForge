"""资源路径解析，兼容 PyInstaller 单文件运行。"""

from __future__ import annotations

import os
import sys


def app_root() -> str:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return str(bundle)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset_path(*parts: str) -> str:
    return os.path.join(app_root(), "assets", *parts)
