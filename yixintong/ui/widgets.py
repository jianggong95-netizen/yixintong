"""通用界面组件。"""

from __future__ import annotations

from typing import Any, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from yixintong.ui.theme import badge_qss, palette


def current_theme() -> str:
    app = QApplication.instance()
    if app is None:
        return "light"
    return str(app.property("yixintong_theme") or "light")


def muted_label(text: str, object_name: str = "Muted") -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    return label


def badge(text: str, kind: str = "info") -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(badge_qss(kind, current_theme()))
    label.setAlignment(Qt.AlignCenter)
    label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return label


class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        if title:
            title_label = QLabel(title)
            title_label.setObjectName("SectionTitle")
            self.header.addWidget(title_label)
        if subtitle:
            self.header.addWidget(muted_label(subtitle))
        self.header.addStretch(1)
        if title:
            outer.addLayout(self.header)
        self._body = QVBoxLayout()
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(8)
        outer.addLayout(self._body)

    def body(self) -> QVBoxLayout:
        return self._body

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.addWidget(widget)


class MetricCard(QFrame):
    def __init__(self, title: str, value: str = "—", hint: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("MetricCard")
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("MetricTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("MetricValue")
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName("MetricHint")
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.hint_label)
        layout.addStretch(1)
        self.setToolTip(hint)

    def set_value(self, value: str, hint: str | None = None) -> None:
        self.value_label.setText(value)
        if hint is not None:
            self.hint_label.setText(hint)
            self.setToolTip(hint)


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        accent = QFrame()
        accent.setObjectName("HeaderAccent")
        accent.setFixedSize(4, 34)
        layout.addWidget(accent)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("PageTitle")
        text_box.addWidget(title_label)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("PageSubtitle")
            sub.setWordWrap(True)
            text_box.addWidget(sub)
        layout.addLayout(text_box, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        layout.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget)


class DataTable(QTableWidget):
    """统一风格的数据表格，支持把整行 dict 挂在首列 UserRole 上。"""

    def __init__(
        self,
        columns: Sequence[tuple[str, int]],
        parent: QWidget | None = None,
        *,
        stretch_column: int | None = None,
    ):
        super().__init__(0, len(columns), parent)
        self._columns = list(columns)
        self.setHorizontalHeaderLabels([c[0] for c in columns])
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(32)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(stretch_column is None)
        for idx, (_title, width) in enumerate(columns):
            if idx == stretch_column:
                header.setSectionResizeMode(idx, QHeaderView.Stretch)
            else:
                self.setColumnWidth(idx, width)

    def set_rows(self, rows: Sequence[Sequence[Any]], payloads: Sequence[Any] | None = None) -> None:
        self.setRowCount(0)
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                text = "" if value is None else str(value)
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if c == 0 and payloads is not None and r < len(payloads):
                    item.setData(Qt.UserRole, payloads[r])
                self.setItem(r, c, item)

    def row_payload(self, row: int) -> Any:
        item = self.item(row, 0)
        if item is None:
            return None
        return item.data(Qt.UserRole)


def format_amount(yuan: Any) -> str:
    """把金额（元）格式化为易读文本。"""
    if yuan in (None, ""):
        return "—"
    try:
        value = float(yuan)
    except (TypeError, ValueError):
        return "—"
    if value >= 10000:
        return f"{value / 10000:,.2f} 万元"
    return f"{value:,.2f} 元"


def format_time(value: str) -> str:
    text = (value or "").replace("T", " ")
    return text[:16] if text else "尚未刷新"


__all__ = [
    "Card",
    "DataTable",
    "MetricCard",
    "PageHeader",
    "badge",
    "current_theme",
    "format_amount",
    "format_time",
    "muted_label",
    "palette",
]
