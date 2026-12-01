"""PicForge 主界面。"""

from __future__ import annotations

import os
import time

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .convert import (
    ALPHA_MODES,
    CONFLICT_MODES,
    ICC_MODES,
    OUT_DIR_MODES,
    RENAME_MODES,
    RESIZE_MODES,
    Options,
    sanitize_stem,
    validate_template,
)
from .formats import (
    OUTPUT_FORMATS,
    file_dialog_filter,
    is_supported,
    output_format as get_output_format,
)
from .model import ImageItem, ImageTableModel, human_size
from .paths import asset_path
from .tasks import ConvertWorker, ScanWorker


# ---------------------------------------------------------------------------
# 列表视图（空状态绘制）
# ---------------------------------------------------------------------------
class ImageTableView(QTableView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_active = False

    def set_drag_active(self, active: bool) -> None:
        if self._drag_active != active:
            self._drag_active = active
            self.viewport().update()

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        model = self.model()
        if model is None or model.rowCount() > 0:
            return

        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.viewport().rect().adjusted(16, 16, -16, -16)
        border = QColor("#9AA0F0") if self._drag_active else QColor("#D9DDE8")
        pen = QPen(border, 2.4 if self._drag_active else 1.6, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor("#F7F8FE") if self._drag_active else QColor("#FEFEFF"))
        painter.drawRoundedRect(rect, 16, 16)

        cx = rect.center().x()
        cy = rect.center().y()
        # 图标
        icon = rect.adjusted(0, -96, 0, 0)
        icon_rect = icon.__class__(cx - 34, cy - 110, 68, 68)
        painter.setPen(QPen(QColor("#C9CDF6"), 1.2))
        painter.setBrush(QColor("#EEF0FF"))
        painter.drawRoundedRect(icon_rect, 16, 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#4F46E5"))
        painter.drawEllipse(cx - 16, cy - 98, 11, 11)
        painter.setBrush(QColor("#7C83E8"))
        path = [
            (cx - 24, cy - 56),
            (cx - 4, cy - 80),
            (cx + 10, cy - 64),
            (cx + 20, cy - 74),
            (cx + 26, cy - 56),
        ]
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPolygonF

        painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in path]))

        # 文案
        title_font = QFont("Microsoft YaHei UI", 13)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor("#242836"))
        painter.drawText(
            rect.__class__(cx - 320, cy - 24, 640, 32),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "拖拽图片或文件夹到这里" if not self._drag_active else "松开鼠标即可添加",
        )

        sub_font = QFont("Microsoft YaHei UI", 10)
        painter.setFont(sub_font)
        painter.setPen(QColor("#8A90A2"))
        painter.drawText(
            rect.__class__(cx - 340, cy + 12, 680, 26),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "支持 HEIC / HEIF / AVIF / WEBP / JXL / RAW / TIFF / BMP / SVG 等 20 种格式",
        )
        painter.setPen(QColor("#A7ADBD"))
        painter.drawText(
            rect.__class__(cx - 300, cy + 40, 600, 24),
            Qt.AlignHCenter | Qt.AlignVCenter,
            "或使用上方「添加图片 / 添加文件夹」按钮",
        )
        painter.end()


# ---------------------------------------------------------------------------
# 编辑控件工厂
# ---------------------------------------------------------------------------
def _label(text: str, name: str = "FieldLabel") -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    return label


