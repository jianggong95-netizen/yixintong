"""数据源与刷新设置页。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QAbstractItemView,
)

from yixintong.core import db
from yixintong.ui.widgets import Card, PageHeader, format_time, muted_label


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

        self.source_card = Card("中标信息来源", "勾选启用；双击或选中某行后可单独刷新/补录该来源")
        self.source_table = QTableWidget(0, 6)
        self.source_table.setHorizontalHeaderLabels(
            ["启用", "数据源", "获取方式", "上次成功", "上次新增", "状态 / 提示"]
        )
        self.source_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.source_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.source_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.source_table.setAlternatingRowColors(True)
        self.source_table.setShowGrid(False)
        self.source_table.verticalHeader().setVisible(False)
        self.source_table.verticalHeader().setDefaultSectionSize(34)
        header_view = self.source_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Fixed)
        self.source_table.setColumnWidth(0, 52)
        self.source_table.setColumnWidth(2, 260)
        self.source_table.setColumnWidth(3, 140)
        self.source_table.setColumnWidth(4, 70)
        header_view.setSectionResizeMode(1, QHeaderView.Interactive)
        self.source_table.setColumnWidth(1, 250)
        header_view.setSectionResizeMode(2, QHeaderView.Interactive)
        header_view.setSectionResizeMode(3, QHeaderView.Interactive)
        header_view.setSectionResizeMode(4, QHeaderView.Interactive)
        header_view.setSectionResizeMode(5, QHeaderView.Stretch)
        self.source_table.itemChanged.connect(self._on_item_changed)
        self.source_card.body().addWidget(self.source_table)

        source_actions = QHBoxLayout()
        self.refresh_selected_btn = QPushButton("刷新选中来源")
        self.refresh_selected_btn.clicked.connect(self._refresh_selected)
        self.backfill_btn = QPushButton("全量补录")
        self.backfill_btn.setToolTip("按历史页逐页补录，首次使用建议执行一次")
        self.backfill_btn.clicked.connect(self._backfill)
        self.stop_btn = QPushButton("停止刷新")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        source_actions.addWidget(self.refresh_selected_btn)
        source_actions.addWidget(self.backfill_btn)
        source_actions.addWidget(self.stop_btn)
        source_actions.addStretch(1)
        self.progress_label = muted_label("就绪")
        source_actions.addWidget(self.progress_label)
        self.source_card.body().addLayout(source_actions)
        outer.addWidget(self.source_card)

        settings_card = Card("刷新设置", "修改后点击保存，立即生效")
        form = QHBoxLayout()
        form.setSpacing(12)
        self.auto_checkbox = QCheckBox("开启自动刷新")
        form.addWidget(self.auto_checkbox)
        form.addWidget(muted_label("刷新间隔"))
        self.interval_combo = QComboBox()
        for minutes, label in ((15, "每 15 分钟"), (30, "每 30 分钟"), (60, "每 1 小时"), (180, "每 3 小时"), (360, "每 6 小时")):
            self.interval_combo.addItem(label, minutes)
        form.addWidget(self.interval_combo)
        form.addWidget(muted_label("增量页数"))
        self.pages_spin = QSpinBox()
        self.pages_spin.setRange(1, 20)
        self.pages_spin.setToolTip("每次增量刷新每个来源最多抓取的页数；数值越大越完整，但耗时更长")
        form.addWidget(self.pages_spin)
        form.addWidget(muted_label("抓取间隔(毫秒)"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 3000)
        self.delay_spin.setSingleStep(50)
        self.delay_spin.setToolTip("每次请求之间的等待时间，避免对公开网站造成压力")
        form.addWidget(self.delay_spin)
        self.save_settings_btn = QPushButton("保存刷新设置")
        self.save_settings_btn.clicked.connect(self._save_settings)
        form.addWidget(self.save_settings_btn)
        form.addStretch(1)
        settings_card.body().addLayout(form)
        settings_card.body().addWidget(
            muted_label(
                "增量刷新：抓取各渠道最新公开中标结果（默认每 1 小时一次）；"
                "全量补录：逐页补齐历史中标记录，耗时较长，建议首次使用时执行一次。"
                "仅采集公立医院作为采购人/招标人的中标结果，不保存公告全文和附件。"
            )
        )
        outer.addWidget(settings_card)

        info_card = Card("数据获取方式说明")
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        self.info_label.setObjectName("Muted")
        info_card.body().addWidget(self.info_label)
        info_card.body().addWidget(
            muted_label(
                f"独立数据库文件：{self.ctx.paths.db_file}",
            )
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
        self.pages_spin.setValue(max(1, min(20, int(cfg.incremental_pages or 3))))
        self.delay_spin.setValue(max(0, min(3000, int(cfg.request_delay_ms or 350))))

    def refresh_data(self) -> None:
        self._loading = True
        try:
            self._sources = db.get_source_states(self.ctx.conn)
            self.source_table.setRowCount(len(self._sources))
            for row, item in enumerate(self._sources):
                check_item = QTableWidgetItem()
                check_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                check_item.setCheckState(Qt.Checked if item["enabled"] else Qt.Unchecked)
                check_item.setData(Qt.UserRole, item["code"])
                self.source_table.setItem(row, 0, check_item)
                self.source_table.setItem(row, 1, QTableWidgetItem(item["name"]))
                method = f"湖北省公共资源交易平台公开接口（{item['category']}）"
                self.source_table.setItem(row, 2, QTableWidgetItem(method))
                last_success = format_time(item.get("last_success_at", ""))
                self.source_table.setItem(row, 3, QTableWidgetItem(last_success))
                self.source_table.setItem(row, 4, QTableWidgetItem(str(item.get("last_new_count", 0))))
                if item.get("last_error"):
                    status = f"提示：{item['last_error']}"
                elif item.get("last_success_at"):
                    status = f"正常 · 上次扫描 {item.get('last_scanned_pages', 0)} 页"
                else:
                    status = "尚未刷新"
                status_item = QTableWidgetItem(status)
                status_item.setToolTip(status)
                self.source_table.setItem(row, 5, status_item)
            lines = ["当前内置数据来源（均来自湖北省公共资源交易平台公开信息）："]
            for item in self._sources:
                lines.append(f"· {item['name']}：{item['description']}")
            lines.append("· 获取方式：通过平台公开结果列表接口按页抓取最新公告，解析医院、项目、中标金额与中标企业；不依赖第三方付费接口。")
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
            f"将对「{target}」执行历史全量补录，将逐页抓取公开中标结果，可能需要几分钟。\n确认开始吗？",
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
            max_pages=self.pages_spin.value(),
        )

    def _stop(self) -> None:
        main_window = self.ctx.main_window
        if main_window is not None and hasattr(main_window, "stop_sync"):
            main_window.stop_sync()

    def _save_settings(self) -> None:
        cfg = self.ctx.config
        cfg.auto_refresh_enabled = self.auto_checkbox.isChecked()
        cfg.refresh_interval_minutes = int(self.interval_combo.currentData() or 60)
        cfg.incremental_pages = int(self.pages_spin.value())
        cfg.request_delay_ms = int(self.delay_spin.value())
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
