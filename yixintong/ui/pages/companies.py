"""中标企业库页面：支持跟进分类筛选、备注、导出与中标医院明细。"""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from yixintong.core import db
from yixintong.ui.pages.company_dialog import CompanyDetailDialog
from yixintong.ui.widgets import Card, DataTable, PageHeader, format_amount, muted_label

_STATUS_COLORS = {
    "未跟进": "#64748b",
    "跟进中": "#2563eb",
    "无效": "#94a3b8",
    "不愿接触": "#dc2626",
    "跟进良好": "#15803d",
    "特别优秀": "#7c3aed",
}


class CompaniesPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._page = 1
        self._page_size = 100
        self._total = 0
        self._loading_status = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        header = PageHeader(
            "中标企业",
            "中标企业跟进库 · 记录跟进分类与备注，双击查看中标医院明细",
        )
        self.detail_btn = QPushButton("查看/编辑跟进")
        self.detail_btn.clicked.connect(self._open_selected)
        self.export_btn = QPushButton("导出企业清单")
        self.export_btn.clicked.connect(self._export_csv)
        header.add_action(self.detail_btn)
        header.add_action(self.export_btn)
        outer.addWidget(header)

        search_card = Card()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("企业名称 / 地址 / 统一社会信用代码 / 备注")
        self.search_edit.returnPressed.connect(self.search)
        row.addWidget(self.search_edit, 1)
        row.addWidget(muted_label("跟进分类"))
        self.status_combo = QComboBox()
        self.status_combo.setMinimumWidth(140)
        self.status_combo.addItem("全部状态", "")
        for status in db.FOLLOW_STATUSES:
            self.status_combo.addItem(status, status)
        self.status_combo.currentIndexChanged.connect(self._on_status_changed)
        row.addWidget(self.status_combo)
        self.search_btn = QPushButton("查询")
        self.search_btn.clicked.connect(self.search)
        self.reset_btn = QPushButton("重置")
        self.reset_btn.clicked.connect(self.reset_search)
        row.addWidget(self.search_btn)
        row.addWidget(self.reset_btn)
        self.count_label = muted_label("共 0 家企业")
        row.addWidget(self.count_label)
        search_card.body().addLayout(row)
        outer.addWidget(search_card)

        table_card = Card()
        self.table = DataTable(
            [
                ("中标企业", 220),
                ("跟进分类", 82),
                ("备注", 180),
                ("中标次数", 70),
                ("覆盖医院", 70),
                ("中标总金额", 110),
                ("最近中标日期", 95),
                ("企业地址", 180),
            ],
            stretch_column=0,
        )
        self.table.cellDoubleClicked.connect(self._open_company)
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

    def _on_status_changed(self) -> None:
        if self._loading_status:
            return
        self.search()

    def search(self) -> None:
        self._page = 1
        self.refresh_data()

    def reset_search(self) -> None:
        self.search_edit.clear()
        self._loading_status = True
        try:
            self.status_combo.setCurrentIndex(0)
        finally:
            self._loading_status = False
        self.search()

    def _update_status_options(self) -> None:
        counts = db.company_status_counts(self.ctx.conn)
        total = sum(counts.values())
        current = self.status_combo.currentData() or ""
        self._loading_status = True
        try:
            for index in range(self.status_combo.count()):
                code = self.status_combo.itemData(index) or ""
                if not code:
                    self.status_combo.setItemText(index, f"全部状态 ({total})")
                else:
                    self.status_combo.setItemText(index, f"{code} ({counts.get(code, 0)})")
            target = self.status_combo.findData(current)
            self.status_combo.setCurrentIndex(target if target >= 0 else 0)
        finally:
            self._loading_status = False

    def refresh_data(self) -> None:
        self._update_status_options()
        keyword = self.search_edit.text().strip()
        follow_status = self.status_combo.currentData() or ""
        total = db.count_companies(
            self.ctx.conn, keyword=keyword, follow_status=follow_status
        )
        pages = max(1, math.ceil(total / self._page_size)) if total else 1
        self._page = max(1, min(self._page, pages))
        self._total = total
        rows = db.list_companies(
            self.ctx.conn,
            keyword=keyword,
            follow_status=follow_status,
            limit=self._page_size,
            offset=(self._page - 1) * self._page_size,
        )
        self.table.set_rows(
            [
                [
                    row.get("name") or "",
                    row.get("follow_status") or db.DEFAULT_FOLLOW_STATUS,
                    row.get("remark") or "",
                    row.get("bid_count") or 0,
                    row.get("hospital_count") or 0,
                    format_amount(row.get("total_amount_yuan")),
                    row.get("latest_date") or "—",
                    row.get("address") or "",
                ]
                for row in rows
            ],
            [row for row in rows],
        )
        for index, row in enumerate(rows):
            status = row.get("follow_status") or db.DEFAULT_FOLLOW_STATUS
            item = self.table.item(index, 1)
            if item is not None:
                item.setForeground(QColor(_STATUS_COLORS.get(status, "#2563eb")))
                font = item.font()
                font.setBold(True)
                item.setFont(font)
        self.count_label.setText(f"共 {total:,} 家企业")
        self.pager_label.setText(f"第 {self._page} / {pages} 页")
        self.prev_btn.setEnabled(self._page > 1)
        self.next_btn.setEnabled(self._page < pages)

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh_data()

    def _next_page(self) -> None:
        pages = max(1, math.ceil(self._total / self._page_size)) if self._total else 1
        if self._page < pages:
            self._page += 1
            self.refresh_data()

    def _open_company_by_id(self, company_id: int) -> None:
        try:
            dialog = CompanyDetailDialog(self.ctx, company_id, self)
        except ValueError as exc:
            QMessageBox.warning(self, "打开失败", str(exc))
            self.refresh_data()
            return
        dialog.exec()
        if dialog.saved:
            self.refresh_data()

    def _open_company(self, row: int, _column: int) -> None:
        payload = self.table.row_payload(row)
        if not payload:
            return
        self._open_company_by_id(int(payload["id"]))

    def _open_selected(self) -> None:
        row = self.table.currentRow()
        payload = self.table.row_payload(row) if row >= 0 else None
        if not payload:
            QMessageBox.information(self, "提示", "请先在列表中选择一个中标企业。")
            return
        self._open_company_by_id(int(payload["id"]))

    def _export_csv(self) -> None:
        default_name = f"医信通_中标企业清单_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出中标企业清单", default_name, "CSV 文件 (*.csv)")
        if not path:
            return
        keyword = self.search_edit.text().strip()
        follow_status = self.status_combo.currentData() or ""
        try:
            count = db.export_companies_csv(
                self.ctx.conn,
                Path(path),
                keyword=keyword,
                follow_status=follow_status,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", f"导出企业清单失败：{exc}")
            return
        QMessageBox.information(self, "导出完成", f"已导出 {count:,} 家企业的跟进清单到：\n{path}")


__all__ = ["CompaniesPage"]