def _spin(minimum: int, maximum: int, value: int, suffix: str = "") -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    if suffix:
        spin.setSuffix(suffix)
    spin.setButtonSymbols(QSpinBox.NoButtons)
    spin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    spin.setFixedWidth(104)
    return spin


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PicForge · 本地批量图片格式转换器")
        self.resize(1280, 840)
        self.setMinimumSize(1120, 660)
        self.setAcceptDrops(True)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(
                min(1280, max(1120, available.width() - 80)),
                min(860, max(660, available.height() - 90)),
            )

        self.model = ImageTableModel(self)
        self.settings = QSettings()

        self._bg_color: tuple[int, int, int] = (255, 255, 255)
        self._worker: ConvertWorker | None = None
        self._log_lines: list[str] = []
        self._last_out_dir = ""
        self._start_ts = 0.0
        self._live = {"done": 0, "failed": 0, "skipped": 0}
        self._total_jobs = 0

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)

        self._scan = ScanWorker(self)
        self._scan.probed.connect(self._on_probed)
        self._scan.failed.connect(self._on_probe_failed)
        self._scan.start()

        self._build_ui()
        self._load_settings()
        self._on_format_changed()
        self._on_resize_changed()
        self._on_alpha_changed()
        self._on_dir_changed()
        self._on_rename_changed()
        self._reset_stats()
        self._update_counters()
        self._update_selection_label()

        for sequence, handler in (
            ("Ctrl+O", self._choose_files),
            ("Ctrl+Shift+O", self._choose_folder),
            ("Delete", self._remove_selected),
            ("Ctrl+Return", self._start_convert),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(handler)

    # ------------------------------------------------------------------
    # 构建界面
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header())

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(22, 16, 22, 10)
        body_layout.setSpacing(0)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._build_left())
        self.splitter.addWidget(self._build_right())
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([830, 410])
        body_layout.addWidget(self.splitter)
        root_layout.addWidget(body, 1)

        root_layout.addWidget(self._build_footer())

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(74)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setFixedSize(38, 38)
        logo_path = asset_path("icon_64.png")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(
                38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            logo.setPixmap(pix)
        layout.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("PicForge")
        title.setObjectName("AppTitle")
        sub = QLabel("本地批量图片格式转换器")
        sub.setObjectName("AppSub")
        titles.addWidget(title)
        titles.addWidget(sub)
        layout.addLayout(titles)
        layout.addStretch(1)

        formats = QLabel("HEIC · AVIF · WEBP · JXL · RAW · TIFF · SVG")
        formats.setObjectName("AppSub")
        layout.addWidget(formats)
        layout.addSpacing(8)

        badge = QLabel("100% 本地处理 · 不上传")
        badge.setObjectName("Badge")
        layout.addWidget(badge)
        return header

    def _build_left(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(10)

        toolbar = QWidget()
        self.toolbar_widget = toolbar
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.add_files_btn = QPushButton("＋ 添加图片")
        self.add_folder_btn = QPushButton("添加文件夹")
        self.remove_btn = QPushButton("移除选中")
        self.clear_btn = QPushButton("清空列表")
        self.count_label = _label("0 个文件", "Muted")

        self.add_files_btn.clicked.connect(self._choose_files)
        self.add_folder_btn.clicked.connect(self._choose_folder)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.clear_btn.clicked.connect(self._clear_all)

        row.addWidget(self.add_files_btn)
        row.addWidget(self.add_folder_btn)
        row.addWidget(self.remove_btn)
        row.addWidget(self.clear_btn)
        row.addStretch(1)
        row.addWidget(self.count_label)
        layout.addWidget(toolbar)

        table_card = QFrame()
        table_card.setObjectName("Card")
        card_layout = QVBoxLayout(table_card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        card_layout.setSpacing(0)

        self.table = ImageTableView()
        self.table.setObjectName("ImageTable")
        self.table.setModel(self.model)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setAcceptDrops(False)
        self.table.viewport().setAcceptDrops(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.doubleClicked.connect(self._open_item)

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        widths = [300, 76, 108, 96, 84, 96, 84]
        for idx, width in enumerate(widths):
            header.setSectionResizeMode(
                idx, QHeaderView.Stretch if idx == 0 else QHeaderView.Fixed
            )
            if idx:
                self.table.setColumnWidth(idx, width)
        header.setMinimumSectionSize(64)

        card_layout.addWidget(self.table)
        layout.addWidget(table_card, 1)

        bottom = QWidget()
        bottom_row = QHBoxLayout(bottom)
        bottom_row.setContentsMargins(4, 2, 4, 0)
        bottom_row.setSpacing(8)
        self.selection_label = _label("未选择文件", "Muted")
        hint = _label("双击可打开图片 · 支持直接拖入窗口", "Hint")
        bottom_row.addWidget(self.selection_label)
        bottom_row.addStretch(1)
        bottom_row.addWidget(hint)
        layout.addWidget(bottom)

        self.model.rowsInserted.connect(self._after_model_change)
        self.model.rowsRemoved.connect(self._after_model_change)
        self.model.modelReset.connect(self._after_model_change)
        self.table.selectionModel().selectionChanged.connect(
            lambda *_: self._update_selection_label()
        )
        return panel

    def _card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 13, 15, 14)
        layout.setSpacing(9)
        label = QLabel(title)
        label.setObjectName("CardTitle")
        layout.addWidget(label)
        return card, layout

    def _build_right(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(392)
        scroll.setMaximumWidth(470)

        self.settings_panel = QWidget()
        panel_layout = QVBoxLayout(self.settings_panel)
        panel_layout.setContentsMargins(2, 0, 8, 12)
        panel_layout.setSpacing(11)

        panel_layout.addWidget(self._build_format_card())
        panel_layout.addWidget(self._build_size_card())
        panel_layout.addWidget(self._build_meta_card())
        panel_layout.addWidget(self._build_output_card())
        panel_layout.addWidget(self._build_rename_card())

        privacy = QLabel(
            "所有解码、压缩与写入都在本机完成，图片不会上传到任何服务器。"
        )
        privacy.setObjectName("Privacy")
        privacy.setWordWrap(True)
        panel_layout.addWidget(privacy)
        panel_layout.addStretch(1)

        scroll.setWidget(self.settings_panel)
        return scroll

    def _build_format_card(self) -> QWidget:
        card, layout = self._card("输出格式")

        self.format_combo = QComboBox()
        for fmt in OUTPUT_FORMATS:
            self.format_combo.addItem(fmt.label, fmt.key)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(_label("目标格式"))
        row.addWidget(self.format_combo, 1)
        layout.addLayout(row)

        self.format_desc = _label("", "Hint")
        self.format_desc.setWordWrap(True)
        layout.addWidget(self.format_desc)

        quality_row = QHBoxLayout()
        quality_row.setSpacing(8)
        self.quality_title = _label("输出质量")
        self.quality_slider = QSlider(Qt.Horizontal)
        self.quality_slider.setRange(1, 100)
        self.quality_slider.setValue(92)
        self.quality_value = QLabel("92")
        self.quality_value.setFixedWidth(30)
        self.quality_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.quality_value.setStyleSheet("color:#1A1D26;font-size:12px;font-weight:600;")
        self.quality_slider.valueChanged.connect(self._sync_quality_ui)
        quality_row.addWidget(self.quality_title)
        quality_row.addWidget(self.quality_slider, 1)
        quality_row.addWidget(self.quality_value)
        layout.addLayout(quality_row)

        self.lossless_check = QCheckBox("无损压缩（WebP / AVIF / JXL 可用）")
        self.lossless_check.toggled.connect(self._sync_quality_ui)
        layout.addWidget(self.lossless_check)

        hint = _label("数值越高画质越好、体积越大；PNG / TIFF / BMP 本身即为无损。", "Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_size_card(self) -> QWidget:
        card, layout = self._card("尺寸与分辨率")

        self.resize_combo = QComboBox()
        for key, text in RESIZE_MODES:
            self.resize_combo.addItem(text, key)
        self.resize_combo.currentIndexChanged.connect(self._on_resize_changed)
        layout.addWidget(self.resize_combo)

        self.resize_stack = QStackedWidget()
        self.resize_stack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        keep_page = QWidget()
        keep_layout = QHBoxLayout(keep_page)
        keep_layout.setContentsMargins(0, 2, 0, 2)
        keep_layout.addWidget(_label("保持原始像素尺寸，不进行任何缩放。", "Hint"))
        self.resize_stack.addWidget(keep_page)

        percent_page = QWidget()
        percent_layout = QHBoxLayout(percent_page)
        percent_layout.setContentsMargins(0, 0, 0, 0)
        self.percent_spin = _spin(1, 1000, 100, " %")
        percent_layout.addWidget(_label("缩放比例", "FieldLabel"))
        percent_layout.addWidget(self.percent_spin)
        percent_layout.addStretch(1)
        self.resize_stack.addWidget(percent_page)

        long_page = QWidget()
        long_layout = QHBoxLayout(long_page)
        long_layout.setContentsMargins(0, 0, 0, 0)
        self.long_spin = _spin(16, 30000, 2048, " px")
        long_layout.addWidget(_label("长边像素", "FieldLabel"))
        long_layout.addWidget(self.long_spin)
        long_layout.addWidget(_label("短边自动等比", "Hint"))
        long_layout.addStretch(1)
        self.resize_stack.addWidget(long_page)

        width_page = QWidget()
        width_layout = QHBoxLayout(width_page)
        width_layout.setContentsMargins(0, 0, 0, 0)
        self.width_spin = _spin(16, 30000, 1920, " px")
        width_layout.addWidget(_label("目标宽度", "FieldLabel"))
        width_layout.addWidget(self.width_spin)
        width_layout.addWidget(_label("高度自动等比", "Hint"))
        width_layout.addStretch(1)
        self.resize_stack.addWidget(width_page)

        height_page = QWidget()
        height_layout = QHBoxLayout(height_page)
        height_layout.setContentsMargins(0, 0, 0, 0)
        self.height_spin = _spin(16, 30000, 1080, " px")
        height_layout.addWidget(_label("目标高度", "FieldLabel"))
        height_layout.addWidget(self.height_spin)
        height_layout.addWidget(_label("宽度自动等比", "Hint"))
        height_layout.addStretch(1)
        self.resize_stack.addWidget(height_page)

        fit_page = QWidget()
        fit_layout = QHBoxLayout(fit_page)
        fit_layout.setContentsMargins(0, 0, 0, 0)
        self.fit_w_spin = _spin(16, 30000, 1920, " px")
        self.fit_h_spin = _spin(16, 30000, 1080, " px")
        fit_layout.addWidget(_label("边框尺寸", "FieldLabel"))
        fit_layout.addWidget(self.fit_w_spin)
        fit_layout.addWidget(_label("×", "Hint"))
        fit_layout.addWidget(self.fit_h_spin)
        fit_layout.addStretch(1)
        self.resize_stack.addWidget(fit_page)

        layout.addWidget(self.resize_stack)

        hint = _label("缩放始终保持宽高比，不会拉伸变形；仅「限制在边框内」不会放大原图。", "Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_meta_card(self) -> QWidget:
        card, layout = self._card("透明与元数据")

        alpha_row = QHBoxLayout()
        alpha_row.setSpacing(8)
        self.alpha_combo = QComboBox()
        for key, text in ALPHA_MODES:
            self.alpha_combo.addItem(text, key)
        self.alpha_combo.currentIndexChanged.connect(self._on_alpha_changed)
        self.bg_btn = QPushButton("背景色")
        self.bg_btn.setFixedWidth(96)
        self.bg_btn.clicked.connect(self._pick_bg_color)
        alpha_row.addWidget(_label("透明背景"))
        alpha_row.addWidget(self.alpha_combo, 1)
        alpha_row.addWidget(self.bg_btn)
        layout.addLayout(alpha_row)

        self.exif_check = QCheckBox("保留 EXIF 元数据（相机、拍摄参数、时间）")
        self.exif_check.setChecked(True)
        layout.addWidget(self.exif_check)

        icc_row = QHBoxLayout()
        icc_row.setSpacing(8)
        self.icc_combo = QComboBox()
        for key, text in ICC_MODES:
            self.icc_combo.addItem(text, key)
        icc_row.addWidget(_label("色彩配置"))
        icc_row.addWidget(self.icc_combo, 1)
        layout.addLayout(icc_row)

        hint = _label("JPG / BMP 不支持透明，会自动合成到所选背景色。", "Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_output_card(self) -> QWidget:
        card, layout = self._card("输出位置")

        self.dir_combo = QComboBox()
        for key, text in OUT_DIR_MODES:
            self.dir_combo.addItem(text, key)
        self.dir_combo.currentIndexChanged.connect(self._on_dir_changed)
        layout.addWidget(self.dir_combo)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("选择输出文件夹…")
        self.dir_browse = QPushButton("浏览")
        self.dir_browse.setFixedWidth(66)
        self.dir_browse.clicked.connect(self._choose_out_dir)
        path_row.addWidget(self.dir_edit, 1)
        path_row.addWidget(self.dir_browse)
        self.dir_row = QWidget()
        self.dir_row.setLayout(path_row)
        path_row.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.dir_row)

        sub_row = QHBoxLayout()
        sub_row.setSpacing(8)
        self.subfolder_edit = QLineEdit("converted")
        self.subfolder_edit.setPlaceholderText("子文件夹名称")
        self.sub_row = QWidget()
        self.sub_row.setLayout(sub_row)
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.addWidget(_label("子文件夹"))
        sub_row.addWidget(self.subfolder_edit, 1)
        layout.addWidget(self.sub_row)

        self.preserve_check = QCheckBox("按导入时的文件夹结构输出")
        self.preserve_check.setChecked(False)
        layout.addWidget(self.preserve_check)

        hint = _label("默认与原图放在同一目录；同名文件不会被覆盖。", "Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_rename_card(self) -> QWidget:
        card, layout = self._card("文件命名")

        self.rename_combo = QComboBox()
        for key, text in RENAME_MODES:
            self.rename_combo.addItem(text, key)
        self.rename_combo.currentIndexChanged.connect(self._on_rename_changed)
        layout.addWidget(self.rename_combo)

        self.prefix_row = QWidget()
        prefix_layout = QHBoxLayout(self.prefix_row)
        prefix_layout.setContentsMargins(0, 0, 0, 0)
        prefix_layout.setSpacing(8)
        self.prefix_edit = QLineEdit("image_")
        prefix_layout.addWidget(_label("前缀"))
        prefix_layout.addWidget(self.prefix_edit, 1)
        layout.addWidget(self.prefix_row)

        self.template_row = QWidget()
        template_layout = QHBoxLayout(self.template_row)
        template_layout.setContentsMargins(0, 0, 0, 0)
        template_layout.setSpacing(8)
        self.template_edit = QLineEdit("{name}")
        template_layout.addWidget(_label("模板"))
        template_layout.addWidget(self.template_edit, 1)
        layout.addWidget(self.template_row)

        self.index_row = QWidget()
        index_layout = QHBoxLayout(self.index_row)
        index_layout.setContentsMargins(0, 0, 0, 0)
        index_layout.setSpacing(8)
        self.index_spin = _spin(0, 999999, 1)
        self.index_spin.setFixedWidth(88)
        self.digits_spin = _spin(1, 8, 3)
        self.digits_spin.setFixedWidth(64)
        index_layout.addWidget(_label("起始序号"))
        index_layout.addWidget(self.index_spin)
        index_layout.addWidget(_label("位数"))
        index_layout.addWidget(self.digits_spin)
        index_layout.addStretch(1)
        layout.addWidget(self.index_row)

        self.example_label = QLabel("")
        self.example_label.setObjectName("Example")
        self.example_label.setWordWrap(True)
        layout.addWidget(self.example_label)

        conflict_row = QHBoxLayout()
        conflict_row.setSpacing(8)
        self.conflict_combo = QComboBox()
        for key, text in CONFLICT_MODES:
            self.conflict_combo.addItem(text, key)
        conflict_row.addWidget(_label("同名处理"))
        conflict_row.addWidget(self.conflict_combo, 1)
        layout.addLayout(conflict_row)

        self.template_edit.textChanged.connect(self._update_example)
        self.prefix_edit.textChanged.connect(self._update_example)
        self.index_spin.valueChanged.connect(self._update_example)
        self.digits_spin.valueChanged.connect(self._update_example)
        self.format_combo.currentIndexChanged.connect(self._update_example)

        hint = _label("模板占位符：{name} {index:03d} {date} {time} {w} {h} {format}", "Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_footer(self) -> QWidget:
        footer = QFrame()
        footer.setObjectName("Footer")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(18)

        info = QVBoxLayout()
        info.setSpacing(5)
        self.status_label = QLabel("准备就绪")
        self.status_label.setStyleSheet("color:#1A1D26;font-size:12px;font-weight:600;")
        info.addWidget(self.status_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(340)
        self.progress.setFixedHeight(8)
        info.addWidget(self.progress)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_done = QLabel("完成 0")
        self.stat_done.setStyleSheet("color:#0E9F6E;font-size:11px;font-weight:600;")
        self.stat_failed = QLabel("失败 0")
        self.stat_failed.setStyleSheet("color:#DC2626;font-size:11px;font-weight:600;")
        self.stat_skipped = QLabel("跳过 0")
        self.stat_skipped.setStyleSheet("color:#B45309;font-size:11px;font-weight:600;")
        self.stat_size = QLabel("体积 — → —")
        self.stat_size.setStyleSheet("color:#7C8397;font-size:11px;")
        self.log_link = QPushButton("查看日志")
        self.log_link.setObjectName("Link")
        self.log_link.setCursor(Qt.PointingHandCursor)
        self.log_link.clicked.connect(self._show_log)
        self.log_link.setVisible(False)
        for widget in (self.stat_done, self.stat_failed, self.stat_skipped, self.stat_size):
            stats_row.addWidget(widget)
        stats_row.addWidget(self.log_link)
        stats_row.addStretch(1)
        info.addLayout(stats_row)
        layout.addLayout(info)
        layout.addStretch(1)

        self.open_dir_btn = QPushButton("打开输出目录")
        self.open_dir_btn.setObjectName("Ghost")
        self.open_dir_btn.clicked.connect(self._open_output_dir)
        self.open_dir_btn.setEnabled(False)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("Danger")
        self.cancel_btn.clicked.connect(self._cancel_convert)
        self.cancel_btn.setEnabled(False)

        self.start_btn = QPushButton("开始转换")
        self.start_btn.setObjectName("Primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._start_convert)

        layout.addWidget(self.open_dir_btn)
        layout.addWidget(self.cancel_btn)
        layout.addWidget(self.start_btn)
        return footer

    # ------------------------------------------------------------------
    # 交互：添加 / 移除
    # ------------------------------------------------------------------
    def _choose_files(self) -> None:
        start_dir = self._default_source_dir()
        paths, _ = QFileDialog.getOpenFileNames(
            self, "添加图片", start_dir, file_dialog_filter()
        )
        if paths:
            self._add_paths(paths)

    def _choose_folder(self) -> None:
        start_dir = self._default_source_dir()
        folder = QFileDialog.getExistingDirectory(self, "添加文件夹", start_dir)
        if folder:
            self._add_paths([folder])

    def _default_source_dir(self) -> str:
        items = self.model.items
        if items:
            return os.path.dirname(items[-1].path)
        last = self.settings.value("last_input_dir", "", type=str)
        return last if last and os.path.isdir(last) else os.path.expanduser("~")

    def _add_paths(self, paths: list[str]) -> None:
        if self._worker and self._worker.isRunning():
            self.status_label.setText("正在转换，请等待完成后再添加图片")
            return
        existing = {
            os.path.normcase(os.path.abspath(item.path)) for item in self.model.items
        }
        collected: list[tuple[str, str, int]] = []
        newest_dir = ""

        for raw in paths:
            path = os.path.abspath(raw)
            if os.path.isdir(path):
                newest_dir = path
                for dirpath, dirnames, filenames in os.walk(path):
                    dirnames[:] = sorted(
                        d for d in dirnames if not d.startswith(".") and d.lower() not in ("__macosx",)
                    )
                    rel = os.path.relpath(dirpath, path)
                    rel = "" if rel == "." else rel
                    for filename in sorted(filenames):
                        full = os.path.join(dirpath, filename)
                        if not is_supported(full):
                            continue
                        key = os.path.normcase(full)
                        if key in existing:
                            continue
                        existing.add(key)
                        collected.append((full, rel, self._safe_size(full)))
            elif os.path.isfile(path) and is_supported(path):
                key = os.path.normcase(path)
                if key in existing:
                    continue
                existing.add(key)
                newest_dir = os.path.dirname(path)
                collected.append((path, "", self._safe_size(path)))

        if not collected:
            self.status_label.setText("没有找到可识别的图片文件")
            return

        items = [
            ImageItem(
                path=full,
                name=os.path.basename(full),
                fmt=self.model.format_label(full),
                size=size,
                rel_dir=rel,
            )
            for full, rel, size in collected
        ]
        start_row, _ = self.model.add_items(items)
        self._scan.enqueue([(start_row + i, item.path) for i, item in enumerate(items)])

        if newest_dir:
            self.settings.setValue("last_input_dir", newest_dir)
        self.status_label.setText(f"已添加 {len(items)} 个文件")
        self._reset_stats()
        self._update_counters()

    @staticmethod
    def _safe_size(path: str) -> int:
        try:
            return os.path.getsize(path)
        except OSError:
            return 0

    def _remove_selected(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        if not rows:
            return
        self.model.remove_rows(rows)
        self._update_counters()
        self._reset_stats()

    def _clear_all(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        self.model.clear()
        self._log_lines.clear()
        self.log_link.setVisible(False)
        self._update_counters()
        self._update_selection_label()
        self._reset_stats()

    def _after_model_change(self, *args) -> None:
        self._update_counters()
        self._update_selection_label()

    def _update_counters(self) -> None:
        count = len(self.model.items)
        total = self.model.total_size()
        if count:
            self.count_label.setText(f"{count} 个文件 · {human_size(total)}")
            self.clear_btn.setEnabled(True)
            self.remove_btn.setEnabled(True)
        else:
            self.count_label.setText("0 个文件")
            self.clear_btn.setEnabled(False)
            self.remove_btn.setEnabled(False)

    def _update_selection_label(self) -> None:
        rows = {index.row() for index in self.table.selectionModel().selectedRows()}
        if not rows:
            self.selection_label.setText("未选择文件")
            return
        size = sum(self.model.items[r].size for r in rows if 0 <= r < len(self.model.items))
        self.selection_label.setText(f"已选择 {len(rows)} 个文件 · {human_size(size)}")

    # ------------------------------------------------------------------
    # 尺寸探测回调
    # ------------------------------------------------------------------
    def _on_probed(self, row: int, path: str, width: int, height: int) -> None:
        item = self.model.item_at(row)
        if item and os.path.normcase(item.path) == os.path.normcase(path):
            self.model.set_probe(row, width, height)

    def _on_probe_failed(self, row: int, path: str, reason: str) -> None:
        item = self.model.item_at(row)
        if item and os.path.normcase(item.path) == os.path.normcase(path):
            item.error = f"无法读取尺寸：{reason}"
            self.model.set_probe(row, 0, 0)

    # ------------------------------------------------------------------
    # 参数联动
    # ------------------------------------------------------------------
    def _on_format_changed(self, *args) -> None:
        key = self.format_combo.currentData()
        if not key:
            return
        fmt = get_output_format(key)
        self.format_desc.setText(fmt.description)
        self.lossless_check.setEnabled(key in ("webp", "avif", "jxl"))
        if not self.lossless_check.isEnabled() and self.lossless_check.isChecked():
            self.lossless_check.setChecked(False)
        self._sync_quality_ui()
        self._update_example()

    def _sync_quality_ui(self, *args) -> None:
        key = self.format_combo.currentData() or "jpg"
        lossy = key in ("jpg", "webp", "avif", "jxl")
        lossless = self.lossless_check.isEnabled() and self.lossless_check.isChecked()
        self.quality_slider.setEnabled(lossy and not lossless)
        if not lossy:
            self.quality_title.setText("无损输出")
            self.quality_value.setText("—")
        elif lossless:
            self.quality_title.setText("输出质量")
            self.quality_value.setText("无损")
        else:
            self.quality_title.setText("输出质量")
            self.quality_value.setText(str(self.quality_slider.value()))

    def _on_resize_changed(self, *args) -> None:
        index = max(0, self.resize_combo.currentIndex())
        self.resize_stack.setCurrentIndex(min(index, self.resize_stack.count() - 1))

    def _on_alpha_changed(self, *args) -> None:
        custom = self.alpha_combo.currentData() == "custom"
        self.bg_btn.setEnabled(custom)
        self._refresh_bg_button()

    def _pick_bg_color(self) -> None:
        color = QColorDialog.getColor(QColor(*self._bg_color), self, "选择背景色")
        if color.isValid():
            self._bg_color = (color.red(), color.green(), color.blue())
            self._refresh_bg_button()

    def _refresh_bg_button(self) -> None:
        pix = QPixmap(14, 14)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(*self._bg_color))
        painter.setPen(QPen(QColor("#C9CEDC"), 1))
        painter.drawRoundedRect(0.5, 0.5, 13, 13, 3, 3)
        painter.end()
        self.bg_btn.setIcon(QIcon(pix))
        self.bg_btn.setIconSize(QSize(14, 14))

    def _on_dir_changed(self, *args) -> None:
        mode = self.dir_combo.currentData()
        self.dir_row.setVisible(mode == "custom")
        self.dir_browse.setEnabled(mode == "custom")
        self.sub_row.setVisible(mode == "subfolder")
        self.preserve_check.setEnabled(mode == "custom")

    def _on_rename_changed(self, *args) -> None:
        mode = self.rename_combo.currentData()
        self.prefix_row.setVisible(mode == "prefix")
        self.template_row.setVisible(mode == "template")
        self.index_row.setVisible(mode in ("prefix", "template"))
        self._update_example()

    def _update_example(self, *args) -> None:
        try:
            mode = self.rename_combo.currentData()
            index = self.index_spin.value()
            digits = self.digits_spin.value()
            if mode == "prefix":
                stem = f"{self.prefix_edit.text()}{index:0{digits}d}"
            elif mode == "template":
                key = self.format_combo.currentData() or "jpg"
                ctx = {
                    "name": "我的照片",
                    "index": index,
                    "date": time.strftime("%Y%m%d"),
                    "time": time.strftime("%H%M%S"),
                    "w": 1920,
                    "h": 1080,
                    "format": get_output_format(key).label,
                }
                stem = self.template_edit.text().format_map(ctx)
            else:
                stem = "我的照片"
            stem = sanitize_stem(stem)
            ext = self.format_combo.currentData() or "jpg"
            self.example_label.setText(f"示例：{stem}.{ext}")
        except (KeyError, ValueError, IndexError) as exc:
            self.example_label.setText(f"命名模板有误：{exc}")

    def _choose_out_dir(self) -> None:
        start = self.dir_edit.text().strip() or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "选择输出文件夹", start)
        if folder:
            self.dir_edit.setText(folder)

    # ------------------------------------------------------------------
    # 收集参数 / 开始转换
    # ------------------------------------------------------------------
    def _collect_options(self) -> Options:
        opts = Options()
        opts.out_format = self.format_combo.currentData() or "jpg"
        opts.quality = self.quality_slider.value()
        opts.lossless = self.lossless_check.isEnabled() and self.lossless_check.isChecked()
        opts.resize_mode = self.resize_combo.currentData() or "keep"
        opts.percent = self.percent_spin.value()
        opts.long_edge = self.long_spin.value()
        opts.width = self.width_spin.value()
        opts.height = self.height_spin.value()
        opts.fit_w = self.fit_w_spin.value()
        opts.fit_h = self.fit_h_spin.value()
        opts.alpha_mode = self.alpha_combo.currentData() or "keep"
        opts.bg_color = self._bg_color
        opts.keep_exif = self.exif_check.isChecked()
        opts.icc_mode = self.icc_combo.currentData() or "keep"
        opts.out_dir_mode = self.dir_combo.currentData() or "source"
        opts.out_dir = self.dir_edit.text().strip()
        opts.subfolder = self.subfolder_edit.text().strip() or "converted"
        opts.preserve_tree = self.preserve_check.isChecked()
        opts.rename_mode = self.rename_combo.currentData() or "original"
        opts.prefix = self.prefix_edit.text()
        opts.template = self.template_edit.text()
        opts.start_index = self.index_spin.value()
        opts.digits = self.digits_spin.value()
        opts.conflict = self.conflict_combo.currentData() or "rename"

        if opts.out_dir_mode == "custom":
            if not opts.out_dir:
                raise ValueError("请先选择输出文件夹。")
            try:
                os.makedirs(opts.out_dir, exist_ok=True)
                probe = os.path.join(opts.out_dir, ".~picforge_write_test")
                with open(probe, "w", encoding="utf-8") as handle:
                    handle.write("ok")
                os.remove(probe)
            except OSError as exc:
                raise ValueError(f"输出文件夹不可写入：{exc}") from None

        if opts.rename_mode == "template":
            validate_template(opts.template)
        return opts

    def _start_convert(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        if not self.model.items:
            QMessageBox.information(self, "还没有图片", "请先添加需要转换的图片或文件夹。")
            return
        try:
            opts = self._collect_options()
        except ValueError as exc:
            QMessageBox.warning(self, "参数有误", str(exc))
            return

        self.model.reset_statuses()
        self._log_lines.clear()
        self.log_link.setVisible(False)
        self._live = {"done": 0, "failed": 0, "skipped": 0}
        self._total_jobs = len(self.model.items)
        self.progress.setRange(0, self._total_jobs)
        self.progress.setValue(0)
        self._start_ts = time.time()
        self._timer.start()
        self._update_stats_labels()
        self.status_label.setStyleSheet("color:#1A1D26;font-size:12px;font-weight:600;")
        self.status_label.setText(f"正在转换 0 / {self._total_jobs}")

        self._set_busy(True)

        jobs = [(row, item.to_job()) for row, item in enumerate(self.model.items)]
        self._worker = ConvertWorker(jobs, opts, self)
        self._worker.item_state.connect(self._on_item_state)
        self._worker.item_done.connect(self._on_item_done)
        self._worker.progress.connect(self._on_progress)
        self._worker.log_line.connect(self._on_log_line)
        self._worker.summary.connect(self._on_summary)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def _set_busy(self, busy: bool) -> None:
        self.settings_panel.setEnabled(not busy)
        self.add_files_btn.setEnabled(not busy)
        self.add_folder_btn.setEnabled(not busy)
        self.remove_btn.setEnabled(not busy and bool(self.model.items))
        self.clear_btn.setEnabled(not busy and bool(self.model.items))
        self.start_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.open_dir_btn.setEnabled(not busy and bool(self._last_out_dir))

    def _cancel_convert(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("正在取消，等待当前图片处理完成…")

    # ------------------------------------------------------------------
    # 转换回调
    # ------------------------------------------------------------------
    def _on_item_state(self, row: int, status: str) -> None:
        self.model.set_status(row, status)

    def _on_item_done(self, row: int, payload: dict) -> None:
        self.model.set_result(row, payload)
        status = payload.get("status")
        if status in self._live:
            self._live[status] += 1
        self._update_stats_labels()

    def _on_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        if self._worker and self._worker.isRunning():
            self.status_label.setText(f"正在转换 {done} / {total}")

    def _on_log_line(self, line: str) -> None:
        self._log_lines.append(line)
        if len(self._log_lines) > 5000:
            del self._log_lines[:1000]

    def _on_summary(self, stats: dict) -> None:
        self._timer.stop()
        elapsed = stats.get("seconds", 0.0)
        done = stats.get("done", 0)
        failed = stats.get("failed", 0)
        skipped = stats.get("skipped", 0)
        self._live = {"done": done, "failed": failed, "skipped": skipped}
        self._update_stats_labels(
            before=stats.get("before", 0), after=stats.get("after", 0)
        )

        if stats.get("out_dirs"):
            self._last_out_dir = stats["out_dirs"][0]
            self.open_dir_btn.setEnabled(True)

        if stats.get("cancelled"):
            self.status_label.setText(
                f"已取消 · 完成 {done} / 共 {stats.get('total', 0)} 张，用时 {elapsed:.1f} 秒"
            )
        elif failed:
            self.status_label.setText(
                f"转换完成，其中 {failed} 张失败 · 用时 {elapsed:.1f} 秒"
            )
            self.status_label.setStyleSheet(
                "color:#B45309;font-size:12px;font-weight:600;"
            )
        else:
            self.status_label.setText(f"全部完成 · 用时 {elapsed:.1f} 秒")
            self.status_label.setStyleSheet(
                "color:#0E9F6E;font-size:12px;font-weight:600;"
            )
        if self._log_lines:
            self.log_link.setVisible(True)
        self._set_busy(False)
        self._save_settings()

    def _on_worker_finished(self) -> None:
        self._timer.stop()
        if self._worker:
            self._worker.deleteLater()
            self._worker = None

    def _tick(self) -> None:
        if not self._start_ts:
            return
        elapsed = time.time() - self._start_ts
        minutes, seconds = divmod(int(elapsed), 60)
        if self._worker and self._worker.isRunning():
            self.status_label.setText(
                f"正在转换 {self.progress.value()} / {self._total_jobs} · "
                f"已用 {minutes:02d}:{seconds:02d}"
            )

    def _update_stats_labels(self, before: int | None = None, after: int | None = None) -> None:
        self.stat_done.setText(f"完成 {self._live['done']}")
        self.stat_failed.setText(f"失败 {self._live['failed']}")
        self.stat_skipped.setText(f"跳过 {self._live['skipped']}")
        if before is None or after is None:
            return
        if before > 0:
            ratio = (after - before) / float(before) * 100.0
            delta = f"{ratio:+.1f}%"
        else:
            delta = "—"
        self.stat_size.setText(
            f"体积 {human_size(before)} → {human_size(after)}（{delta}）"
        )

    def _reset_stats(self) -> None:
        self._live = {"done": 0, "failed": 0, "skipped": 0}
        self._total_jobs = 0
        self._update_stats_labels()
        self.stat_size.setText("体积 — → —")
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        if not (self._worker and self._worker.isRunning()):
            self.status_label.setStyleSheet("color:#1A1D26;font-size:12px;font-weight:600;")
            self.status_label.setText("准备就绪")

    # ------------------------------------------------------------------
    # 打开 / 日志
    # ------------------------------------------------------------------
    def _open_item(self, index) -> None:
        item = self.model.item_at(index.row())
        if item:
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.path))

    def _open_output_dir(self) -> None:
        target = self._last_out_dir
        if not target and self.model.items:
            target = os.path.dirname(self.model.items[0].path)
        if target and os.path.isdir(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def _show_log(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("转换日志")
        dialog.resize(860, 540)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel(
            f"完成 {self._live['done']} · 失败 {self._live['failed']} · 跳过 {self._live['skipped']}"
        )
        header.setStyleSheet("font-size:13px;font-weight:700;color:#1A1D26;")
        layout.addWidget(header)

        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText("\n".join(self._log_lines) or "暂无日志")
        layout.addWidget(editor, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("Ghost")
        close.clicked.connect(dialog.accept)
        row.addWidget(close)
        layout.addLayout(row)
        dialog.exec()

    def _show_context_menu(self, pos) -> None:
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        item = self.model.item_at(index.row())
        if not item:
            return
        menu = QMenu(self)
        open_action = QAction("打开图片", self)
        open_action.triggered.connect(lambda: self._open_item(index))
        folder_action = QAction("打开所在文件夹", self)
        folder_action.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(item.path)))
        )
        remove_action = QAction("从列表移除", self)
        remove_action.triggered.connect(self._remove_selected)
        menu.addAction(open_action)
        menu.addAction(folder_action)
        menu.addSeparator()
        menu.addAction(remove_action)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # 拖拽
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    event.acceptProposedAction()
                    self.table.set_drag_active(True)
                    return
        event.ignore()

    def dragMoveEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):  # noqa: N802
        self.table.set_drag_active(False)

    def dropEvent(self, event):  # noqa: N802
        self.table.set_drag_active(False)
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self._add_paths(paths)
            event.acceptProposedAction()

    # ------------------------------------------------------------------
    # 设置持久化
    # ------------------------------------------------------------------
    def _load_settings(self) -> None:
        geometry = self.settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)

        def set_combo(combo: QComboBox, value: str) -> None:
            idx = combo.findData(value)
            if idx >= 0:
                combo.setCurrentIndex(idx)

        set_combo(self.format_combo, self.settings.value("format", "jpg", type=str))
        self.quality_slider.setValue(self.settings.value("quality", 92, type=int))
        self.lossless_check.setChecked(self.settings.value("lossless", False, type=bool))
        set_combo(self.resize_combo, self.settings.value("resize_mode", "keep", type=str))
        self.percent_spin.setValue(self.settings.value("percent", 100, type=int))
        self.long_spin.setValue(self.settings.value("long_edge", 2048, type=int))
        self.width_spin.setValue(self.settings.value("width", 1920, type=int))
        self.height_spin.setValue(self.settings.value("height", 1080, type=int))
        self.fit_w_spin.setValue(self.settings.value("fit_w", 1920, type=int))
        self.fit_h_spin.setValue(self.settings.value("fit_h", 1080, type=int))
        set_combo(self.alpha_combo, self.settings.value("alpha_mode", "keep", type=str))
        set_combo(self.icc_combo, self.settings.value("icc_mode", "keep", type=str))
        self.exif_check.setChecked(self.settings.value("keep_exif", True, type=bool))
        set_combo(self.dir_combo, self.settings.value("out_dir_mode", "source", type=str))
        self.dir_edit.setText(self.settings.value("out_dir", "", type=str))
        self.subfolder_edit.setText(
            self.settings.value("subfolder", "converted", type=str)
        )
        self.preserve_check.setChecked(
            self.settings.value("preserve_tree", False, type=bool)
        )
        set_combo(self.rename_combo, self.settings.value("rename_mode", "original", type=str))
        self.prefix_edit.setText(self.settings.value("prefix", "image_", type=str))
        self.template_edit.setText(self.settings.value("template", "{name}", type=str))
        self.index_spin.setValue(self.settings.value("start_index", 1, type=int))
        self.digits_spin.setValue(self.settings.value("digits", 3, type=int))
        set_combo(self.conflict_combo, self.settings.value("conflict", "rename", type=str))

        bg = self.settings.value("bg_color", "255,255,255", type=str)
        try:
            parts = [int(p) for p in str(bg).split(",")[:3]]
            if len(parts) == 3 and all(0 <= p <= 255 for p in parts):
                self._bg_color = (parts[0], parts[1], parts[2])
        except (ValueError, TypeError):
            self._bg_color = (255, 255, 255)

        self._last_out_dir = self.settings.value("last_out_dir", "", type=str)
        if self._last_out_dir and os.path.isdir(self._last_out_dir):
            self.open_dir_btn.setEnabled(True)

    def _save_settings(self) -> None:
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("format", self.format_combo.currentData())
        self.settings.setValue("quality", self.quality_slider.value())
        self.settings.setValue("lossless", self.lossless_check.isChecked())
        self.settings.setValue("resize_mode", self.resize_combo.currentData())
        self.settings.setValue("percent", self.percent_spin.value())
        self.settings.setValue("long_edge", self.long_spin.value())
        self.settings.setValue("width", self.width_spin.value())
        self.settings.setValue("height", self.height_spin.value())
        self.settings.setValue("fit_w", self.fit_w_spin.value())
        self.settings.setValue("fit_h", self.fit_h_spin.value())
        self.settings.setValue("alpha_mode", self.alpha_combo.currentData())
        self.settings.setValue("icc_mode", self.icc_combo.currentData())
        self.settings.setValue("keep_exif", self.exif_check.isChecked())
        self.settings.setValue("out_dir_mode", self.dir_combo.currentData())
        self.settings.setValue("out_dir", self.dir_edit.text())
        self.settings.setValue("subfolder", self.subfolder_edit.text())
        self.settings.setValue("preserve_tree", self.preserve_check.isChecked())
        self.settings.setValue("rename_mode", self.rename_combo.currentData())
        self.settings.setValue("prefix", self.prefix_edit.text())
        self.settings.setValue("template", self.template_edit.text())
        self.settings.setValue("start_index", self.index_spin.value())
        self.settings.setValue("digits", self.digits_spin.value())
        self.settings.setValue("conflict", self.conflict_combo.currentData())
        self.settings.setValue("bg_color", ",".join(str(v) for v in self._bg_color))
        self.settings.setValue("last_out_dir", self._last_out_dir)
        self.settings.sync()

    # ------------------------------------------------------------------
    # 关闭
    # ------------------------------------------------------------------
    def closeEvent(self, event):  # noqa: N802
        if self._worker and self._worker.isRunning():
            reply = QMessageBox.question(
                self,
                "正在转换",
                "还有图片正在转换，确定要退出吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                event.ignore()
                return
            self._worker.cancel()
            if not self._worker.wait(5000):
                self._worker.terminate()
                self._worker.wait(1000)

        self._scan.stop()
        if not self._scan.wait(3000):
            self._scan.terminate()
            self._scan.wait(1000)
        self._save_settings()
        super().closeEvent(event)
