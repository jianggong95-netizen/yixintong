"""中标记录查询页：多条件数据库查询、分页、导出。"""

from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from yixintong.collect.hubei import HUBEI_CITIES
from yixintong.core import db
from yixintong.ui.pages.detail_dialog import BidDetailDialog
from yixintong.ui.widgets import Card, DataTable, PageHeader, format_amount, muted_label

_SORT_OPTIONS = [
    ("最新发布", "date_desc"),
    ("最早发布", "date_asc"),
    ("金额从高到低", "amount_desc"),
    ("金额从低到高", "amount_asc"),
    ("按医院排序", "hospital"),
]


def _normalize_date(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    match = re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?$", text)
    if not match:
        return text
    try:
        return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
    except ValueError:
        return text


def _parse_float(value: str) -> float | None:
    text = (value or "").strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


class BidsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._page = 1
        self._page_size = 100
        self._total = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)

        header = PageHeader("中标记录", "按医院、中标企业、项目、日期、金额等条件查询湖北公立医院中标记录")
        self.export_btn = QPushButton("导出 CSV")
        self.export_btn.clicked.connect(self._export_csv)
        header.add_action(self.export_btn)
        outer.addWidget(header)

        filter_card = Card("查询条件")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.keyword_edit = QLineEdit()
        self.keyword_edit.setPlaceholderText("项目名称 / 公告标题 / 医院 / 企业 / 项目编号")
        self.keyword_edit.returnPressed.connect(self.search)
        self.hospital_edit = QLineEdit()
        self.hospital_edit.setPlaceholderText("医院名称")
        self.hospital_edit.returnPressed.connect(self.search)
        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("中标企业名称")
        self.company_edit.returnPressed.connect(self.search)
        self.date_from_edit = QLineEdit()
        self.date_from_edit.setPlaceholderText("开始日期 YYYY-MM-DD")
        self.date_from_edit.returnPressed.connect(self.search)
        self.date_to_edit = QLineEdit()
        self.date_to_edit.setPlaceholderText("结束日期 YYYY-MM-DD")
        self.date_to_edit.returnPressed.connect(self.search)
        self.min_amount_edit = QLineEdit()
        self.min_amount_edit.setPlaceholderText("金额下限（元）")
        self.min_amount_edit.returnPressed.connect(self.search)
        self.max_amount_edit = QLineEdit()
        self.max_amount_edit.setPlaceholderText("金额上限（元）")
        self.max_amount_edit.returnPressed.connect(self.search)
        self.city_combo = QComboBox()
        self.city_combo.addItem("全部地区", "")
        for city in HUBEI_CITIES:
            self.city_combo.addItem(city, city)
        self.order_combo = QComboBox()
        for label, value in _SORT_OPTIONS:
            self.order_combo.addItem(label, value)
        self.page_size_combo = QComboBox()
        for size in (50, 100, 200, 500):
            self.page_size_combo.addItem(f"每页 {size} 条", size)
        self.page_size_combo.setCurrentIndex(1)
        self.page_size_combo.currentIndexChanged.connect(self._on_page_size_changed)

        fields = [
            ("关键词", self.keyword_edit, 0, 0, 1, 3),
            ("地区", self.city_combo, 0, 3, 1, 1),
            ("排序", self.order_combo, 0, 4, 1, 1),
            ("每页", self.page_size_combo, 0, 5, 1, 1),
            ("医院", self.hospital_edit, 1, 0, 1, 2),
            ("中标企业", self.company_edit, 1, 2, 1, 2),
            ("开始日期", self.date_from_edit, 1, 4, 1, 1),
            ("结束日期", self.date_to_edit, 1, 5, 1, 1),
            ("金额下限", self.min_amount_edit, 2, 0, 1, 1),
            ("金额上限", self.max_amount_edit, 2, 1, 1, 1),
        ]
        for label_text, widget, row, col, row_span, col_span in fields:
            grid.addWidget(muted_label(label_text), row, col * 2, row_span, 1)
            grid.addWidget(widget, row, col * 2 + 1, row_span, col_span * 2 - 1)
        # 重新按 6 列排布，把标签和控件放在同一行更紧凑
        filter_card.body().addLayout(grid)

        actions = QHBoxLayout()
        self.search_btn = QPushButton("查询")
        self.search_btn.clicked.connect(self.search)
        self.reset_btn = QPushButton("重置")
        self.reset_btn.clicked.connect(self.reset_filters)
        actions.addWidget(self.search_btn)
        actions.addWidget(self.reset_btn)
        actions.addStretch(1)
        self.count_label = muted_label("共 0 条")
        actions.addWidget(self.count_label)
        filter_card.body().addLayout(actions)
        outer.addWidget(filter_card)

        table_card = Card()
        self.table = DataTable(
            [
                ("发布日期", 92),
                ("医院", 200),
                ("项目名称", 320),
                ("中标企业", 220),
                ("中标金额", 110),
                ("地区", 90),
                ("数据源", 150),
            ],
            stretch_column=2,
        )
        self.table.cellDoubleClicked.connect(self._open_detail)
        table_card.body().addWidget(self.table)
        pager = QHBoxLayout()
        self.prev_btn = QPushButton("上一页")
        self.prev_btn.clicked.connect(self._prev_page)
        self.next_btn = QPushButton("下一页")
        self.next_btn.clicked.connect(self._next_page)
        self.pager_label = muted_label("第 1 / 1 页")
        pager.addStretch(1)
        pager.addWidget(self.prev_btn)
        pager.addWidget(self.pager_label)
        pager.addWidget(self.next_btn)
        table_card.body().addLayout(pager)
        outer.addWidget(table_card, 1)

    def _filters(self) -> dict:
        min_amount = _parse_float(self.min_amount_edit.text())
        max_amount = _parse_float(self.max_amount_edit.text())
        return {
            "keyword": self.keyword_edit.text().strip(),
            "hospital": self.hospital_edit.text().strip(),
            "company": self.company_edit.text().strip(),
            "date_from": _normalize_date(self.date_from_edit.text()),
            "date_to": _normalize_date(self.date_to_edit.text()),
            "min_amount": min_amount,
            "max_amount": max_amount,
            "city": self.city_combo.currentData() or "",
            "order": self.order_combo.currentData() or "date_desc",
        }

    def search(self) -> None:
        self._page = 1
        self.refresh_data()

    def refresh_data(self) -> None:
        filters = self._filters()
        self._page_size = int(self.page_size_combo.currentData() or 100)
        try:
            total = db.count_bids(
                self.ctx.conn,
                **{k: filters[k] for k in ("keyword", "hospital", "company", "date_from", "date_to", "min_amount", "max_amount", "city")},
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "查询失败", f"查询中标记录失败：{exc}")
            return
        pages = max(1, math.ceil(total / self._page_size)) if total else 1
        if self._page > pages:
            self._page = pages
        if self._page < 1:
            self._page = 1
        self._total = total
        rows = db.search_bids(
            self.ctx.conn,
            **filters,
            limit=self._page_size,
            offset=(self._page - 1) * self._page_size,
        )
        self.table.set_rows(
            [
                [
                    row.get("publish_date") or "",
                    row.get("hospital_display") or row.get("hospital_name") or "",
                    row.get("project_name") or "",
                    row.get("company_names") or "",
                    row.get("winning_amount_text") or format_amount(row.get("winning_amount_yuan")),
                    "".join(part for part in (row.get("city") or "", row.get("district") or "") if part),
                    row.get("source_name") or "",
                ]
                for row in rows
            ],
            [row["id"] for row in rows],
        )
        self.count_label.setText(f"共 {total:,} 条记录")
        self.pager_label.setText(f"第 {self._page} / {pages} 页 · 本页 {len(rows)} 条")
        self.prev_btn.setEnabled(self._page > 1)
        self.next_btn.setEnabled(self._page < pages)

    def reset_filters(self) -> None:
        for widget in (
            self.keyword_edit,
            self.hospital_edit,
            self.company_edit,
            self.date_from_edit,
            self.date_to_edit,
            self.min_amount_edit,
            self.max_amount_edit,
        ):
            widget.clear()
        self.city_combo.setCurrentIndex(0)
        self.order_combo.setCurrentIndex(0)
        self._page = 1
        self.refresh_data()

    def set_filter(self, *, hospital: str = "", company: str = "", keyword: str = "") -> None:
        self.reset_silent()
        self.hospital_edit.setText(hospital)
        self.company_edit.setText(company)
        self.keyword_edit.setText(keyword)
        self.search()

    def reset_silent(self) -> None:
        for widget in (
            self.keyword_edit,
            self.hospital_edit,
            self.company_edit,
            self.date_from_edit,
            self.date_to_edit,
            self.min_amount_edit,
            self.max_amount_edit,
        ):
            widget.clear()
        self.city_combo.setCurrentIndex(0)
        self.order_combo.setCurrentIndex(0)

    def _on_page_size_changed(self) -> None:
        if self._total:
            self.refresh_data()

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh_data()

    def _next_page(self) -> None:
        pages = max(1, math.ceil(self._total / max(1, self._page_size))) if self._total else 1
        if self._page < pages:
            self._page += 1
            self.refresh_data()

    def _open_detail(self, row: int, _column: int) -> None:
        bid_id = self.table.row_payload(row)
        if bid_id is None:
            return
        detail = db.get_bid_detail(self.ctx.conn, int(bid_id))
        if detail:
            BidDetailDialog(self, detail).exec()

    def _export_csv(self) -> None:
        default_name = f"医信通_中标记录_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出中标记录", default_name, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            count = db.export_bids_csv(self.ctx.conn, Path(path), **self._filters())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", f"导出 CSV 失败：{exc}")
            return
        QMessageBox.information(self, "导出完成", f"已导出 {count:,} 条中标记录到：\n{path}")


__all__ = ["BidsPage"]
