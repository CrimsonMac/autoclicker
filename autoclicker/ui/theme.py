ACCENT = "#e5484d"
ACCENT_HOVER = "#ec5d62"
BG = "#0e0f11"
SURFACE = "#17181c"
SURFACE_2 = "#202127"
BORDER = "#26272e"
BORDER_2 = "#30313a"
TEXT = "#ececef"
MUTED = "#8b8d98"
SUBTLE = "#5d5f69"
OK = "#46a758"
WARN = "#f5a524"

from ..paths import RES_DIR

CHECK = (RES_DIR / "icons" / "check.svg").as_posix()

STYLE = f"""
QWidget {{ color: {TEXT}; font-size: 10pt; }}
QMainWindow, QWidget#root, QScrollArea, QScrollArea > QWidget > QWidget#page {{ background: {BG}; }}
QScrollArea {{ border: none; }}

QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="caption"] {{ color: {SUBTLE}; font-size: 8pt; }}
QLabel[role="hint"] {{ color: {MUTED}; font-size: 9pt; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#status {{ color: {MUTED}; }}
QLabel#status[state="running"] {{ color: {TEXT}; }}
QLabel#bigNumber {{ font-size: 15pt; font-weight: 700; }}

QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#banner {{ background: #2a1c10; border: 1px solid #5a3a12; border-radius: 12px; }}
QFrame#banner QLabel {{ color: #f5c27a; }}
QFrame#footer {{ background: {SURFACE}; border-top: 1px solid {BORDER}; }}

QSpinBox, QDoubleSpinBox, QLineEdit, QComboBox, QKeySequenceEdit {{
    background: {BG}; border: 1px solid {BORDER_2}; border-radius: 8px;
    padding: 6px 8px; selection-background-color: {ACCENT}; min-height: 18px;
}}
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QComboBox:focus, QKeySequenceEdit:focus {{ border-color: {ACCENT}; }}
QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {SUBTLE}; border-color: {BORDER}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE_2}; border: 1px solid {BORDER_2}; selection-background-color: {ACCENT}; outline: none; }}

QPushButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER_2}; border-radius: 8px; padding: 7px 14px;
}}
QPushButton:hover {{ background: #292a31; }}
QPushButton:pressed {{ background: #1b1c21; }}
QPushButton:disabled {{ color: {SUBTLE}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton[flat="true"] {{ background: transparent; border: none; padding: 6px 8px; color: {MUTED}; }}
QPushButton[flat="true"]:hover {{ color: {TEXT}; background: {SURFACE_2}; }}
QPushButton::menu-indicator {{ width: 0; }}

QPushButton#primary {{
    background: {ACCENT}; border: none; color: white; font-size: 11pt; font-weight: 700;
    border-radius: 11px; padding: 12px 18px;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #3a2a2c; color: #8d6f71; }}
QPushButton#primary[running="true"] {{ background: {SURFACE_2}; border: 1px solid {ACCENT}; color: #ff7a7e; }}
QPushButton#record[recording="true"] {{ background: #3a1517; border: 1px solid {ACCENT}; color: #ff7a7e; }}

QFrame#segmented {{ background: {BG}; border: 1px solid {BORDER_2}; border-radius: 9px; }}
QFrame#segmented QPushButton {{ background: transparent; border: none; border-radius: 7px; padding: 6px 12px; color: {MUTED}; }}
QFrame#segmented QPushButton:hover {{ color: {TEXT}; }}
QFrame#segmented QPushButton:checked {{ background: {SURFACE_2}; color: {TEXT}; font-weight: 600; }}
QFrame#segmented QPushButton:disabled {{ color: {SUBTLE}; }}
QFrame#nav {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 11px; }}
QFrame#nav QPushButton {{ background: transparent; border: none; border-radius: 8px; padding: 8px 16px; color: {MUTED}; font-weight: 600; }}
QFrame#nav QPushButton:hover {{ color: {TEXT}; }}
QFrame#nav QPushButton:checked {{ background: {ACCENT}; color: white; }}

QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {BORDER_2}; background: {BG}; }}
QCheckBox::indicator:hover {{ border-color: {MUTED}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url({CHECK}); }}

QTreeWidget {{
    background: {BG}; border: 1px solid {BORDER}; border-radius: 10px; outline: none;
    alternate-background-color: #121316;
}}
QTreeWidget::item {{ padding: 5px 4px; border: none; }}
QTreeWidget::item:selected {{ background: #3a1d20; color: {TEXT}; }}
QHeaderView::section {{ background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px 8px; font-size: 8pt; font-weight: 700; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_2}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {SUBTLE}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}

QMenu {{ background: {SURFACE_2}; border: 1px solid {BORDER_2}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::separator {{ height: 1px; background: {BORDER_2}; margin: 4px 6px; }}
QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER_2}; border-radius: 6px; padding: 4px 6px; }}
QDialog, QMessageBox, QInputDialog {{ background: {SURFACE}; }}
"""
