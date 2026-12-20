"""应用上下文。"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from yixintong.core.config import AppConfig
from yixintong.core.paths import AppPaths


@dataclass
class AppContext:
    paths: AppPaths
    config: AppConfig
    conn: sqlite3.Connection
    main_window: Any = None
    startup_auto_sync: bool = True

    def save_config(self) -> None:
        self.config.save(self.paths.config_file)


__all__ = ["AppContext"]
