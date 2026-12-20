"""医信通数据目录与文件路径。

与医标通完全独立：默认使用 ``%APPDATA%/YiXinTongData``，数据库文件为
``database/yixintong.db``。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from yixintong.version import APP_DIR_NAME, DB_FILENAME


@dataclass(frozen=True)
class AppPaths:
    root: Path
    database_dir: Path
    db_file: Path
    config_file: Path
    logs_dir: Path
    backups_dir: Path
    migrations_dir: Path

    def ensure(self) -> "AppPaths":
        for directory in (
            self.root,
            self.database_dir,
            self.logs_dir,
            self.backups_dir,
            self.migrations_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        return self


def default_root() -> Path:
    env = os.environ.get("YIXINTONG_DATA_DIR", "").strip()
    if env:
        return Path(env).expanduser()
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_DIR_NAME
    return Path.home() / APP_DIR_NAME


def resolve_paths(data_dir: str | Path | None = None) -> AppPaths:
    root = Path(data_dir).expanduser() if data_dir else default_root()
    database_dir = root / "database"
    paths = AppPaths(
        root=root,
        database_dir=database_dir,
        db_file=database_dir / DB_FILENAME,
        config_file=root / "config.json",
        logs_dir=root / "logs",
        backups_dir=root / "backups",
        migrations_dir=database_dir / "migrations",
    )
    return paths.ensure()


__all__ = ["AppPaths", "default_root", "resolve_paths"]
