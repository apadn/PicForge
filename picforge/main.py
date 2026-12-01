"""程序入口：默认启动 GUI，也支持 --cli 与 --selftest。"""

from __future__ import annotations

import argparse
import os
import sys

from .formats import OUTPUT_FORMATS


def _fix_std_streams() -> None:
    """PyInstaller windowed 模式下 stdout/stderr 为 None，避免 print 崩溃。"""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="PicForge",
        description="PicForge · 本地批量图片格式转换器",
    )
    parser.add_argument("--selftest", metavar="OUTDIR", help="运行内置自检并输出报告")
    parser.add_argument("--cli", action="store_true", help="使用命令行模式批量转换")
    parser.add_argument("inputs", nargs="*", help="输入图片或文件夹（命令行模式）")

    parser.add_argument(
        "--format", default="jpg", choices=[f.key for f in OUTPUT_FORMATS], help="输出格式"
    )
    parser.add_argument("--quality", type=int, default=92, help="输出质量 1-100")
    parser.add_argument("--lossless", action="store_true", help="WebP/AVIF/JXL 无损压缩")
    parser.add_argument(
        "--resize",
        default="keep",
        choices=["keep", "percent", "long", "width", "height", "fit"],
        help="缩放方式",
    )
    parser.add_argument("--percent", type=int, default=100)
    parser.add_argument("--long-edge", type=int, default=2048)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fit-w", type=int, default=1920)
    parser.add_argument("--fit-h", type=int, default=1080)
    parser.add_argument(
        "--alpha", default="keep", choices=["keep", "white", "black", "custom"]
    )
    parser.add_argument("--no-exif", action="store_true", help="不保留 EXIF")
    parser.add_argument("--icc", default="keep", choices=["keep", "srgb", "strip"])
    parser.add_argument("--out", default="picforge_out", help="输出目录")
    parser.add_argument("--prefix", default="", help="前缀命名")
    parser.add_argument("--template", default="", help="命名模板，如 {name}_{index:03d}")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--digits", type=int, default=3)
    parser.add_argument(
        "--conflict", default="rename", choices=["rename", "overwrite", "skip"]
    )
    return parser


def run_gui() -> None:
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from .paths import asset_path
    from .style import build_qss
    from .window import MainWindow

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "PicForge.1"
            )
        except Exception:
            pass

    app = QApplication([sys.argv[0]])
    app.setApplicationName("PicForge")
    app.setApplicationDisplayName("PicForge")
    app.setStyle("Fusion")

    icon_file = asset_path("icon.ico")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))

    font = QFont("Microsoft YaHei UI", 9)
    app.setFont(font)

    assets_dir = os.path.dirname(asset_path("icon.ico"))
    app.setStyleSheet(build_qss(assets_dir))

    window = MainWindow()
    if os.path.exists(icon_file):
        window.setWindowIcon(QIcon(icon_file))
    window.show()

    shot = os.environ.get("PICFORGE_SMOKE_SHOT")
    if shot:
        def _snap() -> None:
            try:
                window.grab().save(shot)
            except Exception:
                pass
            app.quit()

        QTimer.singleShot(1600, _snap)
    elif os.environ.get("PICFORGE_SMOKE"):
        QTimer.singleShot(1500, app.quit)

    app.exec()


def _write_crash_log(exc: BaseException) -> str:
    import tempfile
    import time
    import traceback

    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    folder = os.path.join(base, "PicForge")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        folder = tempfile.gettempdir()
    path = os.path.join(folder, "error.log")
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(
                f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] PicForge 运行异常\n"
            )
            handle.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except OSError:
        pass
    return path


def _run(argv: list[str] | None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        from .cli import run_selftest

        return run_selftest(args.selftest)

    if args.cli:
        from .cli import run_cli

        return run_cli(args)

    run_gui()
    return 0


def main(argv: list[str] | None = None) -> int:
    _fix_std_streams()
    try:
        return _run(argv)
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - 顶层兜底
        path = _write_crash_log(exc)
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "PicForge 运行异常",
                    f"程序遇到了问题，详细日志已写入：\n{path}\n\n{exc}",
                )
        except Exception:
            pass
        return 1
