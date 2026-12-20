"""数据源与刷新设置页。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from yixintong.core import db
from yixintong.ui.widgets import (
    Card,
    NumberStepper,
    PageHeader,
    format_time,
    muted_label,
)


class SourcesPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._loading = False
        self._sources: list[dict] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        header = PageHeader(
            "数据源与刷新",
            "配置通过哪些公开渠道获取中标信息、采用哪种方式刷新，以及自动更新频率",
        )
        self.refresh_all_btn = QPushButton("立即刷新全部")
        self.refresh_all_btn.clicked.connect(lambda: self._start("incremental", None))
        header.add_action(self.refresh_all_btn)
        outer.addWidget(header)

        self.source_card = Card(
            "中标信息来源",
            "覆盖政府采购结果、政府采购合同、工程建设结果及湖北政采官网多个公开渠道，跨来源自动去重",
        )
        self.source_table = QTableWidget(0, 6)
        self.source_table.setHorizontalHeaderLabels(
            ["启用", "数据源", "获取方式", "上次成功", "上次新增", "状态 / 提示"]
        )
        self.source_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.source_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.source_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.source_table.setAlternatingRowColors(True)
        self.source_table.setShowGrid(False)
        self.source_table.setWordWrap(False)
        self.source_table.verticalHeader().setVisible(False)
        self.source_table.verticalHeader().setDefaultSectionSize(38)
        header_view = self.source_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Fixed)
        self.source_table.setColumnWidth(0, 50)
        header_view.setSectionResizeMode(1, QHeaderView.Fixed)
        self.source_table.setColumnWidth(1, 360)
        header_view.setSectionResizeMode(2, QHeaderView.Fixed)
        self.source_table.setColumnWidth(2, 150)
        header_view.setSectionResizeMode(3, QHeaderView.Fixed)
        self.source_table.setColumnWidth(3, 135)
        header_view.setSectionResizeMode(4, QHeaderView.Fixed)
        self.source_table.setColumnWidth(4, 70)
        header_view.setSectionResizeMode(5, QHeaderView.Stretch)
        self.source_table.itemChanged.connect(self._on_item_changed)
        self.source_table.cellDoubleClicked.connect(lambda *_: self._refresh_selected())
        self.source_card.body().addWidget(self.source_table)

        source_actions = QHBoxLayout()
        source_actions.setSpacing(8)
        self.refresh_selected_btn = QPushButton("刷新选中来源")
        self.refresh_selected_btn.clicked.connect(self._refresh_selected)
        self.backfill_btn = QPushButton("全量补录")
        self.backfill_btn.setToolTip(
            "按来源历史页逐页补录并自动去重；已选中来源时只补录该来源，未选中时补录全部已启用来源"
        )
        self.backfill_btn.clicked.connect(self._backfill)
        self.stop_btn = QPushButton("停止刷新")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        source_actions.addWidget(self.refresh_selected_btn)
        source_actions.addWidget(self.backfill_btn)
        source_actions.addWidget(self.stop_btn)
        self.count_label = muted_label("")
        source_actions.addWidget(self.count_label)
        source_actions.addStretch(1)
        self.progress_label = muted_label("就绪")
        source_actions.addWidget(self.progress_label)
        self.source_card.body().addLayout(source_actions)
        outer.addWidget(self.source_card)

        settings_card = Card("刷新设置", "修改后点击保存，立即生效")
        form = QHBoxLayout()
        form.setSpacing(10)
        self.auto_checkbox = QCheckBox("开启自动刷新")
        form.addWidget(self.auto_checkbox)
        form.addWidget(muted_label("刷新间隔"))
        self.interval_combo = QComboBox()
        self.interval_combo.setMinimumWidth(112)
        for minutes, label in (
            (15, "每 15 分钟"),
            (30, "每 30 分钟"),
            (60, "每 1 小时"),
            (180, "每 3 小时"),
            (360, "每 6 小时"),
        ):
            self.interval_combo.addItem(label, minutes)
        form.addWidget(self.interval_combo)
        form.addWidget(muted_label("增量页数"))
        self.pages_stepper = NumberStepper(
            minimum=1,
            maximum=20,
            value=3,
            step=1,
            suffix=" 页",
        )
        pages_tip = "每次增量刷新每个来源最多抓取的页数；数值越大越完整，但耗时更长"
        self.pages_stepper.setToolTip(pages_tip)
        self.pages_stepper.value_label.setToolTip(pages_tip)
        form.addWidget(self.pages_stepper)
        form.addWidget(muted_label("抓取间隔"))
        self.delay_stepper = NumberStepper(
            minimum=0,
            maximum=3000,
            value=350,
            step=50,
            suffix=" ms",
        )
        delay_tip = "每次请求之间的等待时间（毫秒），避免对公开网站造成压力"
        self.delay_stepper.setToolTip(delay_tip)
        self.delay_stepper.value_label.setToolTip(delay_tip)
        form.addWidget(self.delay_stepper)
        form.addStretch(1)
        self.save_settings_btn = QPushButton("保存刷新设置")
        self.save_settings_btn.clicked.connect(self._save_settings)
        form.addWidget(self.save_settings_btn)
        settings_card.body().addLayout(form)
        settings_card.body().addWidget(
            muted_label(
                "增量刷新：抓取各渠道最新公开中标结果（默认每 1 小时一次）；"
                "全量补录：逐页补齐各来源可获取的历史中标记录，耗时较长，建议首次使用时执行一次。"
                "所有来源统一仅采集公立医院作为采购人/招标人的中标信息，并按项目、医院、"
                "中标企业和金额自动去重，不保存公告全文和附件。"
            )
        )
        outer.addWidget(settings_card)

        info_card = Card("数据获取方式说明")
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        self.info_label.setObjectName("Muted")
        info_card.body().addWidget(self.info_label)
        info_card.body().addWidget(
            muted_label(f"独立数据库文件：{self.ctx.paths.db_file}")
        )
        outer.addWidget(info_card)
        outer.addStretch(1)
        self._load_settings()

    def _load_settings(self) -> None:
        cfg = self.ctx.config
        self.auto_checkbox.setChecked(bool(cfg.auto_refresh_enabled))
        index = self.interval_combo.findData(int(cfg.refresh_interval_minutes or 60))
        if index < 0:
            index = self.interval_combo.findData(60)
        self.interval_combo.setCurrentIndex(max(0, index))
        self.pages_stepper.setValue(max(1, min(20, int(cfg.incremental_pages or 3))))
        self.delay_stepper.setValue(max(0, min(3000, int(cfg.request_delay_ms or 350))))

    def refresh_data(self) -> None:
        self._loading = True
        try:
            self._sources = db.get_source_states(self.ctx.conn)
            self.source_table.setRowCount(len(self._sources))
            enabled_count = 0
            for row, item in enumerate(self._sources):
                if item["enabled"]:
                    enabled_count += 1
                check_item = QTableWidgetItem()
                check_item.setFlags(
                    Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable
                )
                check_item.setCheckState(Qt.Checked if item["enabled"] else Qt.Unchecked)
                check_item.setData(Qt.UserRole, item["code"])
                self.source_table.setItem(row, 0, check_item)

                name_item = QTableWidgetItem(item["name"])
                name_item.setToolTip(item.get("description") or item["name"])
                self.source_table.setItem(row, 1, name_item)

                method = f"{item.get('fetch_method') or '公开接口'} · {item['category']}"
                method_item = QTableWidgetItem(method)
                method_item.setToolTip(item.get("description") or method)
                self.source_table.setItem(row, 2, method_item)

                last_success = format_time(item.get("last_success_at", ""))
                self.source_table.setItem(row, 3, QTableWidgetItem(last_success))
                self.source_table.setItem(
                    row, 4, QTableWidgetItem(str(item.get("last_new_count", 0)))
                )
                if item.get("last_error"):
                    status = f"提示：{item['last_error']}"
                elif item.get("last_success_at"):
                    status = f"正常 · 上次扫描 {item.get('last_scanned_pages', 0)} 页"
                else:
                    status = "尚未刷新"
                status_item = QTableWidgetItem(status)
                status_item.setToolTip(status)
                self.source_table.setItem(row, 5, status_item)
            table_height = 44 + max(1, len(self._sources)) * 38
            self.source_table.setFixedHeight(min(360, table_height))
            self.count_label.setText(f"已启用 {enabled_count} / {len(self._sources)} 个来源")

            lines = ["当前内置数据来源（均为公开渠道，无需登录）："]
            for item in self._sources:
                method = item.get("fetch_method") or "公开接口"
                lines.append(
                    f"· {item['name']}（{method}）：{item['description']}"
                )
            lines.append(
                "· 去重机制：按「医院 + 项目 + 中标企业 + 中标金额」生成跨来源去重指纹，"
                "同一中标结果在多个渠道出现时只收录一次，并在刷新结果中显示跳过重复数量。"
            )
            lines.append(
                "· 采集范围：仅保留公立医院作为采购人/招标人的中标记录，提取医院、中标信息和中标企业；"
                "不采集公告全文、附件、联系人电话等无关内容。"
            )
            self.info_label.setText("\n".join(lines))
        finally:
            self._loading = False

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading or item.column() != 0:
            return
        code = item.data(Qt.UserRole)
        if not code:
            return
        enabled = item.checkState() == Qt.Checked
        db.set_source_enabled(self.ctx.conn, str(code), enabled)
        self.refresh_data()
        self.progress_label.setText(
            f"已{'启用' if enabled else '停用'}数据源：{self._source_name(str(code))}"
        )

    def _source_name(self, code: str) -> str:
        for item in self._sources:
            if item["code"] == code:
                return item["short_name"]
        return code

    def _selected_code(self) -> str:
        row = self.source_table.currentRow()
        if row < 0 or row >= len(self._sources):
            return ""
        return str(self._sources[row]["code"])

    def _refresh_selected(self) -> None:
        code = self._selected_code()
        if not code:
            QMessageBox.information(self, "提示", "请先在上方列表中选中一个数据来源。")
            return
        self._start("incremental", [code])

    def _backfill(self) -> None:
        code = self._selected_code()
        target = self._source_name(code) if code else "所有已启用来源"
        answer = QMessageBox.question(
            self,
            "全量补录",
            f"将对「{target}」执行历史全量补录，将逐页抓取公开中标信息并自动去重，可能需要几分钟。\n确认开始吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._start("backfill", [code] if code else None)

    def _start(self, mode: str, source_codes: list[str] | None) -> None:
        main_window = self.ctx.main_window
        if main_window is None or not hasattr(main_window, "start_sync"):
            return
        main_window.start_sync(
            mode=mode,
            source_codes=source_codes,
            only_enabled=source_codes is None,
        )

    def _stop(self) -> None:
        main_window = self.ctx.main_window
        if main_window is not None and hasattr(main_window, "stop_sync"):
            main_window.stop_sync()

    def _save_settings(self) -> None:
        cfg = self.ctx.config
        cfg.auto_refresh_enabled = self.auto_checkbox.isChecked()
        cfg.refresh_interval_minutes = int(self.interval_combo.currentData() or 60)
        cfg.incremental_pages = int(self.pages_stepper.value())
        cfg.request_delay_ms = int(self.delay_stepper.value())
        try:
            self.ctx.save_config()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "保存失败", f"保存设置失败：{exc}")
            return
        main_window = self.ctx.main_window
        if main_window is not None and hasattr(main_window, "reload_schedule"):
            main_window.reload_schedule()
        self.progress_label.setText("刷新设置已保存")

    def set_running(self, running: bool) -> None:
        self.refresh_all_btn.setEnabled(not running)
        self.refresh_selected_btn.setEnabled(not running)
        self.backfill_btn.setEnabled(not running)
        self.save_settings_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)

    def on_progress(self, message: str) -> None:
        self.progress_label.setText(message)


__all__ = ["SourcesPage"]
