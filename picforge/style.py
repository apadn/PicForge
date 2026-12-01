"""界面样式：浅色、克制、卡片化。"""

from __future__ import annotations


def build_qss(assets_dir: str) -> str:
    assets = assets_dir.replace("\\", "/").replace('"', '\\"')
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    outline: none;
}}

QMainWindow, QWidget#Root {{
    background: #F4F5F8;
}}

QFrame#Header {{
    background: #FFFFFF;
    border-bottom: 1px solid #E8EAF1;
}}

QLabel#AppTitle {{
    font-size: 21px;
    font-weight: 700;
    color: #14161C;
    letter-spacing: 0.3px;
}}

QLabel#AppSub {{
    font-size: 12px;
    color: #7C8397;
}}

QLabel#Badge {{
    background: #EDFBF4;
    color: #06784F;
    border: 1px solid #CDEEDF;
    border-radius: 10px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
}}

QFrame#Card {{
    background: #FFFFFF;
    border: 1px solid #E8EAF1;
    border-radius: 14px;
}}

QLabel#CardTitle {{
    font-size: 13px;
    font-weight: 700;
    color: #1A1D26;
}}

QLabel#FieldLabel {{
    font-size: 12px;
    color: #5C6373;
}}

QLabel#Hint {{
    font-size: 11px;
    color: #9096A8;
}}

QLabel#Example {{
    font-size: 11px;
    color: #4F46E5;
    background: #F3F4FF;
    border-radius: 7px;
    padding: 6px 9px;
}}

QLabel#Muted {{
    color: #7C8397;
    font-size: 12px;
}}

QLabel#Privacy {{
    color: #5E6B84;
    font-size: 11px;
    background: #F7F8FC;
    border: 1px solid #E8EAF1;
    border-radius: 10px;
    padding: 10px 12px;
}}

QFrame#Footer {{
    background: #FFFFFF;
    border-top: 1px solid #E8EAF1;
}}

QPushButton {{
    background: #FFFFFF;
    color: #3B4254;
    border: 1px solid #DCE0E9;
    border-radius: 9px;
    padding: 7px 13px;
    font-size: 12px;
}}

QPushButton:hover {{
    background: #F7F8FC;
    border-color: #C9CFDD;
}}

QPushButton:pressed {{
    background: #EFF1F7;
}}

QPushButton:disabled {{
    color: #B4B9C8;
    background: #FAFBFD;
    border-color: #EAECF3;
}}

QPushButton#Primary {{
    background: #4F46E5;
    color: #FFFFFF;
    border: 1px solid #4F46E5;
    border-radius: 11px;
    padding: 10px 26px;
    font-size: 13px;
    font-weight: 700;
}}

QPushButton#Primary:hover {{
    background: #4338CA;
    border-color: #4338CA;
}}

QPushButton#Primary:pressed {{
    background: #3730A3;
}}

QPushButton#Primary:disabled {{
    background: #C7C9F3;
    border-color: #C7C9F3;
    color: #FFFFFF;
}}

QPushButton#Ghost {{
    background: #FFFFFF;
    border: 1px solid #DCE0E9;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 12px;
}}

QPushButton#Danger {{
    background: #FFF5F5;
    color: #C53030;
    border: 1px solid #F6D6D6;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 12px;
}}

QPushButton#Danger:hover {{
    background: #FEECEC;
}}

QPushButton#Danger:disabled {{
    color: #D9A5A5;
    background: #FDF7F7;
    border-color: #F2E4E4;
}}

QPushButton#Link {{
    border: none;
    background: transparent;
    color: #4F46E5;
    padding: 2px 4px;
    font-size: 12px;
}}

QPushButton#Link:hover {{
    color: #3730A3;
    text-decoration: underline;
}}

