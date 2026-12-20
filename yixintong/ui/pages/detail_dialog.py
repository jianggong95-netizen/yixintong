"""中标记录详情对话框：只展示医院、中标信息与中标企业。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from yixintong.ui.widgets import format_amount, muted_label


def _selectable(text: str) -> QLabel:
    label = QLabel(str(text or "—"))
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setObjectName("DetailValue")
    return label


class BidDetailDialog(QDialog):
    def __init__(self, parent: QWidget | None, detail: dict):
        super().__init__(parent)
        self._detail = detail
        self.setWindowTitle("中标记录详情 - 医信通")
        self.setMinimumSize(760, 660)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        content = QVBoxLayout(container)
        content.setContentsMargins(0, 0, 4, 0)
        content.setSpacing(12)

        hospital_city = detail.get("hospital_city") or detail.get("city") or ""
        hospital_district = detail.get("hospital_district") or detail.get("district") or ""
        region = "".join(part for part in (hospital_city, hospital_district) if part)
        content.addWidget(
            self._section(
                "医院信息",
                [
                    ("医院名称", detail.get("hospital_display") or detail.get("hospital_name") or "—"),
                    ("所在地区", region or "—"),
                    ("医院地址", detail.get("hospital_address") or "—"),
                ],
            )
        )
        content.addWidget(
            self._section(
                "中标信息",
                [
                    ("发布日期", detail.get("publish_date") or "—"),
                    ("项目名称", detail.get("project_name") or "—"),
                    ("项目编号", detail.get("project_code") or "—"),
                    (
                        "中标金额",
                        detail.get("winning_amount_text")
                        or format_amount(detail.get("winning_amount_yuan")),
                    ),
                    ("公告标题", detail.get("announcement_title") or "—"),
                    ("数据来源", detail.get("source_name") or "—"),
                ],
            )
        )
        companies = detail.get("companies") or []
        if companies:
            for index, company in enumerate(companies):
                role = "主中标企业" if company.get("is_primary") else f"中标企业 {index + 1}"
                content.addWidget(
                    self._section(
                        "中标企业信息" if index == 0 else "其他中标企业",
                        [
                            (role, company.get("company_name") or "—"),
                            (
                                "企业地址",
                                company.get("company_address")
                                or company.get("company_latest_address")
                                or "—",
                            ),
                            (
                                "统一社会信用代码",
                                company.get("credit_code")
                                or company.get("company_latest_code")
                                or "—",
                            ),
                            (
                                "跟进分类",
                                company.get("company_follow_status") or "未跟进",
                            ),
                            ("备注", company.get("company_remark") or "—"),
                        ],
                    )
                )
        else:
            content.addWidget(self._section("中标企业信息", [("企业名称", "—")]))
        content.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.addWidget(muted_label("仅保留医院、中标信息与中标企业数据"))
        buttons.addStretch(1)
        url = str(detail.get("source_url") or "").strip()
        if url:
            open_btn = QPushButton("打开原公告")
            open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            buttons.addWidget(open_btn)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        outer.addLayout(buttons)

    @staticmethod
    def _section(title: str, pairs: list[tuple[str, str]]) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QGridLayout(frame)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        layout.addWidget(title_label, 0, 0, 1, 2)
        for row, (key, value) in enumerate(pairs, start=1):
            key_label = muted_label(key)
            key_label.setAlignment(Qt.AlignRight | Qt.AlignTop)
            key_label.setMinimumWidth(110)
            layout.addWidget(key_label, row, 0)
            layout.addWidget(_selectable(value), row, 1)
        layout.setColumnStretch(1, 1)
        return frame


__all__ = ["BidDetailDialog"]
