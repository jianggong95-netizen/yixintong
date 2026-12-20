"""医信通主窗口：导航、页面切换与自动刷新调度。"""

from __future__ import annotations

import copy
import logging
import threading
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from yixintong.collect.crawler import sync_sources
from yixintong.ui.gzh_dialog import GZH_NAME, GzhDialog
from yixintong.ui.pages.bids import BidsPage
from yixintong.ui.pages.companies import CompaniesPage
from yixintong.ui.pages.dashboard import DashboardPage
from yixintong.ui.pages.hospitals import HospitalsPage
from yixintong.ui.pages.sources import SourcesPage
from yixintong.version import APP_NAME, APP_SUBTITLE, APP_VERSION

log = logging.getLogger(__name__)

_NAV_ITEMS = [
    ("dashboard", "数据总览"),
    ("bids", "中标记录"),
    ("hospitals", "公立医院"),
    ("companies", "中标企业"),
    ("sources", "数据源与刷新"),
]


class SyncWorker(QThread):
    progress = Signal(str)
    done = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        paths,
        config,
        *,
        source_codes: list[str] | None,
        mode: str,
        only_enabled: bool,
        max_pages: int | None,
        stop_event: threading.Event,
    ):
        super().__init__()
        self._paths = paths
        self._config = config
        self._source_codes = source_codes
        self._mode = mode
        self._only_enabled = only_enabled
        self._max_pages = max_pages
        self._stop_event = stop_event

    def run(self) -> None:
        try:
            result = sync_sources(
                self._paths.db_file,
                self._config,
                source_codes=self._source_codes,
                mode=self._mode,
                only_enabled=self._only_enabled,
                max_pages=self._max_pages,
                progress=self.progress.emit,
                stop_check=self._stop_event.is_set,
            )
            self.done.emit(result)
        except Exception as exc:  # noqa: BLE001 线程内异常转为信号给界面提示
            log.exception("后台刷新失败")
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.main_window = self
        self._worker: SyncWorker | None = None
        self._stop_event = threading.Event()
        self._auto_timer = QTimer(self)
        self._auto_timer.timeout.connect(self._auto_tick)
        self._current_page_key = "dashboard"

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} - {APP_SUBTITLE}")
        self.resize(1380, 880)
        self.setMinimumSize(1180, 740)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 顶部品牌栏
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(58)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(18, 0, 16, 0)
        top_layout.setSpacing(12)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand_title = QLabel(APP_NAME)
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel(APP_SUBTITLE)
        brand_sub.setObjectName("BrandSub")
        brand_box.addWidget(brand_title)
        brand_box.addWidget(brand_sub)
        top_layout.addLayout(brand_box)
        top_layout.addStretch(1)
        self.global_search = QLineEdit()
        self.global_search.setObjectName("GlobalSearch")
        self.global_search.setPlaceholderText("搜索医院 / 中标企业 / 项目名称")
        self.global_search.setFixedWidth(320)
        self.global_search.returnPressed.connect(self._on_global_search)
        top_layout.addWidget(self.global_search)
        self.top_status_label = QLabel("就绪")
        self.top_status_label.setObjectName("BrandSub")
        top_layout.addWidget(self.top_status_label)
        self.refresh_btn = QPushButton("立即刷新")
        self.refresh_btn.setObjectName("TopIconButton")
        self.refresh_btn.clicked.connect(lambda: self.start_sync(mode="incremental"))
        top_layout.addWidget(self.refresh_btn)
        root_layout.addWidget(top_bar)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        root_layout.addWidget(body, 1)

        nav_panel = QWidget()
        nav_panel.setObjectName("NavPanel")
        nav_panel.setFixedWidth(190)
        nav_layout = QVBoxLayout(nav_panel)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(0)

        self.nav = QListWidget()
        self.nav.setObjectName("NavList")
        self.nav.setFont(QFont("Microsoft YaHei UI", 10))
        for key, label in _NAV_ITEMS:
            self.nav.addItem(label)
        nav_layout.addWidget(self.nav, 1)

        thanks_panel = QFrame()
        thanks_panel.setObjectName("ThanksPanel")
        thanks_layout = QVBoxLayout(thanks_panel)
        thanks_layout.setContentsMargins(14, 12, 14, 14)
        thanks_layout.setSpacing(4)
        thanks_title = QLabel("关注公众号")
        thanks_title.setObjectName("ThanksTitle")
        thanks_layout.addWidget(thanks_title)
        thanks_author = QLabel(GZH_NAME)
        thanks_author.setObjectName("ThanksAuthor")
        thanks_author.setWordWrap(True)
        thanks_layout.addWidget(thanks_author)
        thanks_tip = QLabel("微信扫码关注，获取更新与使用技巧")
        thanks_tip.setObjectName("ThanksTip")
        thanks_tip.setWordWrap(True)
        thanks_layout.addWidget(thanks_tip)
        self.gzh_btn = QPushButton("查看公众号二维码")
        self.gzh_btn.setObjectName("ThanksButton")
        self.gzh_btn.clicked.connect(self._show_gzh)
        thanks_layout.addWidget(self.gzh_btn)
        nav_layout.addWidget(thanks_panel)

        body_layout.addWidget(nav_panel)

        self.stack = QStackedWidget()
        body_layout.addWidget(self.stack, 1)
        self.pages: dict[str, QWidget] = {}
        self.page_keys: list[str] = []
        for key, _label in _NAV_ITEMS:
            if key == "dashboard":
                page = DashboardPage(ctx)
            elif key == "bids":
                page = BidsPage(ctx)
            elif key == "hospitals":
                page = HospitalsPage(ctx)
            elif key == "companies":
                page = CompaniesPage(ctx)
            else:
                page = SourcesPage(ctx)
            self.pages[key] = page
            self.page_keys.append(key)
            self.stack.addWidget(page)

        self.nav.currentRowChanged.connect(self._on_nav_changed)
        self.nav.setCurrentRow(0)
        self.refresh_all_pages()

        self.reload_schedule()
        if getattr(ctx, "startup_auto_sync", True):
            QTimer.singleShot(1800, self._startup_auto_sync)

    # ------------------------------------------------------------------
    # 页面切换与刷新
    # ------------------------------------------------------------------
    def _on_nav_changed(self, row: int) -> None:
        if row < 0 or row >= len(self.page_keys):
            return
        key = self.page_keys[row]
        self._current_page_key = key
        self.stack.setCurrentIndex(row)
        page = self.pages.get(key)
        if page is not None and hasattr(page, "refresh_data"):
            try:
                page.refresh_data()
            except Exception:  # noqa: BLE001
                log.exception("刷新页面 %s 失败", key)

    def refresh_all_pages(self) -> None:
        for page in self.pages.values():
            if hasattr(page, "refresh_data"):
                try:
                    page.refresh_data()
                except Exception:  # noqa: BLE001
                    log.exception("刷新页面数据失败")

    def _show_gzh(self) -> None:
        GzhDialog(self).exec()

    def _on_global_search(self) -> None:
        text = self.global_search.text().strip()
        if not text:
            return
        self.show_bids_keyword(text)

    def _goto(self, key: str) -> None:
        if key in self.page_keys:
            self.nav.setCurrentRow(self.page_keys.index(key))

    def show_bids_for_hospital(self, name: str) -> None:
        self._goto("bids")
        page = self.pages.get("bids")
        if page is not None:
            page.set_filter(hospital=name)

    def show_bids_for_company(self, name: str) -> None:
        self._goto("bids")
        page = self.pages.get("bids")
        if page is not None:
            page.set_filter(company=name)

    def show_bids_keyword(self, keyword: str) -> None:
        self._goto("bids")
        page = self.pages.get("bids")
        if page is not None:
            page.set_filter(keyword=keyword)

    # ------------------------------------------------------------------
    # 同步任务
    # ------------------------------------------------------------------
    def start_sync(
        self,
        *,
        mode: str = "incremental",
        source_codes: list[str] | None = None,
        only_enabled: bool = True,
        max_pages: int | None = None,
    ) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self.top_status_label.setText("正在刷新中，请稍候…")
            return False
        self._stop_event = threading.Event()
        config_copy = copy.deepcopy(self.ctx.config)
        self._worker = SyncWorker(
            self.ctx.paths,
            config_copy,
            source_codes=source_codes,
            mode=mode,
            only_enabled=only_enabled,
            max_pages=max_pages,
            stop_event=self._stop_event,
        )
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.done.connect(self._on_sync_done)
        self._worker.failed.connect(self._on_sync_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self.refresh_btn.setEnabled(False)
        sources_page = self.pages.get("sources")
        if sources_page is not None:
            sources_page.set_running(True)
        label = "全量补录" if mode == "backfill" else "增量刷新"
        self.top_status_label.setText(f"正在{label}…")
        self._worker.start()
        return True

    def stop_sync(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._stop_event.set()
            self.top_status_label.setText("正在停止刷新…")

    def _on_worker_progress(self, message: str) -> None:
        self.top_status_label.setText(message[:80])
        sources_page = self.pages.get("sources")
        if sources_page is not None:
            sources_page.on_progress(message)

    def _on_sync_done(self, result: dict) -> None:
        self.ctx.config.last_refresh_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self.ctx.save_config()
        except Exception:  # noqa: BLE001
            log.exception("保存刷新时间失败")
        summary = (
            f"刷新完成：新增中标 {result.get('new_bids', 0)} 条"
            f" · 新增医院 {result.get('new_hospitals', 0)} 家"
            f" · 新增企业 {result.get('new_companies', 0)} 家"
        )
        if result.get("errors"):
            summary += f" · {len(result['errors'])} 个来源有提示"
        self.top_status_label.setText(summary)
        self.refresh_all_pages()

    def _on_sync_failed(self, message: str) -> None:
        self.top_status_label.setText(f"刷新失败：{message[:100]}")
        sources_page = self.pages.get("sources")
        if sources_page is not None:
            sources_page.on_progress(f"刷新失败：{message[:200]}")
        self.refresh_all_pages()

    def _on_worker_finished(self) -> None:
        self.refresh_btn.setEnabled(True)
        sources_page = self.pages.get("sources")
        if sources_page is not None:
            sources_page.set_running(False)
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

    # ------------------------------------------------------------------
    # 定时自动刷新
    # ------------------------------------------------------------------
    def reload_schedule(self) -> None:
        cfg = self.ctx.config
        interval_ms = max(1, int(cfg.refresh_interval_minutes or 60)) * 60 * 1000
        self._auto_timer.setInterval(interval_ms)
        if cfg.auto_refresh_enabled and not self._auto_timer.isActive():
            self._auto_timer.start()
        elif not cfg.auto_refresh_enabled and self._auto_timer.isActive():
            self._auto_timer.stop()

    def _startup_auto_sync(self) -> None:
        if not self.ctx.config.auto_refresh_enabled:
            return
        if self._needs_refresh():
            self.start_sync(mode="incremental")

    def _needs_refresh(self) -> bool:
        last = (self.ctx.config.last_refresh_at or "").strip()
        if not last:
            return True
        try:
            last_dt = datetime.strptime(last[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return True
        return datetime.now() - last_dt >= timedelta(
            minutes=max(1, int(self.ctx.config.refresh_interval_minutes or 60))
        )

    def _auto_tick(self) -> None:
        if not self.ctx.config.auto_refresh_enabled:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        if self._needs_refresh():
            self.start_sync(mode="incremental")

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None and self._worker.isRunning():
            self._stop_event.set()
            if not self._worker.wait(6000):
                log.warning("后台刷新未在超时内结束，强制终止线程")
                self._worker.terminate()
                self._worker.wait(1500)
        super().closeEvent(event)


__all__ = ["MainWindow", "SyncWorker"]
