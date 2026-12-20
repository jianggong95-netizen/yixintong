"""医信通 SQLite 数据库：结构初始化与查询/写入方法。"""

from __future__ import annotations

import csv
import hashlib
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from yixintong.collect.hubei import SOURCE_BY_CODE, SOURCES

SCHEMA_VERSION = 3
FOLLOW_STATUSES = ("未跟进", "跟进中", "无效", "不愿接触", "跟进良好", "特别优秀")
DEFAULT_FOLLOW_STATUS = "未跟进"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL,
    note       TEXT
);

CREATE TABLE IF NOT EXISTS hospital (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    city            TEXT NOT NULL DEFAULT '',
    district        TEXT NOT NULL DEFAULT '',
    address         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS company (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    address         TEXT NOT NULL DEFAULT '',
    credit_code     TEXT NOT NULL DEFAULT '',
    follow_status   TEXT NOT NULL DEFAULT '未跟进',
    remark          TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS winning_bid (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    source_code           TEXT NOT NULL,
    source_notice_id      TEXT NOT NULL,
    source_name           TEXT NOT NULL DEFAULT '',
    source_url            TEXT NOT NULL DEFAULT '',
    announcement_title    TEXT NOT NULL DEFAULT '',
    project_name          TEXT NOT NULL DEFAULT '',
    project_code          TEXT NOT NULL DEFAULT '',
    publish_date          TEXT NOT NULL DEFAULT '',
    winning_amount_text   TEXT NOT NULL DEFAULT '',
    winning_amount_yuan   REAL,
    hospital_id           INTEGER NOT NULL REFERENCES hospital(id),
    hospital_name         TEXT NOT NULL,
    city                  TEXT NOT NULL DEFAULT '',
    district              TEXT NOT NULL DEFAULT '',
    dedupe_key            TEXT NOT NULL DEFAULT '',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL,
    UNIQUE(source_code, source_notice_id)
);

CREATE TABLE IF NOT EXISTS winning_bid_company (
    bid_id           INTEGER NOT NULL REFERENCES winning_bid(id) ON DELETE CASCADE,
    company_id       INTEGER NOT NULL REFERENCES company(id),
    company_name     TEXT NOT NULL,
    company_address  TEXT NOT NULL DEFAULT '',
    credit_code      TEXT NOT NULL DEFAULT '',
    is_primary       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bid_id, company_id)
);

CREATE TABLE IF NOT EXISTS source_state (
    source_code         TEXT PRIMARY KEY,
    enabled             INTEGER NOT NULL DEFAULT 1,
    last_attempt_at     TEXT NOT NULL DEFAULT '',
    last_success_at     TEXT NOT NULL DEFAULT '',
    last_error          TEXT NOT NULL DEFAULT '',
    last_new_count      INTEGER NOT NULL DEFAULT 0,
    last_scanned_pages  INTEGER NOT NULL DEFAULT 0,
    updated_at          TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_bid_hospital ON winning_bid(hospital_id);
CREATE INDEX IF NOT EXISTS idx_bid_publish_date ON winning_bid(publish_date);
CREATE INDEX IF NOT EXISTS idx_bid_amount ON winning_bid(winning_amount_yuan);
CREATE INDEX IF NOT EXISTS idx_bid_city ON winning_bid(city);
CREATE INDEX IF NOT EXISTS idx_bidc_company ON winning_bid_company(company_id);
CREATE INDEX IF NOT EXISTS idx_hospital_city ON hospital(city);
"""


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(db_file: Path) -> sqlite3.Connection:
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    except sqlite3.Error:
        pass
    return conn


def ensure_schema(conn: sqlite3.Connection) -> int:
    conn.executescript(SCHEMA_SQL)
    applied = {
        int(row["version"])
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    if 1 not in applied:
        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at, note) VALUES (?, ?, ?)",
            (1, now_text(), "初始化医院、中标记录、中标企业与数据源状态表"),
        )
    columns = {
        str(row["name"]) for row in conn.execute("PRAGMA table_info(company)").fetchall()
    }
    if "follow_status" not in columns:
        conn.execute(
            "ALTER TABLE company ADD COLUMN follow_status TEXT NOT NULL DEFAULT '未跟进'"
        )
    if "remark" not in columns:
        conn.execute("ALTER TABLE company ADD COLUMN remark TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_company_follow_status ON company(follow_status)"
    )
    if 2 not in applied:
        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at, note) VALUES (?, ?, ?)",
            (2, now_text(), "中标企业增加跟进分类与备注字段"),
        )
    bid_columns = {
        str(row["name"]) for row in conn.execute("PRAGMA table_info(winning_bid)").fetchall()
    }
    if "dedupe_key" not in bid_columns:
        conn.execute(
            "ALTER TABLE winning_bid ADD COLUMN dedupe_key TEXT NOT NULL DEFAULT ''"
        )
    # 为历史中标记录补齐跨来源去重指纹
    pending = conn.execute(
        "SELECT id, hospital_name, project_name, project_code, winning_amount_yuan "
        "FROM winning_bid WHERE dedupe_key IS NULL OR dedupe_key = ''"
    ).fetchall()
    for row in pending:
        suppliers = [
            {"name": item["company_name"]}
            for item in conn.execute(
                "SELECT company_name FROM winning_bid_company WHERE bid_id = ?",
                (row["id"],),
            ).fetchall()
        ]
        key = compute_dedupe_key(
            {
                "hospital_name": row["hospital_name"],
                "project_name": row["project_name"],
                "project_code": row["project_code"],
                "winning_amount_yuan": row["winning_amount_yuan"],
                "suppliers": suppliers,
            }
        )
        conn.execute("UPDATE winning_bid SET dedupe_key = ? WHERE id = ?", (key, row["id"]))
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bid_dedupe_key ON winning_bid(dedupe_key)"
    )
    if 3 not in applied:
        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at, note) VALUES (?, ?, ?)",
            (3, now_text(), "中标记录增加跨来源去重指纹，避免多来源重复收录"),
        )
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
    ensure_source_rows(conn)
    return SCHEMA_VERSION


def ensure_source_rows(conn: sqlite3.Connection) -> None:
    stamp = now_text()
    for source in SOURCES:
        conn.execute(
            "INSERT OR IGNORE INTO source_state(source_code, enabled, updated_at) "
            "VALUES (?, ?, ?)",
            (source["code"], 1 if source.get("default_enabled", True) else 0, stamp),
        )
    conn.commit()


def normalize_name(name: str) -> str:
    text = re.sub(r"\s+", "", str(name or ""))
    return text.replace("（", "(").replace("）", ")").replace("：", ":")


def _dedupe_text(value: Any) -> str:
    text = str(value or "").lower()
    text = re.sub(r"\s+", "", text)
    return re.sub(r"[（）()\[\]【】《》〈〉「」『』,，.。;；:：\-—_/\\|·、\"'“”‘’]", "", text)


def compute_dedupe_key(parsed: dict[str, Any]) -> str:
    """生成跨来源去重指纹：医院 + 项目 + 中标企业 + 金额。

    同一中标结果可能同时在政府采购网、公共资源交易平台、合同公告等渠道出现；
    这些字段归一化后一致即视为同一条中标信息，避免重复入库。
    """
    hospital = _dedupe_text(parsed.get("hospital_name"))
    project = _dedupe_text(parsed.get("project_name"))
    code = _dedupe_text(parsed.get("project_code"))
    suppliers = sorted(
        {
            _dedupe_text(item.get("name"))
            for item in (parsed.get("suppliers") or [])
            if _dedupe_text(item.get("name"))
        }
    )
    amount = parsed.get("winning_amount_yuan")
    amount_text = f"{round(float(amount), 2):.2f}" if amount is not None else ""
    identity = "|".join(
        [hospital, project or code, ",".join(suppliers), amount_text]
    )
    return hashlib.sha1(identity.encode("utf-8")).hexdigest()


def _like(value: str) -> str:
    escaped = str(value or "").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def upsert_hospital(
    conn: sqlite3.Connection,
    name: str,
    *,
    city: str = "",
    district: str = "",
    address: str = "",
) -> tuple[int, bool]:
    clean_name = re.sub(r"\s+", " ", str(name or "")).strip()
    key = normalize_name(clean_name)
    if not key:
        raise ValueError("医院名称不能为空")
    row = conn.execute(
        "SELECT id, city, district, address FROM hospital WHERE normalized_name = ?",
        (key,),
    ).fetchone()
    stamp = now_text()
    if row:
        new_city = city or row["city"]
        new_district = district or row["district"]
        new_address = address or row["address"]
        if (
            new_city != row["city"]
            or new_district != row["district"]
            or new_address != row["address"]
        ):
            conn.execute(
                "UPDATE hospital SET city = ?, district = ?, address = ?, updated_at = ? WHERE id = ?",
                (new_city, new_district, new_address, stamp, row["id"]),
            )
        return int(row["id"]), False
    cursor = conn.execute(
        "INSERT INTO hospital(name, normalized_name, city, district, address, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (clean_name, key, city or "", district or "", address or "", stamp, stamp),
    )
    return int(cursor.lastrowid), True


def upsert_company(
    conn: sqlite3.Connection,
    name: str,
    *,
    address: str = "",
    credit_code: str = "",
) -> tuple[int, bool]:
    clean_name = re.sub(r"\s+", " ", str(name or "")).strip()
    key = normalize_name(clean_name)
    if not key:
        raise ValueError("企业名称不能为空")
    row = conn.execute(
        "SELECT id, address, credit_code FROM company WHERE normalized_name = ?",
        (key,),
    ).fetchone()
    stamp = now_text()
    if row:
        new_address = address or row["address"]
        new_code = credit_code or row["credit_code"]
        if new_address != row["address"] or new_code != row["credit_code"]:
            conn.execute(
                "UPDATE company SET address = ?, credit_code = ?, updated_at = ? WHERE id = ?",
                (new_address, new_code, stamp, row["id"]),
            )
        return int(row["id"]), False
    cursor = conn.execute(
        "INSERT INTO company(name, normalized_name, address, credit_code, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (clean_name, key, address or "", credit_code or "", stamp, stamp),
    )
    return int(cursor.lastrowid), True


def upsert_winning_bid(conn: sqlite3.Connection, parsed: dict[str, Any]) -> dict[str, Any]:
    """写入一条中标记录及其医院/企业关联，返回统计信息。"""
    source = SOURCE_BY_CODE.get(parsed["source_code"], {})
    stamp = now_text()
    dedupe_key = parsed.get("dedupe_key") or compute_dedupe_key(parsed)
    existing_same = conn.execute(
        "SELECT id, hospital_id FROM winning_bid WHERE source_code = ? AND source_notice_id = ?",
        (parsed["source_code"], parsed["source_notice_id"]),
    ).fetchone()
    if not existing_same and dedupe_key:
        duplicate = conn.execute(
            "SELECT id FROM winning_bid WHERE dedupe_key = ? AND dedupe_key != '' "
            "AND NOT (source_code = ? AND source_notice_id = ?) LIMIT 1",
            (dedupe_key, parsed["source_code"], parsed["source_notice_id"]),
        ).fetchone()
        if duplicate:
            return {
                "bid_id": int(duplicate["id"]),
                "created": False,
                "duplicate": True,
                "new_hospital": False,
                "old_hospital_id": None,
                "new_companies": 0,
            }
    hospital_id, new_hospital = upsert_hospital(
        conn,
        parsed["hospital_name"],
        city=parsed.get("city", ""),
        district=parsed.get("district", ""),
        address=parsed.get("hospital_address", ""),
    )
    existing = existing_same
    if existing:
        bid_id = int(existing["id"])
        old_hospital_id = int(existing["hospital_id"])
        conn.execute(
            "UPDATE winning_bid SET source_name=?, source_url=?, announcement_title=?, "
            "project_name=?, project_code=?, publish_date=?, winning_amount_text=?, "
            "winning_amount_yuan=?, hospital_id=?, hospital_name=?, city=?, district=?, "
            "dedupe_key=?, updated_at=? WHERE id=?",
            (
                source.get("name", ""),
                parsed.get("source_url", ""),
                parsed.get("announcement_title", ""),
                parsed.get("project_name", ""),
                parsed.get("project_code", ""),
                parsed.get("publish_date", ""),
                parsed.get("winning_amount_text", ""),
                parsed.get("winning_amount_yuan"),
                hospital_id,
                parsed["hospital_name"],
                parsed.get("city", ""),
                parsed.get("district", ""),
                dedupe_key,
                stamp,
                bid_id,
            ),
        )
        conn.execute("DELETE FROM winning_bid_company WHERE bid_id = ?", (bid_id,))
        created = False
    else:
        cursor = conn.execute(
            "INSERT INTO winning_bid(source_code, source_notice_id, source_name, source_url, "
            "announcement_title, project_name, project_code, publish_date, winning_amount_text, "
            "winning_amount_yuan, hospital_id, hospital_name, city, district, dedupe_key, "
            "created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                parsed["source_code"],
                parsed["source_notice_id"],
                source.get("name", ""),
                parsed.get("source_url", ""),
                parsed.get("announcement_title", ""),
                parsed.get("project_name", ""),
                parsed.get("project_code", ""),
                parsed.get("publish_date", ""),
                parsed.get("winning_amount_text", ""),
                parsed.get("winning_amount_yuan"),
                hospital_id,
                parsed["hospital_name"],
                parsed.get("city", ""),
                parsed.get("district", ""),
                dedupe_key,
                stamp,
                stamp,
            ),
        )
        bid_id = int(cursor.lastrowid)
        created = True

    new_companies = 0
    for index, supplier in enumerate(parsed.get("suppliers") or []):
        name = str(supplier.get("name") or "").strip()
        if not name:
            continue
        company_id, company_created = upsert_company(
            conn,
            name,
            address=str(supplier.get("address") or ""),
            credit_code=str(supplier.get("credit_code") or ""),
        )
        if company_created and not existing:
            new_companies += 1
        conn.execute(
            "INSERT OR IGNORE INTO winning_bid_company(bid_id, company_id, company_name, "
            "company_address, credit_code, is_primary) VALUES (?, ?, ?, ?, ?, ?)",
            (
                bid_id,
                company_id,
                name,
                str(supplier.get("address") or ""),
                str(supplier.get("credit_code") or ""),
                1 if index == 0 else 0,
            ),
        )
    return {
        "bid_id": bid_id,
        "created": created,
        "duplicate": False,
        "new_hospital": new_hospital,
        "old_hospital_id": int(existing["hospital_id"]) if existing else None,
        "new_companies": new_companies,
    }


def get_source_states(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    ensure_source_rows(conn)
    rows = {
        row["source_code"]: row
        for row in conn.execute("SELECT * FROM source_state").fetchall()
    }
    result: list[dict[str, Any]] = []
    for source in SOURCES:
        state = rows.get(source["code"])
        item = dict(source)
        item.update(
            {
                "enabled": bool(state["enabled"]) if state else bool(source.get("default_enabled", True)),
                "last_attempt_at": state["last_attempt_at"] if state else "",
                "last_success_at": state["last_success_at"] if state else "",
                "last_error": state["last_error"] if state else "",
                "last_new_count": int(state["last_new_count"]) if state else 0,
                "last_scanned_pages": int(state["last_scanned_pages"]) if state else 0,
                "updated_at": state["updated_at"] if state else "",
            }
        )
        result.append(item)
    return result


def set_source_enabled(conn: sqlite3.Connection, source_code: str, enabled: bool) -> None:
    ensure_source_rows(conn)
    conn.execute(
        "UPDATE source_state SET enabled = ?, updated_at = ? WHERE source_code = ?",
        (1 if enabled else 0, now_text(), source_code),
    )
    conn.commit()


def update_source_state(conn: sqlite3.Connection, source_code: str, **fields: Any) -> None:
    allowed = {
        "last_attempt_at",
        "last_success_at",
        "last_error",
        "last_new_count",
        "last_scanned_pages",
        "enabled",
    }
    values = {key: value for key, value in fields.items() if key in allowed}
    if not values:
        return
    values["updated_at"] = now_text()
    assignments = ", ".join(f"{key} = ?" for key in values)
    params = list(values.values()) + [source_code]
    conn.execute(f"UPDATE source_state SET {assignments} WHERE source_code = ?", params)
    conn.commit()


def _bid_filters(
    *,
    keyword: str = "",
    hospital: str = "",
    company: str = "",
    date_from: str = "",
    date_to: str = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    city: str = "",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if keyword and keyword.strip():
        like = _like(keyword)
        clauses.append(
            "(b.project_name LIKE ? ESCAPE '\\' OR b.announcement_title LIKE ? ESCAPE '\\' "
            "OR b.project_code LIKE ? ESCAPE '\\' OR h.name LIKE ? ESCAPE '\\' "
            "OR EXISTS (SELECT 1 FROM winning_bid_company wbc2 JOIN company c2 ON c2.id = wbc2.company_id "
            "WHERE wbc2.bid_id = b.id AND c2.name LIKE ? ESCAPE '\\'))"
        )
        params.extend([like] * 5)
    if hospital and hospital.strip():
        clauses.append("h.name LIKE ? ESCAPE '\\'")
        params.append(_like(hospital))
    if company and company.strip():
        clauses.append(
            "EXISTS (SELECT 1 FROM winning_bid_company wbc JOIN company c ON c.id = wbc.company_id "
            "WHERE wbc.bid_id = b.id AND c.name LIKE ? ESCAPE '\\')"
        )
        params.append(_like(company))
    if city and city.strip():
        clauses.append("(b.city LIKE ? ESCAPE '\\' OR b.district LIKE ? ESCAPE '\\')")
        params.extend([_like(city), _like(city)])
    if date_from and date_from.strip():
        clauses.append("b.publish_date >= ?")
        params.append(date_from.strip())
    if date_to and date_to.strip():
        clauses.append("b.publish_date <= ?")
        params.append(date_to.strip())
    if min_amount is not None:
        clauses.append("b.winning_amount_yuan IS NOT NULL AND b.winning_amount_yuan >= ?")
        params.append(float(min_amount))
    if max_amount is not None:
        clauses.append("b.winning_amount_yuan IS NOT NULL AND b.winning_amount_yuan <= ?")
        params.append(float(max_amount))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


_ORDER_BY = {
    "date_desc": "b.publish_date DESC, b.id DESC",
    "date_asc": "b.publish_date ASC, b.id ASC",
    "amount_desc": "CASE WHEN b.winning_amount_yuan IS NULL THEN 1 ELSE 0 END, b.winning_amount_yuan DESC, b.publish_date DESC",
    "amount_asc": "CASE WHEN b.winning_amount_yuan IS NULL THEN 1 ELSE 0 END, b.winning_amount_yuan ASC, b.publish_date DESC",
    "hospital": "h.name ASC, b.publish_date DESC",
}


def search_bids(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    hospital: str = "",
    company: str = "",
    date_from: str = "",
    date_to: str = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    city: str = "",
    order: str = "date_desc",
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    where, params = _bid_filters(
        keyword=keyword,
        hospital=hospital,
        company=company,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        city=city,
    )
    order_sql = _ORDER_BY.get(order, _ORDER_BY["date_desc"])
    sql = f"""
        SELECT b.*, h.name AS hospital_display, h.city AS hospital_city,
               h.district AS hospital_district, h.address AS hospital_address,
               (SELECT GROUP_CONCAT(c.name, '、') FROM winning_bid_company wbc
                JOIN company c ON c.id = wbc.company_id
                WHERE wbc.bid_id = b.id
                ORDER BY wbc.is_primary DESC, c.id) AS company_names
        FROM winning_bid b
        JOIN hospital h ON h.id = b.hospital_id
        {where}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
    """
    rows = conn.execute(sql, [*params, int(limit), int(offset)]).fetchall()
    return [dict(row) for row in rows]


def count_bids(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    hospital: str = "",
    company: str = "",
    date_from: str = "",
    date_to: str = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    city: str = "",
) -> int:
    where, params = _bid_filters(
        keyword=keyword,
        hospital=hospital,
        company=company,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        city=city,
    )
    row = conn.execute(
        f"SELECT COUNT(*) AS cnt FROM winning_bid b JOIN hospital h ON h.id = b.hospital_id {where}",
        params,
    ).fetchone()
    return int(row["cnt"] if row else 0)


def _hospital_filters(
    *,
    keyword: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if keyword and keyword.strip():
        clauses.append(
            "(h.name LIKE ? ESCAPE '\\' OR h.address LIKE ? ESCAPE '\\' "
            "OR h.city LIKE ? ESCAPE '\\' OR h.district LIKE ? ESCAPE '\\')"
        )
        params.extend([_like(keyword)] * 4)
    # 当前数据库只收录湖北省公立医院；省份筛选用于界面层级过滤
    if province and province.strip() and province.strip() != "湖北省":
        clauses.append("1 = 0")
    if city and city.strip():
        clauses.append("h.city = ?")
        params.append(city.strip())
    if district and district.strip():
        clauses.append("h.district = ?")
        params.append(district.strip())
    if not clauses:
        return "", params
    return "WHERE " + " AND ".join(clauses), params


def list_hospitals(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    where, params = _hospital_filters(
        keyword=keyword, province=province, city=city, district=district
    )
    sql = f"""
        SELECT h.*, COUNT(b.id) AS bid_count,
               COALESCE(SUM(b.winning_amount_yuan), 0) AS total_amount_yuan,
               MAX(b.publish_date) AS latest_date
        FROM hospital h
        LEFT JOIN winning_bid b ON b.hospital_id = h.id
        {where}
        GROUP BY h.id
        ORDER BY bid_count DESC, h.name ASC
        LIMIT ? OFFSET ?
    """
    return [dict(r) for r in conn.execute(sql, [*params, limit, offset]).fetchall()]


def count_hospitals(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
) -> int:
    where, params = _hospital_filters(
        keyword=keyword, province=province, city=city, district=district
    )
    row = conn.execute(f"SELECT COUNT(*) AS cnt FROM hospital h {where}", params).fetchone()
    return int(row["cnt"] if row else 0)


def get_hospital_region_options(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    province: str = "",
) -> dict[str, Any]:
    """返回医院库中可用的省/市/区县选项，用于级联筛选。"""
    clauses: list[str] = []
    params: list[Any] = []
    if keyword and keyword.strip():
        clauses.append(
            "(h.name LIKE ? ESCAPE '\\' OR h.address LIKE ? ESCAPE '\\' "
            "OR h.city LIKE ? ESCAPE '\\' OR h.district LIKE ? ESCAPE '\\')"
        )
        params.extend([_like(keyword)] * 4)
    if province and province.strip() and province.strip() != "湖北省":
        clauses.append("1 = 0")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = conn.execute(
        f"""
        SELECT DISTINCT h.city AS city, h.district AS district
        FROM hospital h
        {where}
        ORDER BY h.city ASC, h.district ASC
        """,
        params,
    ).fetchall()
    districts_by_city: dict[str, list[str]] = {}
    all_districts: list[str] = []
    cities: list[str] = []
    for row in rows:
        city = (row["city"] or "").strip()
        district = (row["district"] or "").strip()
        if city and city not in districts_by_city:
            districts_by_city[city] = []
            cities.append(city)
        if district:
            if city and district not in districts_by_city[city]:
                districts_by_city[city].append(district)
            if district not in all_districts:
                all_districts.append(district)
    return {
        "provinces": ["湖北省"],
        "cities": sorted(cities),
        "districts_by_city": districts_by_city,
        "all_districts": sorted(all_districts),
    }


def _company_filters(
    *,
    keyword: str = "",
    follow_status: str = "",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if keyword and keyword.strip():
        clauses.append(
            "(c.name LIKE ? ESCAPE '\\' OR c.address LIKE ? ESCAPE '\\' "
            "OR c.credit_code LIKE ? ESCAPE '\\' OR c.remark LIKE ? ESCAPE '\\')"
        )
        params.extend([_like(keyword)] * 4)
    if follow_status and follow_status.strip():
        clauses.append("c.follow_status = ?")
        params.append(follow_status.strip())
    if not clauses:
        return "", params
    return "WHERE " + " AND ".join(clauses), params


def list_companies(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    follow_status: str = "",
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    where, params = _company_filters(keyword=keyword, follow_status=follow_status)
    sql = f"""
        SELECT c.*, COUNT(DISTINCT b.id) AS bid_count,
               COUNT(DISTINCT b.hospital_id) AS hospital_count,
               COALESCE(SUM(b.winning_amount_yuan), 0) AS total_amount_yuan,
               MAX(b.publish_date) AS latest_date
        FROM company c
        JOIN winning_bid_company wbc ON wbc.company_id = c.id
        JOIN winning_bid b ON b.id = wbc.bid_id
        {where}
        GROUP BY c.id
        ORDER BY bid_count DESC, total_amount_yuan DESC, c.name ASC
        LIMIT ? OFFSET ?
    """
    return [dict(r) for r in conn.execute(sql, [*params, limit, offset]).fetchall()]


def count_companies(
    conn: sqlite3.Connection,
    *,
    keyword: str = "",
    follow_status: str = "",
) -> int:
    where, params = _company_filters(keyword=keyword, follow_status=follow_status)
    sql = f"""
        SELECT COUNT(DISTINCT c.id) AS cnt
        FROM company c
        JOIN winning_bid_company wbc ON wbc.company_id = c.id
        {where}
    """
    row = conn.execute(sql, params).fetchone()
    return int(row["cnt"] if row else 0)


def get_company_detail(conn: sqlite3.Connection, company_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT c.*, COUNT(DISTINCT b.id) AS bid_count,
               COUNT(DISTINCT b.hospital_id) AS hospital_count,
               COALESCE(SUM(b.winning_amount_yuan), 0) AS total_amount_yuan,
               MAX(b.publish_date) AS latest_date
        FROM company c
        LEFT JOIN winning_bid_company wbc ON wbc.company_id = c.id
        LEFT JOIN winning_bid b ON b.id = wbc.bid_id
        WHERE c.id = ?
        GROUP BY c.id
        """,
        (int(company_id),),
    ).fetchone()
    return dict(row) if row else None


def list_company_bids(
    conn: sqlite3.Connection,
    company_id: int,
    *,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT b.*, h.name AS hospital_display, h.city AS hospital_city,
               h.district AS hospital_district, h.address AS hospital_address,
               wbc.is_primary AS is_primary
        FROM winning_bid_company wbc
        JOIN winning_bid b ON b.id = wbc.bid_id
        JOIN hospital h ON h.id = b.hospital_id
        WHERE wbc.company_id = ?
        ORDER BY b.publish_date DESC, b.id DESC
        LIMIT ?
        """,
        (int(company_id), int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def list_company_hospitals(
    conn: sqlite3.Connection,
    company_id: int,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT h.id AS hospital_id, h.name AS hospital_name, h.city AS city,
               h.district AS district, h.address AS address,
               COUNT(DISTINCT b.id) AS bid_count,
               COALESCE(SUM(b.winning_amount_yuan), 0) AS total_amount_yuan,
               MAX(b.publish_date) AS latest_date
        FROM winning_bid_company wbc
        JOIN winning_bid b ON b.id = wbc.bid_id
        JOIN hospital h ON h.id = b.hospital_id
        WHERE wbc.company_id = ?
        GROUP BY h.id
        ORDER BY latest_date DESC, h.name ASC
        """,
        (int(company_id),),
    ).fetchall()
    return [dict(row) for row in rows]


def update_company_followup(
    conn: sqlite3.Connection,
    company_id: int,
    *,
    follow_status: str,
    remark: str = "",
) -> bool:
    status = (follow_status or "").strip() or DEFAULT_FOLLOW_STATUS
    if status not in FOLLOW_STATUSES:
        raise ValueError(f"不支持的跟进分类：{follow_status}")
    cursor = conn.execute(
        "UPDATE company SET follow_status = ?, remark = ?, updated_at = ? WHERE id = ?",
        (status, str(remark or "").strip(), now_text(), int(company_id)),
    )
    conn.commit()
    return cursor.rowcount > 0


def company_status_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts = {status: 0 for status in FOLLOW_STATUSES}
    rows = conn.execute(
        """
        SELECT COALESCE(NULLIF(TRIM(c.follow_status), ''), '未跟进') AS status,
               COUNT(DISTINCT c.id) AS cnt
        FROM company c
        JOIN winning_bid_company wbc ON wbc.company_id = c.id
        GROUP BY status
        """
    ).fetchall()
    for row in rows:
        status = str(row["status"] or DEFAULT_FOLLOW_STATUS)
        if status not in counts:
            status = DEFAULT_FOLLOW_STATUS
        counts[status] += int(row["cnt"] or 0)
    return counts


def export_companies_csv(
    conn: sqlite3.Connection,
    path: Path,
    *,
    keyword: str = "",
    follow_status: str = "",
) -> int:
    """按当前筛选条件导出中标企业清单（含跟进分类、备注、中标医院）。"""
    rows = list_companies(
        conn,
        keyword=keyword,
        follow_status=follow_status,
        limit=1000000,
        offset=0,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "中标企业",
                "跟进分类",
                "备注",
                "中标次数",
                "覆盖医院数",
                "中标总金额(元)",
                "最近中标日期",
                "企业地址",
                "统一社会信用代码",
                "中标医院明细",
            ]
        )
        for row in rows:
            hospitals = list_company_hospitals(conn, int(row["id"]))
            hospital_text = "；".join(
                f"{item.get('hospital_name') or ''}({item.get('bid_count') or 0}次)"
                for item in hospitals
            )
            writer.writerow(
                [
                    row.get("name") or "",
                    row.get("follow_status") or DEFAULT_FOLLOW_STATUS,
                    row.get("remark") or "",
                    row.get("bid_count") or 0,
                    row.get("hospital_count") or 0,
                    f"{float(row.get('total_amount_yuan') or 0):.2f}",
                    row.get("latest_date") or "",
                    row.get("address") or "",
                    row.get("credit_code") or "",
                    hospital_text,
                ]
            )
    return len(rows)


