"""中标记录同步服务：增量刷新与历史全量补录。"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable

from yixintong.collect.hubei import (
    PARSERS,
    SOURCE_BY_CODE,
    HubeiApiError,
    StopRequested,
    fetch_source_page,
    normalize_notice_url,
)
from yixintong.core.config import AppConfig
from yixintong.core.db import (
    connect,
    ensure_schema,
    now_text,
    update_source_state,
    upsert_winning_bid,
)

log = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]
StopFn = Callable[[], bool]


def _emit(progress: ProgressFn | None, message: str) -> None:
    if progress:
        try:
            progress(message)
        except Exception:  # noqa: BLE001 进度回调异常不影响采集
            pass


def _should_stop(stop_check: StopFn | None) -> bool:
    return bool(stop_check and stop_check())


def _sleep(delay: float, stop_check: StopFn | None) -> None:
    if delay <= 0:
        return
    deadline = time.time() + delay
    while time.time() < deadline:
        if _should_stop(stop_check):
            raise StopRequested()
        time.sleep(min(0.1, max(0.0, deadline - time.time())))


def _sync_source(
    conn,
    source: dict[str, Any],
    *,
    mode: str,
    config: AppConfig,
    progress: ProgressFn | None,
    stop_check: StopFn | None,
    max_pages_override: int | None,
) -> dict[str, Any]:
    code = source["code"]
    parser = PARSERS[code]
    delay = max(0, int(config.request_delay_ms)) / 1000.0
    known_urls = {
        normalize_notice_url(row["source_url"])
        for row in conn.execute(
            "SELECT source_url FROM winning_bid WHERE source_url <> ''"
        ).fetchall()
        if normalize_notice_url(row["source_url"])
    }
    effective_source = dict(source)
    effective_source["_known_urls"] = known_urls
    if mode == "backfill":
        page_size = int(source.get("backfill_page_size", 100))
        keywords: list[str | None] = list(source.get("backfill_keywords") or [])
        if not keywords:
            keywords = [None]
        default_max = int(source.get("backfill_max_pages", 200))
        max_pages = max(1, int(max_pages_override or default_max))
    else:
        page_size = int(source.get("incremental_page_size", 20))
        keywords = list(source.get("incremental_keywords") or [])
        if not keywords:
            keywords = [None]
        default_max = int(source.get("incremental_max_pages", config.incremental_pages))
        max_pages = max(1, int(max_pages_override or default_max))

    pages = 0
    fetched = 0
    matched = 0
    new_bids = 0
    duplicates = 0
    new_hospitals = 0
    new_companies = 0
    errors: list[str] = []

    update_source_state(
        conn,
        code,
        last_attempt_at=now_text(),
        last_error="",
    )
    _emit(progress, f"开始{'全量补录' if mode == 'backfill' else '增量刷新'}：{source['name']}")

    for keyword in keywords:
        if _should_stop(stop_check):
            raise StopRequested()
        page = 1
        while page <= max_pages:
            if _should_stop(stop_check):
                raise StopRequested()
            label = f"{source['short_name']}" + (f"·{keyword}" if keyword else "")
            _emit(progress, f"正在抓取 {label} 第 {page} 页…")
            try:
                rows, meta = fetch_source_page(
                    effective_source, page, page_size, keyword=keyword
                )
            except HubeiApiError as exc:
                errors.append(str(exc))
                log.warning("抓取 %s 第 %s 页失败：%s", code, page, exc)
                break
            pages += 1
            fetched += len(rows)
            new_on_page = 0
            for row in rows:
                try:
                    parsed = parser(row)
                except Exception as exc:  # noqa: BLE001 单条解析异常跳过，不中断整页
                    log.warning("解析 %s 公告失败：%s", code, exc)
                    continue
                if not parsed:
                    continue
                matched += 1
                try:
                    result = upsert_winning_bid(conn, parsed)
                except Exception as exc:  # noqa: BLE001
                    log.warning("写入中标记录失败：%s", exc)
                    continue
                if result.get("duplicate"):
                    duplicates += 1
                    continue
                if result["created"]:
                    new_bids += 1
                    new_on_page += 1
                if result["new_hospital"]:
                    new_hospitals += 1
                new_companies += int(result.get("new_companies") or 0)
            conn.commit()
            page_new = new_on_page
            _emit(
                progress,
                f"{label} 第 {page} 页完成：候选 {len(rows)} 条，医院中标 {page_new} 条新记录",
            )
            has_more = meta.get("has_more") if isinstance(meta, dict) else None
            if has_more is None and isinstance(meta, dict) and meta.get("totalPages"):
                has_more = page < int(meta["totalPages"])
            if has_more is False:
                break
            if has_more is None and len(rows) < page_size:
                break
            if mode != "backfill" and new_on_page == 0 and source.get("stop_when_no_new", True):
                break
            if _should_stop(stop_check):
                raise StopRequested()
            _sleep(delay, stop_check)
            page += 1

    if errors:
        error_text = errors[-1][:300]
        update_source_state(
            conn,
            code,
            last_error=error_text,
            last_new_count=new_bids,
            last_scanned_pages=pages,
        )
    else:
        update_source_state(
            conn,
            code,
            last_success_at=now_text(),
            last_error="",
            last_new_count=new_bids,
            last_scanned_pages=pages,
        )
    return {
        "source_code": code,
        "name": source["name"],
        "pages": pages,
        "fetched": fetched,
        "matched": matched,
        "new_bids": new_bids,
        "duplicates": duplicates,
        "new_hospitals": new_hospitals,
        "new_companies": new_companies,
        "error": errors[-1][:300] if errors else "",
    }


def sync_sources(
    db_file: Path,
    config: AppConfig,
    *,
    source_codes: list[str] | None = None,
    mode: str = "incremental",
    only_enabled: bool = True,
    max_pages: int | None = None,
    progress: ProgressFn | None = None,
    stop_check: StopFn | None = None,
) -> dict[str, Any]:
    """执行一次增量刷新或全量补录。返回汇总结果。"""
    conn = connect(db_file)
    try:
        ensure_schema(conn)
        if source_codes:
            selected = [SOURCE_BY_CODE[code] for code in source_codes if code in SOURCE_BY_CODE]
        else:
            rows = conn.execute(
                "SELECT source_code FROM source_state WHERE enabled = 1 ORDER BY source_code"
            ).fetchall()
            codes = [row["source_code"] for row in rows] if only_enabled else [s["code"] for s in SOURCE_BY_CODE.values()]
            selected = [SOURCE_BY_CODE[code] for code in codes if code in SOURCE_BY_CODE]

        summaries: list[dict[str, Any]] = []
        total_new_bids = 0
        total_duplicates = 0
        total_new_hospitals = 0
        total_new_companies = 0
        total_pages = 0
        try:
            for source in selected:
                summary = _sync_source(
                    conn,
                    source,
                    mode=mode,
                    config=config,
                    progress=progress,
                    stop_check=stop_check,
                    max_pages_override=max_pages,
                )
                summaries.append(summary)
                total_new_bids += summary["new_bids"]
                total_duplicates += int(summary.get("duplicates") or 0)
                total_new_hospitals += summary["new_hospitals"]
                total_new_companies += summary["new_companies"]
                total_pages += summary["pages"]
        except StopRequested:
            _emit(progress, "已停止本次刷新。")
        result = {
            "mode": mode,
            "sources": summaries,
            "new_bids": total_new_bids,
            "duplicates": total_duplicates,
            "new_hospitals": total_new_hospitals,
            "new_companies": total_new_companies,
            "pages": total_pages,
            "errors": [item["error"] for item in summaries if item["error"]],
            "stopped": bool(stop_check and stop_check()),
        }
        _emit(
            progress,
            f"刷新完成：新增中标 {total_new_bids} 条，跳过重复 {total_duplicates} 条，"
            f"新增医院 {total_new_hospitals} 家，新增企业 {total_new_companies} 家，"
            f"共抓取 {total_pages} 页"
            + (f"；有 {len(result['errors'])} 个来源提示错误" if result["errors"] else ""),
        )
        return result
    finally:
        conn.close()


__all__ = ["sync_sources"]
