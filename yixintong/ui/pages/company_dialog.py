"""中标企业详情对话框：跟进分类、备注与中标医院明细。"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from yixintong.core import db
from yixintong.ui.pages.detail_dialog import BidDetailDialog
from yixintong.ui.theme import badge_qss
from yixintong.ui.widgets import (
    Card,
    DataTable,
    current_theme,
    format_amount,
    muted_label,
)

STATUS_BADGE_KIND = {
    "未跟进": "low",
    "跟进中": "info",
    "无效": "low",
    "不愿接触": "high",
    "跟进良好": "info",
    "特别优秀": "mid",
}


def _selectable(text: str) -> QLabel:
    label = QLabel(str(text or "—"))
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setObjectName("DetailValue")
    return label


class CompanyDetailDialog(QDialog):
    def __init__(self, ctx, company_id: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.company_id = int(company_id)
        detail = db.get_company_detail(ctx.conn, self.company_id)
        if not detail:
            raise ValueError("中标企业不存在或已被删除")
        self._detail = detail
        self.saved = False
        self._initial_status = detail.get("follow_status") or db.DEFAULT_FOLLOW_STATUS
        self._initial_remark = detail.get("remark") or ""

        name = detail.get("name") or ""
        self.setWindowTitle(f"中标企业详情 - {name} - 医信通")
        self.setMinimumSize(980, 820)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel(name)
        title.setObjectName("DetailTitle")
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        header.addWidget(title, 1)
        self.status_badge = QLabel(self._initial_status)
        header.addWidget(self.status_badge)
        outer.addLayout(header)

        outer.addWidget(self._build_info_card(detail))
        outer.addWidget(self._build_follow_card())
        outer.addWidget(self._build_bids_card(), 1)

        buttons = QHBoxLayout()
        self.copy_btn = QPushButton("复制企业名称")
        self.copy_btn.clicked.connect(self._copy_name)
        self.all_bids_btn = QPushButton("查看该企业全部中标记录")
        self.all_bids_btn.clicked.connect(self._open_all_bids)
        buttons.addWidget(self.copy_btn)
        buttons.addWidget(self.all_bids_btn)
        buttons.addStretch(1)
        self.feedback_label = muted_label("")
        buttons.addWidget(self.feedback_label)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self._close_clicked)
        buttons.addWidget(close_btn)
        outer.addLayout(buttons)

        self._update_status_badge(self._initial_status)
        self._fill_bids()

    def _build_info_card(self, detail: dict) -> QFrame:
        card = Card("企业概况", "用于联系中标企业的核心信息")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        region_items = [
            ("中标次数", f"{int(detail.get('bid_count') or 0)} 次"),
            ("覆盖医院", f"{int(detail.get('hospital_count') or 0)} 家"),
            ("中标总金额", format_amount(detail.get("total_amount_yuan"))),
            ("最近中标日期", detail.get("latest_date") or "—"),
            ("统一社会信用代码", detail.get("credit_code") or "—"),
            ("企业地址", detail.get("address") or "—"),
        ]
        for idx, (key, value) in enumerate(region_items):
            row, col = divmod(idx, 2)
            key_label = muted_label(key)
            key_label.setAlignment(Qt.AlignRight | Qt.AlignTop)
            key_label.setMinimumWidth(100)
            grid.addWidget(key_label, row, col * 2)
            grid.addWidget(_selectable(value), row, col * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        card.body().addLayout(grid)
        return card

    def _build_follow_card(self) -> QFrame:
        card = Card("跟进记录", "每个中标单位单独保存跟进分类和备注，方便后期联系不同中标商")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(muted_label("跟进分类"))
        self.status_combo = QComboBox()
        self.status_combo.setMinimumWidth(150)
        for status in db.FOLLOW_STATUSES:
            self.status_combo.addItem(status, status)
        index = self.status_combo.findData(self._initial_status)
        self.status_combo.setCurrentIndex(index if index >= 0 else 0)
        row.addWidget(self.status_combo)
        self.save_btn = QPushButton("保存跟进信息")
        self.save_btn.clicked.connect(lambda: self._save(show_feedback=True))
        row.addWidget(self.save_btn)
        row.addWidget(muted_label("保存后同步到企业列表和导出清单"))
        row.addStretch(1)
        card.body().addLayout(row)

        card.body().addWidget(muted_label("备注内容"))
        self.remark_edit = QPlainTextEdit()
        self.remark_edit.setPlaceholderText(
            "记录联系人、电话、主营产品、合作意向、下次跟进时间等，方便后续逐一联系中标商"
        )
        self.remark_edit.setPlainText(self._initial_remark)
        self.remark_edit.setFixedHeight(92)
        card.body().addWidget(self.remark_edit)
        return card

    def _build_bids_card(self) -> QFrame:
        bid_count = int(self._detail.get("bid_count") or 0)
        hospital_count = int(self._detail.get("hospital_count") or 0)
        card = Card(
            "中标医院明细",
            f"共 {bid_count} 条中标记录 · 覆盖 {hospital_count} 家医院 · 双击查看完整公告信息",
        )
        self.bids_table = DataTable(
            [
                ("发布日期", 92),
                ("医院", 210),
                ("地区", 110),
                ("项目名称", 310),
                ("中标金额", 115),
            ],
            stretch_column=3,
        )
        self.bids_table.setMinimumHeight(220)
        self.bids_table.cellDoubleClicked.connect(self._open_bid_detail)
        card.body().addWidget(self.bids_table)
        return card

    def _fill_bids(self) -> None:
        rows = db.list_company_bids(self.ctx.conn, self.company_id)
        self.bids_table.set_rows(
            [
                [
                    row.get("publish_date") or "",
                    row.get("hospital_display") or row.get("hospital_name") or "",
                    "".join(
                        part
                        for part in (row.get("hospital_city") or "", row.get("hospital_district") or "")
                        if part
                    ),
                    row.get("project_name") or "",
                    row.get("winning_amount_text")
                    or format_amount(row.get("winning_amount_yuan")),
                ]
                for row in rows
            ],
            [row["id"] for row in rows],
        )

    def _update_status_badge(self, status: str) -> None:
        kind = STATUS_BADGE_KIND.get(status, "info")
        self.status_badge.setText(status)
        self.status_badge.setStyleSheet(badge_qss(kind, current_theme()))

    def _is_dirty(self) -> bool:
        status = self.status_combo.currentData() or self.status_combo.currentText()
        remark = self.remark_edit.toPlainText().strip()
        return status != self._initial_status or remark != self._initial_remark

    def _save(self, *, show_feedback: bool = True) -> bool:
        status = self.status_combo.currentData() or self.status_combo.currentText()
        remark = self.remark_edit.toPlainText().strip()
        try:
            ok = db.update_company_followup(
                self.ctx.conn,
                self.company_id,
                follow_status=status,
                remark=remark,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "保存失败", f"保存跟进信息失败：{exc}")
            return False
        if not ok:
            QMessageBox.warning(self, "保存失败", "未找到对应的中标企业，保存失败。")
            return False
        self._initial_status = status
        self._initial_remark = remark
        self.saved = True
        self._update_status_badge(status)
        if show_feedback:
            self.feedback_label.setText(f"已保存 {datetime.now().strftime('%H:%M:%S')}")
        return True

    def _copy_name(self) -> None:
        name = self._detail.get("name") or ""
        QApplication.clipboard().setText(name)
        self.feedback_label.setText("已复制企业名称")

    def _confirm_close(self) -> bool:
        if not self._is_dirty():
            return True
        answer = QMessageBox.question(
            self,
            "未保存的跟进信息",
            "跟进分类或备注已修改，是否保存后关闭？",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.Yes,
        )
        if answer == QMessageBox.Yes:
            return self._save(show_feedback=False)
        return answer == QMessageBox.No

    def _close_clicked(self) -> None:
        if self._confirm_close():
            self.accept()

    def _open_all_bids(self) -> None:
        if not self._confirm_close():
            return
        name = self._detail.get("name") or ""
        main_window = self.ctx.main_window
        self.accept()
        if main_window is not None and hasattr(main_window, "show_bids_for_company"):
            main_window.show_bids_for_company(name)

    def _open_bid_detail(self, row: int, _column: int) -> None:
        bid_id = self.bids_table.row_payload(row)
        if bid_id is None:
            return
        detail = db.get_bid_detail(self.ctx.conn, int(bid_id))
        if detail:
            BidDetailDialog(self, detail).exec()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._confirm_close():
            event.accept()
        else:
            event.ignore()


__all__ = ["CompanyDetailDialog"]