def get_bid_detail(conn: sqlite3.Connection, bid_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT b.*, h.name AS hospital_display, h.city AS hospital_city,
               h.district AS hospital_district, h.address AS hospital_address
        FROM winning_bid b JOIN hospital h ON h.id = b.hospital_id
        WHERE b.id = ?
        """,
        (bid_id,),
    ).fetchone()
    if not row:
        return None
    detail = dict(row)
    companies = conn.execute(
        """
        SELECT wbc.company_id, wbc.company_name, wbc.company_address, wbc.credit_code,
               wbc.is_primary, c.address AS company_latest_address, c.credit_code AS company_latest_code,
               c.follow_status AS company_follow_status, c.remark AS company_remark
        FROM winning_bid_company wbc JOIN company c ON c.id = wbc.company_id
        WHERE wbc.bid_id = ?
        ORDER BY wbc.is_primary DESC, wbc.company_id
        """,
        (bid_id,),
    ).fetchall()
    detail["companies"] = [dict(item) for item in companies]
    return detail


def dashboard_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    stats: dict[str, Any] = {}
    stats["bid_count"] = conn.execute("SELECT COUNT(*) FROM winning_bid").fetchone()[0]
    stats["hospital_count"] = conn.execute("SELECT COUNT(*) FROM hospital").fetchone()[0]
    stats["company_count"] = conn.execute(
        "SELECT COUNT(DISTINCT company_id) FROM winning_bid_company"
    ).fetchone()[0]
    row = conn.execute("SELECT MAX(publish_date) FROM winning_bid").fetchone()
    stats["latest_date"] = row[0] if row and row[0] else ""
    row = conn.execute(
        "SELECT COUNT(DISTINCT city) FROM winning_bid WHERE city != ''"
    ).fetchone()
    stats["city_count"] = int(row[0] if row else 0)
    row = conn.execute(
        "SELECT COALESCE(SUM(winning_amount_yuan), 0) FROM winning_bid WHERE winning_amount_yuan IS NOT NULL"
    ).fetchone()
    stats["total_amount_yuan"] = float(row[0] if row else 0)
    return stats


def export_bids_csv(conn: sqlite3.Connection, path: Path, **filters: Any) -> int:
    """按当前筛选条件导出中标记录为 UTF-8 BOM CSV。"""
    rows = search_bids(conn, limit=1000000, offset=0, **filters)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "发布日期",
                "医院",
                "地区",
                "项目名称",
                "项目编号",
                "中标企业",
                "中标金额",
                "公告标题",
                "数据源",
                "原文链接",
            ]
        )
        for row in rows:
            region = "".join(part for part in (row.get("city") or "", row.get("district") or ""))
            writer.writerow(
                [
                    row.get("publish_date") or "",
                    row.get("hospital_display") or row.get("hospital_name") or "",
                    region,
                    row.get("project_name") or "",
                    row.get("project_code") or "",
                    row.get("company_names") or "",
                    row.get("winning_amount_text") or "",
                    row.get("announcement_title") or "",
                    row.get("source_name") or "",
                    row.get("source_url") or "",
                ]
            )
    return len(rows)


__all__ = [
    "DEFAULT_FOLLOW_STATUS",
    "FOLLOW_STATUSES",
    "SCHEMA_VERSION",
    "company_status_counts",
    "compute_dedupe_key",
    "connect",
    "count_bids",
    "count_companies",
    "count_hospitals",
    "dashboard_stats",
    "ensure_schema",
    "ensure_source_rows",
    "export_bids_csv",
    "export_companies_csv",
    "get_bid_detail",
    "get_company_detail",
    "get_hospital_region_options",
    "get_source_states",
    "list_companies",
    "list_company_bids",
    "list_company_hospitals",
    "list_hospitals",
    "now_text",
    "search_bids",
    "set_source_enabled",
    "update_company_followup",
    "update_source_state",
    "upsert_company",
    "upsert_hospital",
    "upsert_winning_bid",
]
