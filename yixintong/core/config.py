"""医信通配置文件。"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class AppConfig:
    data_root: str = ""
    theme: str = "light"
    auto_refresh_enabled: bool = True
    refresh_interval_minutes: int = 60
    incremental_pages: int = 3
    request_delay_ms: int = 350
    page_size: int = 100
    last_refresh_at: str = ""

    @classmethod
    def load(cls, path: Path) -> "AppConfig":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            log.warning("读取配置失败，使用默认配置：%s", exc)
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid = {f.name for f in fields(cls)}
        data = {key: value for key, value in raw.items() if key in valid}
        cfg = cls(**data)
        try:
            cfg.refresh_interval_minutes = max(5, int(cfg.refresh_interval_minutes))
            cfg.incremental_pages = max(1, min(20, int(cfg.incremental_pages)))
            cfg.request_delay_ms = max(0, min(5000, int(cfg.request_delay_ms)))
            cfg.page_size = max(20, min(200, int(cfg.page_size)))
        except (TypeError, ValueError):
            cfg.refresh_interval_minutes = 60
            cfg.incremental_pages = 3
            cfg.request_delay_ms = 350
            cfg.page_size = 100
        return cfg

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(path)


__all__ = ["AppConfig"]
