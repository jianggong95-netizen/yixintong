"""公立医院库页面：支持省、市、区县三级级联筛选。"""

from __future__ import annotations

import math

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from yixintong.core import db
from yixintong.ui.widgets import Card, DataTable, PageHeader, format_amount, muted_label


class HospitalsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._page = 1
        self._page_size = 100
        self._total = 0
        self._loading = True
        self._region_options: dict = {
            "provinces": ["湖北省"],
            "cities": [],
            "districts_by_city": {},
            "all_districts": [],
        }

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        header = PageHeader(
            "公立医院",
            "湖北省有中标记录的公立医院 · 按省/市/区县筛选，双击查看该医院全部中标记录",
        )
        outer.addWidget(header)

        search_card = Card()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("医院名称 / 地址关键词")
        self.search_edit.setMinimumWidth(180)
        self.search_edit.returnPressed.connect(self.search)
        row.addWidget(self.search_edit, 1)

        row.addWidget(muted_label("省"))
        self.province_combo = QComboBox()
        self.province_combo.setMinimumWidth(96)
        row.addWidget(self.province_combo)

        row.addWidget(muted_label("市"))
        self.city_combo = QComboBox()
        self.city_combo.setMinimumWidth(110)
        row.addWidget(self.city_combo)

        row.addWidget(muted_label("区/县"))
        self.district_combo = QComboBox()
        self.district_combo.setMinimumWidth(120)
        row.addWidget(self.district_combo)

        self.search_btn = QPushButton("查询")
        self.search_btn.clicked.connect(self.search)
        self.reset_btn = QPushButton("重置")
        self.reset_btn.clicked.connect(self.reset_search)
        row.addWidget(self.search_btn)
        row.addWidget(self.reset_btn)
        self.count_label = muted_label("共 0 家医院")
        row.addWidget(self.count_label)
        search_card.body().addLayout(row)
        outer.addWidget(search_card)

        table_card = Card()
        self.table = DataTable(
            [
                ("医院名称", 290),
                ("省", 70),
                ("市", 100),
                ("区/县", 100),
                ("中标记录数", 80),
                ("中标总金额", 120),
                ("最近中标日期", 105),
                ("医院地址", 230),
            ],
            stretch_column=0,
        )
        self.table.cellDoubleClicked.connect(self._open_hospital)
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

        self._fill_combo(self.province_combo, [("全部省份", ""), ("湖北省", "湖北省")], "")
        self._fill_combo(self.city_combo, [("全部城市", "")], "")
        self._fill_combo(self.district_combo, [("全部区县", "")], "")
        self.province_combo.currentIndexChanged.connect(self._on_province_changed)
        self.city_combo.currentIndexChanged.connect(self._on_city_changed)
        self.district_combo.currentIndexChanged.connect(self._on_district_changed)
        self._loading = False

    @staticmethod
    def _fill_combo(combo: QComboBox, items: list[tuple[str, str]], current: str) -> None:
        combo.blockSignals(True)
        combo.clear()
        for label, value in items:
            combo.addItem(label, value)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _filters(self) -> dict:
        return {
            "keyword": self.search_edit.text().strip(),
            "province": self.province_combo.currentData() or "",
            "city": self.city_combo.currentData() or "",
            "district": self.district_combo.currentData() or "",
        }

    def _reload_region_options(self) -> None:
        filters = self._filters()
        options = db.get_hospital_region_options(
            self.ctx.conn,
            keyword=filters["keyword"],
            province=filters["province"],
        )
        self._region_options = options
        self._loading = True
        try:
            province_items = [("全部省份", "")]
            province_items.extend((item, item) for item in options.get("provinces", []))
            self._fill_combo(self.province_combo, province_items, filters["province"])

            city_items = [("全部城市", "")]
            city_items.extend((item, item) for item in options.get("cities", []))
            self._fill_combo(self.city_combo, city_items, filters["city"])
            city = self.city_combo.currentData() or ""

            if city:
                districts = options.get("districts_by_city", {}).get(city, [])
            else:
                districts = options.get("all_districts", [])
            district_items = [("全部区县", "")]
            district_items.extend((item, item) for item in districts)
            self._fill_combo(self.district_combo, district_items, filters["district"])
        finally:
            self._loading = False

    def _rebuild_district_options(self) -> None:
        self._loading = True
        try:
            city = self.city_combo.currentData() or ""
            if city:
                districts = self._region_options.get("districts_by_city", {}).get(city, [])
            else:
                districts = self._region_options.get("all_districts", [])
            items = [("全部区县", "")]
            items.extend((item, item) for item in districts)
            self._fill_combo(self.district_combo, items, "")
        finally:
            self._loading = False

    def _on_province_changed(self) -> None:
        if self._loading:
            return
        self._reload_region_options()
        self.search()

    def _on_city_changed(self) -> None:
        if self._loading:
            return
        self._rebuild_district_options()
        self.search()

    def _on_district_changed(self) -> None:
        if self._loading:
            return
        self.search()

    def search(self) -> None:
        self._page = 1
        self.refresh_data()

    def reset_search(self) -> None:
        self._loading = True
        try:
            self.search_edit.clear()
            self._fill_combo(self.province_combo, [("全部省份", ""), ("湖北省", "湖北省")], "")
            self._fill_combo(self.city_combo, [("全部城市", "")], "")
            self._fill_combo(self.district_combo, [("全部区县", "")], "")
        finally:
            self._loading = False
        self.search()

    def refresh_data(self) -> None:
        self._reload_region_options()
        filters = self._filters()
        total = db.count_hospitals(self.ctx.conn, **filters)
        pages = max(1, math.ceil(total / self._page_size)) if total else 1
        self._page = max(1, min(self._page, pages))
        self._total = total
        rows = db.list_hospitals(
            self.ctx.conn,
            **filters,
            limit=self._page_size,
            offset=(self._page - 1) * self._page_size,
        )
        self.table.set_rows(
            [
                [
                    row.get("name") or "",
                    "湖北省",
                    row.get("city") or "—",
                    row.get("district") or "—",
                    row.get("bid_count") or 0,
                    format_amount(row.get("total_amount_yuan")),
                    row.get("latest_date") or "—",
                    row.get("address") or "",
                ]
                for row in rows
            ],
            [row for row in rows],
        )
        self.count_label.setText(f"共 {total:,} 家医院")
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

    def _open_hospital(self, row: int, _column: int) -> None:
        payload = self.table.row_payload(row)
        if not payload:
            return
        name = payload.get("name") or ""
        main_window = self.ctx.main_window
        if main_window is not None and hasattr(main_window, "show_bids_for_hospital"):
            main_window.show_bids_for_hospital(name)


__all__ = ["HospitalsPage"]
