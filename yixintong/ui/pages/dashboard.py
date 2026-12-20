"""数据总览页。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from yixintong.core import db
from yixintong.ui.pages.detail_dialog import BidDetailDialog
from yixintong.ui.widgets import (
    Card,
    DataTable,
    MetricCard,
    PageHeader,
    format_amount,
    format_time,
    muted_label,
)


class DashboardPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)

        header = PageHeader(
            "数据总览",
            "湖北省公立医院中标记录数据库 · 只收录医院、中标信息与中标企业",
        )
        self.refresh_btn = QPushButton("立即刷新全部")
        self.refresh_btn.clicked.connect(
            lambda: self.ctx.main_window.start_sync(mode="incremental")
            if self.ctx.main_window
            else None
        )
        header.add_action(self.refresh_btn)
        outer.addWidget(header)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(12)
        self.metric_bids = MetricCard("中标记录", "0", "湖北省公立医院中标记录总数")
        self.metric_hospitals = MetricCard("公立医院", "0", "有中标记录的公立医院数")
        self.metric_companies = MetricCard("中标企业", "0", "中标企业总数")
        self.metric_cities = MetricCard("覆盖地区", "0", "覆盖湖北地市/区县数")
        for card in (self.metric_bids, self.metric_hospitals, self.metric_companies, self.metric_cities):
            metrics_row.addWidget(card)
        outer.addLayout(metrics_row)

        self.source_card = Card("数据源状态", "自动更新任务运行情况")
        self.source_status_label = QLabel("尚未刷新")
        self.source_status_label.setWordWrap(True)
        self.source_status_label.setObjectName("Muted")
        self.source_card.body().addWidget(self.source_status_label)
        outer.addWidget(self.source_card)

        split = QHBoxLayout()
        split.setSpacing(12)

        left_card = Card("最新中标记录", "双击查看完整医院/中标/企业信息")
        self.recent_table = DataTable(
            [
                ("发布日期", 92),
                ("医院", 190),
                ("项目名称", 260),
                ("中标企业", 200),
                ("中标金额", 110),
            ],
            stretch_column=2,
        )
        self.recent_table.setMinimumHeight(240)
        self.recent_table.cellDoubleClicked.connect(self._open_detail)
        left_card.body().addWidget(self.recent_table)
        split.addWidget(left_card, 3)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        hospitals_card = Card("中标活跃医院", "按中标记录数排序")
        self.top_hospitals = DataTable(
            [("医院", 220), ("中标数", 70)],
            stretch_column=0,
        )
        self.top_hospitals.setMinimumHeight(120)
        hospitals_card.body().addWidget(self.top_hospitals)
        right_col.addWidget(hospitals_card)

        companies_card = Card("中标活跃企业", "按中标记录数排序")
        self.top_companies = DataTable(
            [("中标企业", 220), ("中标数", 70)],
            stretch_column=0,
        )
        self.top_companies.setMinimumHeight(120)
        companies_card.body().addWidget(self.top_companies)
        right_col.addWidget(companies_card)
        split.addLayout(right_col, 2)
        outer.addLayout(split, 1)

    def refresh_data(self) -> None:
        stats = db.dashboard_stats(self.ctx.conn)
        self.metric_bids.set_value(
            f"{int(stats.get('bid_count') or 0):,}",
            f"最近中标发布日期：{stats.get('latest_date') or '暂无'}",
        )
        self.metric_hospitals.set_value(f"{int(stats.get('hospital_count') or 0):,}", "有中标记录的公立医院")
        self.metric_companies.set_value(f"{int(stats.get('company_count') or 0):,}", "中标企业总数")
        self.metric_cities.set_value(
            f"{int(stats.get('city_count') or 0)}",
            f"累计中标金额：{format_amount(stats.get('total_amount_yuan'))}",
        )

        sources = db.get_source_states(self.ctx.conn)
        lines = []
        for item in sources:
            enabled = "已启用" if item["enabled"] else "已停用"
            if item.get("last_success_at"):
                text = (
                    f"● {item['short_name']}（{enabled}）：上次成功 {format_time(item['last_success_at'])}"
                    f"，新增 {item.get('last_new_count', 0)} 条"
                )
            else:
                text = f"○ {item['short_name']}（{enabled}）：尚未刷新"
            if item.get("last_error"):
                text += f" · 提示：{item['last_error'][:100]}"
            lines.append(text)
        self.source_status_label.setText("\n".join(lines) or "尚未配置数据源")

        recent = db.search_bids(self.ctx.conn, order="date_desc", limit=12)
        self.recent_table.set_rows(
            [
                [
                    row.get("publish_date") or "",
                    row.get("hospital_display") or row.get("hospital_name") or "",
                    row.get("project_name") or "",
                    row.get("company_names") or "",
                    row.get("winning_amount_text") or format_amount(row.get("winning_amount_yuan")),
                ]
                for row in recent
            ],
            [row["id"] for row in recent],
        )

        top_hospitals = db.list_hospitals(self.ctx.conn, limit=6)
        self.top_hospitals.set_rows(
            [[row["name"], row["bid_count"]] for row in top_hospitals],
            [row for row in top_hospitals],
        )
        top_companies = db.list_companies(self.ctx.conn, limit=6)
        self.top_companies.set_rows(
            [[row["name"], row["bid_count"]] for row in top_companies],
            [row for row in top_companies],
        )

    def _open_detail(self, row: int, _column: int) -> None:
        bid_id = self.recent_table.row_payload(row)
        if bid_id is None:
            return
        detail = db.get_bid_detail(self.ctx.conn, int(bid_id))
        if detail:
            BidDetailDialog(self, detail).exec()


__all__ = ["DashboardPage"]
