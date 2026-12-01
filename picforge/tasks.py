"""后台线程：尺寸探测与批量转换，保证界面不卡顿。"""

from __future__ import annotations

import os
import queue
import threading
import time

from PySide6.QtCore import QThread, Signal

from .convert import Options, convert_one
from .imageio import probe_size
from .model import human_size


class ScanWorker(QThread):
    """常驻的尺寸探测线程：逐张读取宽高，不阻塞界面。"""

    probed = Signal(int, str, int, int)  # row, path, width, height
    failed = Signal(int, str, str)  # row, path, reason

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: queue.Queue = queue.Queue()
        self._stopping = False

    def enqueue(self, jobs: list[tuple[int, str]]) -> None:
        for job in jobs:
            self._queue.put(job)

    def stop(self) -> None:
        self._stopping = True
        self._queue.put(None)

    def run(self) -> None:  # noqa: D401
        while not self._stopping:
            job = self._queue.get()
            if job is None or self._stopping:
                break
            row, path = job
            try:
                width, height, _label = probe_size(path)
                if not self._stopping:
                    self.probed.emit(row, path, width, height)
            except Exception as exc:  # noqa: BLE001 - 单张探测失败不影响列表
                if not self._stopping:
                    self.failed.emit(row, path, str(exc))


class ConvertWorker(QThread):
    """顺序执行批量转换，逐张回报进度。"""

    item_state = Signal(int, str)
    item_done = Signal(int, dict)
    progress = Signal(int, int)
    log_line = Signal(str)
    summary = Signal(dict)

    def __init__(self, jobs: list[tuple[int, dict]], opts: Options, parent=None):
        super().__init__(parent)
        self.jobs = jobs
        self.opts = opts
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> None:  # noqa: D401
        total = len(self.jobs)
        done = failed = skipped = 0
        before = after = 0
        errors: list[str] = []
        out_dirs: list[str] = []
        planned: set[str] = set()
        sources = {os.path.normcase(os.path.abspath(job["path"])) for _, job in self.jobs}

        started = time.time()
        self.progress.emit(0, total)

        for index, (row, job) in enumerate(self.jobs):
            if self._cancel.is_set():
                break

            self.item_state.emit(row, "converting")
            path = job["path"]
            name = os.path.basename(path)
            try:
                src_size = os.path.getsize(path)
            except OSError:
                src_size = 0

            result = convert_one(job, self.opts, index, planned, sources)
            result["src_size"] = src_size
            status = result.get("status", "failed")

            if status == "done":
                done += 1
                before += src_size
                after += int(result.get("out_size") or 0)
                out_dir = os.path.dirname(result.get("out_path", ""))
                if out_dir and out_dir not in out_dirs:
                    out_dirs.append(out_dir)
                out_name = os.path.basename(result.get("out_path", ""))
                out_size = int(result.get("out_size") or 0)
                if src_size:
                    ratio = (out_size - src_size) / float(src_size) * 100.0
                    delta = f"{ratio:+.1f}%"
                else:
                    delta = "—"
                self.log_line.emit(
                    f"完成  {name} → {out_name}    "
                    f"{human_size(src_size)} → {human_size(out_size)}  ({delta})"
                )
            elif status == "skipped":
                skipped += 1
                self.log_line.emit(f"跳过  {name}：{result.get('error') or '目标文件已存在'}")
            else:
                failed += 1
                message = result.get("error") or "未知错误"
                errors.append(f"{name}：{message}")
                self.log_line.emit(f"失败  {name}：{message}")

            self.item_done.emit(row, result)
            self.progress.emit(index + 1, total)

        cancelled = self._cancel.is_set()
        stats = {
            "total": total,
            "processed": done + failed + skipped,
            "done": done,
            "failed": failed,
            "skipped": skipped,
            "before": before,
            "after": after,
            "seconds": max(0.0, time.time() - started),
            "cancelled": cancelled,
            "out_dirs": out_dirs,
            "errors": errors,
        }
        self.summary.emit(stats)
