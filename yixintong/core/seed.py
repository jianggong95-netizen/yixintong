"""首次运行初始化：把打包内置的种子数据库复制到独立数据目录。"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

from yixintong.core.paths import AppPaths

log = logging.getLogger(__name__)

SEED_FILENAME = "yixintong_seed.db"


def _candidate_paths() -> list[Path]:
    candidates: list[Path] = []
    env_path = os.environ.get("YIXINTONG_SEED_DB", "").strip()
    if env_path:
        candidates.append(Path(env_path).expanduser())
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(Path(meipass) / "bundled" / SEED_FILENAME)
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend(
            [
                exe_dir / "bundled" / SEED_FILENAME,
                exe_dir / "assets" / SEED_FILENAME,
                exe_dir / SEED_FILENAME,
            ]
        )
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "assets" / SEED_FILENAME)
    unique: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path.resolve(strict=False)).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def seed_database_if_needed(paths: AppPaths) -> bool:
    """数据目录中尚无数据库时，从内置种子库恢复一份带初始数据的数据库。"""
    db_file = Path(paths.db_file)
    if db_file.exists() and db_file.stat().st_size > 0:
        return False
    for candidate in _candidate_paths():
        try:
            if not candidate.exists() or candidate.stat().st_size <= 0:
                continue
            db_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = db_file.with_suffix(db_file.suffix + ".seeding")
            shutil.copyfile(candidate, temp_file)
            os.replace(temp_file, db_file)
            for suffix in ("-wal", "-shm"):
                stale = Path(str(db_file) + suffix)
                if stale.exists():
                    stale.unlink()
            log.info("已使用内置数据库初始化：%s -> %s", candidate, db_file)
            return True
        except OSError:
            log.exception("复制内置数据库失败：%s", candidate)
    return False


__all__ = ["SEED_FILENAME", "seed_database_if_needed"]
