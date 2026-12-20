"""医信通启动入口。"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from yixintong.core.config import AppConfig
from yixintong.core.db import connect, ensure_schema
from yixintong.core.logging_setup import setup_logging
from yixintong.core.paths import resolve_paths
from yixintong.core.seed import seed_database_if_needed
from yixintong.ui.context import AppContext
from yixintong.ui.theme import build_stylesheet
from yixintong.version import APP_NAME, APP_SUBTITLE, APP_VERSION

log = logging.getLogger(__name__)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="yixintong", description="医信通 - 湖北公立医院中标记录数据库")
    parser.add_argument("--data-dir", default="", help="指定数据目录（覆盖默认 AppData 路径）")
    parser.add_argument("--log-level", default="INFO", help="日志级别，默认 INFO")
    parser.add_argument("--selftest", action="store_true", help="仅初始化数据库并退出")
    parser.add_argument("--selftest-ui", action="store_true", help="启动完整界面后自动退出")
    return parser.parse_args(argv)


def _app_icon() -> QIcon:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for name in ("yixintong.ico", "medbid.ico"):
        ico = base / "assets" / name
        if ico.exists():
            return QIcon(str(ico))
    return QIcon()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    paths = resolve_paths(args.data_dir or None)
    setup_logging(paths.logs_dir, getattr(logging, args.log_level.upper(), logging.INFO))
    log.info("%s v%s 启动，数据目录：%s", APP_NAME, APP_VERSION, paths.root)

    config = AppConfig.load(paths.config_file)
    if not config.data_root:
        config.data_root = str(paths.root)
    seed_database_if_needed(paths)
    conn = connect(paths.db_file)
    try:
        ensure_schema(conn)
    except Exception:  # noqa: BLE001 启动期数据库异常必须显式暴露
        log.exception("数据库初始化失败")
        conn.close()
        raise

    if args.selftest:
        print(f"{APP_NAME} v{APP_VERSION} 自检通过，数据库：{paths.db_file}")
        conn.close()
        return 0

    app = QApplication(sys.argv[:1])
    app.setApplicationName("YiXinTong")
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("YiXinTong")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setAttribute(Qt.AA_DontShowIconsInMenus, False)
    app.setWindowIcon(_app_icon())
    app.setProperty("yixintong_theme", config.theme)
    app.setStyleSheet(build_stylesheet(config.theme))

    ctx = AppContext(
        paths=paths,
        config=config,
        conn=conn,
        startup_auto_sync=not args.selftest_ui,
    )
    from yixintong.ui.main_window import MainWindow

    window = MainWindow(ctx)
    window.show()
    if args.selftest_ui:
        QTimer.singleShot(1500, app.quit)
    code = app.exec()
    conn.close()
    log.info("应用退出，代码 %s", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
