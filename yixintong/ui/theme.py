"""界面样式：医疗科技蓝白风格。

深蓝导航 / 浅蓝强调 / 白色内容区 / 灰色分隔。
所有颜色集中在此处，便于切换深色模式与统一品牌色。
"""

from __future__ import annotations

LIGHT = {
    "nav_bg": "#0B2239",
    "nav_bg2": "#143A5E",
    "nav_text": "#B7C8DB",
    "nav_text_active": "#FFFFFF",
    "nav_active": "#1A4B78",
    "primary": "#1F6FEB",
    "primary_hover": "#3B82F6",
    "primary_pressed": "#1A5CC7",
    "accent": "#38BDF8",
    "bg": "#F3F6FA",
    "card": "#FFFFFF",
    "card_alt": "#F8FAFC",
    "border": "#E2E8F0",
    "border_strong": "#CBD5E1",
    "text": "#0F172A",
    "text_sub": "#475569",
    "text_muted": "#7B8A9E",
    "success": "#059669",
    "warning": "#D97706",
    "danger": "#DC2626",
    "info_bg": "#EFF6FF",
    "select_bg": "#DBEAFE",
    "select_bg_hover": "#BFDBFE",
    "select_text": "#0B3B70",
    "row_hover": "#F1F6FD",
}

DARK = {
    "nav_bg": "#0B1220",
    "nav_bg2": "#131D2F",
    "nav_text": "#93A4BB",
    "nav_text_active": "#FFFFFF",
    "nav_active": "#1A3558",
    "primary": "#4F9CF9",
    "primary_hover": "#6EB0FB",
    "primary_pressed": "#3B84DA",
    "accent": "#38BDF8",
    "bg": "#0B1220",
    "card": "#111B2B",
    "card_alt": "#162235",
    "border": "#213247",
    "border_strong": "#2D4360",
    "text": "#E6EEF8",
    "text_sub": "#A8B8CC",
    "text_muted": "#7D8EA4",
    "success": "#34D399",
    "warning": "#F49B4A",
    "danger": "#F87171",
    "info_bg": "#182B44",
    "select_bg": "#1E4468",
    "select_bg_hover": "#28567F",
    "select_text": "#FFFFFF",
    "row_hover": "#172A40",
}

FONT_FAMILY = "'Microsoft YaHei UI', 'Microsoft YaHei', 'Segoe UI', sans-serif"


def palette(theme: str = "light") -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