QComboBox, QLineEdit, QSpinBox {{
    background: #FBFBFD;
    border: 1px solid #DDE1EA;
    border-radius: 9px;
    padding: 6px 10px;
    min-height: 20px;
    color: #1A1D26;
    font-size: 12px;
    selection-background-color: #4F46E5;
    selection-color: #FFFFFF;
}}

QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{
    border-color: #C7CDDA;
}}

QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{
    border-color: #4F46E5;
    background: #FFFFFF;
}}

QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {{
    color: #A9AFBE;
    background: #F5F6F9;
    border-color: #E8EAF1;
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
    background: transparent;
}}

QComboBox::down-arrow {{
    image: url("{assets}/chevron.png");
    width: 10px;
    height: 10px;
}}

QComboBox QAbstractItemView {{
    background: #FFFFFF;
    border: 1px solid #DDE1EA;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #EEF0FF;
    selection-color: #1A1D26;
    outline: 0;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    width: 0px;
    height: 0px;
    border: none;
}}

QCheckBox {{
    spacing: 8px;
    color: #3B4254;
    font-size: 12px;
}}

QCheckBox:disabled {{
    color: #A9AFBE;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid #C6CBD9;
    border-radius: 5px;
    background: #FFFFFF;
}}

QCheckBox::indicator:hover {{
    border-color: #4F46E5;
}}

QCheckBox::indicator:checked {{
    background: #4F46E5;
    border-color: #4F46E5;
    image: url("{assets}/check.png");
}}

QCheckBox::indicator:disabled {{
    background: #F1F2F6;
    border-color: #E2E5EC;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: #E9EBF3;
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: #4F46E5;
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
    background: #FFFFFF;
    border: 2px solid #4F46E5;
}}

QSlider::handle:horizontal:hover {{
    border-color: #3730A3;
}}

QSlider::handle:horizontal:disabled {{
    border-color: #C9CCDA;
    background: #F7F8FB;
}}

QSlider::sub-page:horizontal:disabled {{
    background: #D9DCE6;
}}

QTableView#ImageTable {{
    background: #FFFFFF;
    border: none;
    border-radius: 14px;
    selection-background-color: #EEF0FF;
    selection-color: #1A1D26;
    gridline-color: transparent;
    font-size: 12px;
}}

QTableView#ImageTable::item {{
    padding: 0px 6px;
    border-bottom: 1px solid #F3F4F8;
}}

QTableView#ImageTable::item:hover {{
    background: #FAFBFE;
}}

QTableView#ImageTable::item:selected {{
    background: #EEF0FF;
    color: #1A1D26;
}}

QHeaderView::section {{
    background: #F9FAFC;
    color: #7C8397;
    border: none;
    border-bottom: 1px solid #E8EAF1;
    padding: 9px 6px;
    font-size: 11px;
    font-weight: 600;
}}

QHeaderView::section:first {{
    border-top-left-radius: 14px;
}}

QHeaderView::section:last {{
    border-top-right-radius: 14px;
}}

QProgressBar {{
    background: #E9EBF3;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}}

QProgressBar::chunk {{
    background: #4F46E5;
    border-radius: 4px;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px 2px 2px 0;
}}

QScrollBar::handle:vertical {{
    background: #D3D8E4;
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #B9C0D2;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0px;
    background: transparent;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 0 2px 2px 2px;
}}

QScrollBar::handle:horizontal {{
    background: #D3D8E4;
    border-radius: 5px;
    min-width: 28px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    width: 0px;
    background: transparent;
}}

QSplitter::handle {{
    background: transparent;
}}

QSplitter::handle:hover {{
    background: transparent;
}}

QToolTip {{
    background: #1F2430;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 11px;
}}

QPlainTextEdit {{
    background: #0F1220;
    color: #D7DCEA;
    border: 1px solid #232840;
    border-radius: 10px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    padding: 8px;
    selection-background-color: #4F46E5;
}}

QMessageBox {{
    background: #FFFFFF;
}}

QDialog {{
    background: #F7F8FB;
}}
"""
