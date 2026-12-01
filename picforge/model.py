"""图片列表的数据模型（QAbstractTableModel），支持大批量行。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont

from .formats import label_of

STATUS_TEXT = {
    "pending": "等待中",
    "converting": "转换中",
    "done": "完成",
    "failed": "失败",
    "skipped": "已跳过",
}

STATUS_COLOR = {
    "pending": QColor("#8A90A2"),
    "converting": QColor("#4F46E5"),
    "done": QColor("#0E9F6E"),
    "failed": QColor("#DC2626"),
    "skipped": QColor("#B45309"),
}

COLUMNS = (
    ("文件名", 300),
    ("格式", 84),
    ("尺寸", 116),
    ("原始大小", 104),
    ("状态", 96),
    ("输出大小", 104),
    ("体积变化", 92),
)


def human_size(size: int | None) -> str:
    if size is None:
        return "—"
    try:
        value = float(size)
    except (TypeError, ValueError):
        return "—"
    if value < 1024:
        return f"{int(value)} B"
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024 or unit == "TB":
            if value >= 100:
                return f"{value:.0f} {unit}"
            if value >= 10:
                return f"{value:.1f} {unit}"
            return f"{value:.2f} {unit}"
    return f"{value:.2f} TB"


@dataclass
class ImageItem:
    path: str
    name: str
    fmt: str
    size: int
    width: int = 0
    height: int = 0
    rel_dir: str = ""
    status: str = "pending"
    out_size: int | None = None
    out_path: str = ""
    error: str = ""

    def to_job(self) -> dict:
        return {
            "path": self.path,
            "rel_dir": self.rel_dir,
        }


class ImageTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[ImageItem] = []
        self._bold = QFont()
        self._bold.setBold(True)

    # ------------------------------------------------------------------
    # Qt 模型接口
    # ------------------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return len(self.items)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        if parent.isValid():
            return 0
        return len(COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return COLUMNS[section][0]
        if role == Qt.TextAlignmentRole and orientation == Qt.Horizontal:
            return int(Qt.AlignLeft | Qt.AlignVCenter) if section == 0 else int(Qt.AlignCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self.items)):
            return None
        item = self.items[index.row()]
        col = index.column()

        if role == Qt.DisplayRole:
            if col == 0:
                return item.name
            if col == 1:
                return item.fmt
            if col == 2:
                if item.width and item.height:
                    return f"{item.width} × {item.height}"
                if item.error or item.status != "pending":
                    return "—"
                return "读取中…"
            if col == 3:
                return human_size(item.size)
            if col == 4:
                return STATUS_TEXT.get(item.status, item.status)
            if col == 5:
                return human_size(item.out_size) if item.status in ("done", "skipped") else "—"
            if col == 6:
                if item.status != "done" or not item.size or not item.out_size:
                    return "—"
                ratio = (item.out_size - item.size) / float(item.size) * 100.0
                if abs(ratio) < 0.05:
                    return "0%"
                return f"{ratio:+.1f}%"
            return None

        if role == Qt.TextAlignmentRole:
            if col == 0:
                return int(Qt.AlignLeft | Qt.AlignVCenter)
            if col in (2, 6):
                return int(Qt.AlignCenter)
            return int(Qt.AlignRight | Qt.AlignVCenter) if col in (3, 5) else int(Qt.AlignCenter)

        if role == Qt.ForegroundRole:
            if col == 4:
                return STATUS_COLOR.get(item.status, QColor("#3C4256"))
            if col == 6 and item.status == "done" and item.size and item.out_size:
                ratio = (item.out_size - item.size) / float(item.size)
                if ratio < -0.001:
                    return QColor("#0E9F6E")
                if ratio > 0.001:
                    return QColor("#C2410C")
            return None

        if role == Qt.FontRole:
            if col in (0, 4):
                return self._bold if col == 4 else None
            return None

        if role == Qt.ToolTipRole:
            parts = [item.path]
            if item.error:
                parts.append(f"问题：{item.error}")
            if item.out_path:
                parts.append(f"输出：{item.out_path}")
            return "\n".join(parts)

        return None

    # ------------------------------------------------------------------
    # 数据集操作
    # ------------------------------------------------------------------
    def add_items(self, items: list[ImageItem]) -> tuple[int, int]:
        if not items:
            return 0, 0
        start = len(self.items)
        self.beginInsertRows(QModelIndex(), start, start + len(items) - 1)
        self.items.extend(items)
        self.endInsertRows()
        return start, start + len(items) - 1

    def clear(self) -> None:
        if not self.items:
            return
        self.beginResetModel()
        self.items = []
        self.endResetModel()

    def remove_rows(self, rows: list[int]) -> None:
        for row in sorted(set(rows), reverse=True):
            if 0 <= row < len(self.items):
                self.beginRemoveRows(QModelIndex(), row, row)
                del self.items[row]
                self.endRemoveRows()

    def reset_statuses(self) -> None:
        for i, item in enumerate(self.items):
            item.status = "pending"
            item.out_size = None
            item.out_path = ""
            item.error = ""
            self._refresh(i)

    def set_status(self, row: int, status: str, error: str = "") -> None:
        if 0 <= row < len(self.items):
            item = self.items[row]
            item.status = status
            item.error = error
            self._refresh(row)

    def set_probe(self, row: int, width: int, height: int) -> None:
        if 0 <= row < len(self.items):
            item = self.items[row]
            item.width = width
            item.height = height
            self._refresh(row)

    def set_result(self, row: int, payload: dict) -> None:
        if not (0 <= row < len(self.items)):
            return
        item = self.items[row]
        item.status = payload.get("status", "failed")
        item.out_size = payload.get("out_size") or None
        item.out_path = payload.get("out_path", "")
        item.error = payload.get("error", "")
        self._refresh(row)

    def item_at(self, row: int) -> ImageItem | None:
        if 0 <= row < len(self.items):
            return self.items[row]
        return None

    def _refresh(self, row: int) -> None:
        left = self.index(row, 0)
        right = self.index(row, len(COLUMNS) - 1)
        self.dataChanged.emit(left, right)

    def total_size(self) -> int:
        return sum(max(0, i.size) for i in self.items)

    def format_label(self, path: str) -> str:
        return label_of(path)