def build_stylesheet(theme: str = "light") -> str:
    c = palette(theme)
    return f"""
* {{
    font-family: {FONT_FAMILY};
    outline: none;
}}
QWidget {{
    color: {c['text']};
    font-size: 13px;
}}
QMainWindow, QWidget#Root {{
    background: {c['bg']};
}}

/* ---------- 顶部栏 ---------- */
QFrame#TopBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {c['nav_bg']}, stop:1 {c['nav_bg2']});
    border: none;
    border-bottom: 1px solid {c['nav_bg2']};
}}
QLabel#BrandTitle {{
    color: #FFFFFF;
    font-size: 18px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QLabel#BrandSub {{
    color: {c['nav_text']};
    font-size: 11px;
}}
QLineEdit#GlobalSearch {{
    background: {c['nav_bg2']};
    border: 1px solid {c['nav_active']};
    border-radius: 8px;
    padding: 7px 12px;
    color: #FFFFFF;
    font-size: 13px;
    selection-background-color: {c['primary']};
}}
QLineEdit#GlobalSearch:focus {{
    border: 1px solid {c['accent']};
    background: {c['nav_bg']};
}}
QPushButton#TopIconButton {{
    background: transparent;
    border: none;
    color: {c['nav_text']};
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 12px;
}}
QPushButton#TopIconButton:hover {{
    background: {c['nav_active']};
    color: #FFFFFF;
}}

/* ---------- 左侧导航 ---------- */
QListWidget#NavList {{
    background: {c['nav_bg']};
    border: none;
    padding: 10px 8px 12px 8px;
    outline: none;
}}
QListWidget#NavList::item {{
    color: {c['nav_text']};
    padding: 11px 14px;
    margin: 3px 4px;
    border-radius: 8px;
    font-size: 13px;
}}
QListWidget#NavList::item:hover {{
    background: {c['nav_bg2']};
    color: {c['nav_text_active']};
}}
QListWidget#NavList::item:selected {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {c['nav_active']}, stop:1 {c['nav_bg2']});
    color: {c['nav_text_active']};
    font-weight: 600;
    border-left: 3px solid {c['accent']};
}}
QWidget#NavPanel {{
    background: {c['nav_bg']};
}}
QFrame#ThanksPanel {{
    background: {c['nav_bg']};
    border-top: 1px solid {c['nav_active']};
}}
QLabel#ThanksTitle {{
    color: {c['nav_text_active']};
    font-size: 12px;
    font-weight: 600;
}}
QLabel#ThanksAuthor {{
    color: {c['nav_text']};
    font-size: 11px;
}}
QLabel#ThanksTip {{
    color: {c['nav_text']};
    font-size: 10px;
}}
QPushButton#ThanksButton {{
    background: {c['nav_active']};
    color: {c['nav_text_active']};
    border: 1px solid {c['accent']};
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 11px;
}}
QPushButton#ThanksButton:hover {{
    background: {c['accent']};
    color: #0B1B2B;
}}

/* ---------- 内容区 ---------- */
QWidget#Page {{
    background: {c['bg']};
}}
QFrame#HeaderAccent {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {c['primary']}, stop:1 {c['accent']});
    border-radius: 2px;
}}
QLabel#PageTitle {{
    font-size: 21px;
    font-weight: 700;
    color: {c['text']};
}}
QLabel#PageSubtitle {{
    font-size: 12px;
    color: {c['text_sub']};
}}
QLabel#SectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c['text']};
}}
QLabel#Muted {{
    color: {c['text_muted']};
    font-size: 12px;
}}
QLabel#SubText {{
    color: {c['text_sub']};
    font-size: 12px;
}}

QFrame#Card {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-radius: 10px;
}}
QFrame#Card:hover {{
    border-color: {c['border_strong']};
}}
QFrame#MetaBox {{
    background: {c['card_alt']};
    border: 1px solid {c['border']};
    border-radius: 8px;
}}
QLabel#DetailTitle {{
    font-size: 18px;
    font-weight: 600;
    color: {c['text']};
}}
QFrame#MetricCard {{
    background: {c['card']};
    border: 1px solid {c['border']};
    border-left: 3px solid {c['accent']};
    border-radius: 10px;
}}
QFrame#MetricCard:hover {{
    border-color: {c['primary']};
    border-left: 3px solid {c['primary']};
    background: {c['card_alt']};
}}
QLabel#MetricValue {{
    font-size: 27px;
    font-weight: 700;
    color: {c['text']};
}}
QLabel#MetricTitle {{
    font-size: 12px;
    color: {c['text_sub']};
}}
QLabel#MetricHint {{
    font-size: 11px;
    color: {c['text_muted']};
}}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: {c['card']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 7px 15px;
    color: {c['text']};
    font-size: 13px;
}}
QPushButton:hover {{
    border-color: {c['primary']};
    color: {c['primary']};
    background: {c['info_bg']};
}}
QPushButton:pressed {{
    background: {c['select_bg']};
}}
QPushButton:disabled {{
    color: {c['text_muted']};
    background: {c['card_alt']};
    border-color: {c['border']};
}}
QPushButton[type="primary"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {c['primary_hover']}, stop:1 {c['primary']});
    border: 1px solid {c['primary']};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton[type="primary"]:hover {{
    background: {c['primary_hover']};
    border-color: {c['primary_hover']};
    color: #FFFFFF;
}}
QPushButton[type="primary"]:pressed {{
    background: {c['primary_pressed']};
}}
QPushButton[type="primary"]:disabled {{
    background: {c['card_alt']};
    border: 1px solid {c['border']};
    color: {c['text_muted']};
}}
QPushButton[type="danger"]:disabled {{
    background: transparent;
    border: 1px solid {c['border']};
    color: {c['text_muted']};
}}
QPushButton[type="danger"] {{
    color: {c['danger']};
    border: 1px solid {c['danger']};
    background: transparent;
}}
QPushButton[type="link"] {{
    background: transparent;
    border: none;
    color: {c['primary']};
    padding: 2px 4px;
}}
QPushButton[type="link"]:hover {{
    color: {c['accent']};
    text-decoration: underline;
}}

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {{
    background: {c['card']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 7px 11px;
    min-height: 19px;
    color: {c['text']};
    selection-background-color: {c['primary']};
}}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {c['primary']};
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c['primary']};
    background: {c['card']};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background: {c['card']};
    border: 1px solid {c['border_strong']};
    selection-background-color: {c['info_bg']};
    selection-color: {c['text']};
    outline: none;
}}
QCheckBox {{
    spacing: 6px;
    color: {c['text_sub']};
}}
QPushButton#StepperButton {{
    background: {c['card_alt']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 0;
    min-height: 0;
    font-size: 15px;
    font-weight: 600;
    color: {c['text_sub']};
}}
QPushButton#StepperButton:hover {{
    border-color: {c['primary']};
    color: {c['primary']};
    background: {c['info_bg']};
}}
QPushButton#StepperButton:pressed {{
    background: {c['select_bg']};
}}
QPushButton#StepperButton:disabled {{
    color: {c['text_muted']};
    border-color: {c['border']};
    background: {c['card_alt']};
}}
QLabel#StepperValue {{
    background: {c['card']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    color: {c['text']};
    font-weight: 600;
    min-height: 0;
    padding: 0 4px;
}}

/* ---------- 表格 ---------- */
QTableWidget, QTableView {{
    background: {c['card']};
    alternate-background-color: {c['card_alt']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    gridline-color: transparent;
    selection-background-color: {c['select_bg']};
    selection-color: {c['select_text']};
    outline: none;
}}
QHeaderView::section {{
    background: {c['card_alt']};
    color: {c['text_sub']};
    border: none;
    border-bottom: 1px solid {c['border']};
    padding: 9px 10px;
    font-weight: 600;
    font-size: 12px;
}}
QTableWidget::item, QTableView::item {{
    padding: 7px 10px;
    border-bottom: 1px solid {c['border']};
}}
QTableWidget::item:hover, QTableView::item:hover {{
    background-color: {c['row_hover']};
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background-color: {c['select_bg']};
    color: {c['select_text']};
    font-weight: 600;
}}
QTableWidget::item:selected:hover, QTableView::item:selected:hover {{
    background-color: {c['select_bg_hover']};
    color: {c['select_text']};
}}
QTableWidget:focus, QTableView:focus {{
    border: 1px solid {c['accent']};
}}
QTableCornerButton::section {{
    background: {c['card_alt']};
    border: none;
}}

/* ---------- 标签页 ---------- */
QTabWidget::pane {{
    border: 1px solid {c['border']};
    border-radius: 10px;
    background: {c['card']};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['text_sub']};
    padding: 9px 16px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-size: 13px;
}}
QTabBar::tab:selected {{
    color: {c['primary']};
    background: {c['info_bg']};
    border-bottom: 2px solid {c['primary']};
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {c['primary']};
    background: {c['card_alt']};
}}

/* ---------- 其它 ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border_strong']};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['text_muted']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0px;
    background: none;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c['border_strong']};
    border-radius: 4px;
    min-width: 30px;
}}

QStatusBar {{
    background: {c['card']};
    border-top: 1px solid {c['border']};
    color: {c['text_muted']};
    font-size: 12px;
}}
QStatusBar QLabel {{
    color: {c['text_muted']};
    padding: 0 10px;
    font-size: 12px;
}}

QDialog {{
    background: {c['bg']};
}}
QSplitter::handle {{
    background: {c['border']};
    width: 1px;
}}
QToolTip {{
    background: {c['card']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 6px;
    padding: 5px 9px;
}}
"""


def badge_qss(kind: str, theme: str = "light") -> str:
    c = palette(theme)
    colors = {
        "high": (c["danger"], "#FDECEA"),
        "mid": (c["warning"], "#FDF3E3"),
        "low": (c["text_muted"], "#EEF1F5"),
        "info": (c["primary"], c["info_bg"]),
    }
    fg, bg = colors.get(kind, colors["info"])
    return (
        f"color:{fg}; background:{bg}; border-radius:10px; "
        "padding:1px 8px; font-size:11px;"
    )


__all__ = ["build_stylesheet", "palette", "badge_qss", "LIGHT", "DARK"]
