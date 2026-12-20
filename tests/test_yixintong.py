"""医信通（湖北公立医院中标记录）核心功能测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from yixintong.collect import crawler, hubei
from yixintong.core import db
from yixintong.core.config import AppConfig
from yixintong.core.paths import resolve_paths
from yixintong.core.seed import seed_database_if_needed


@pytest.fixture()
def conn(tmp_path):
    connection = db.connect(tmp_path / "yixintong.db")
    db.ensure_schema(connection)
    yield connection
    connection.close()


def _sample_zfcg_row():
    html = """
    <div>
      <p>一、项目编号：HBT-12345-2026</p>
      <p>二、项目名称：某医院彩超设备采购项目</p>
      <p>三、中标（成交）信息</p>
      <p>供应商名称：武汉某医疗科技有限公司</p>
      <p>供应商地址：武汉市洪山区某路 1 号</p>
      <p>中标（成交）金额：133.16（万元）</p>
      <p>1、采购人信息</p>
      <p>名 称：武汉市第七医院</p>
      <p>地 址：武汉市武昌区和平大道 978 号</p>
    </div>
    """
    return {
        "guid": "zfcg-guid-001",
        "winBidBulletinTitle": "武汉市第七医院彩超设备采购项目中标(成交)结果公告",
        "winBidBulletinStartTime": "2026-12-07 10:00:00",
        "winBidBulletinContent": html,
        "purchaseProjectName": "某医院彩超设备采购项目",
        "purchaseProjectCode": "HBT-12345-2026",
        "winBidPrice": "133.16",
        "priceUnit": "2",
        "regionCode": "420106",
        "url": "https://www.ccgp-hubei.gov.cn/notice/example.html",
    }


def test_paths_are_independent_from_medbid(tmp_path):
    paths = resolve_paths(tmp_path / "YiXinTongData")
    assert paths.db_file.name == "yixintong.db"
    assert "YiXinTongData" in str(paths.root)


def test_seed_database_copies_once(tmp_path, monkeypatch):
    seed_file = tmp_path / "seed.db"
    seed_file.write_bytes(b"seed-database-content")
    monkeypatch.setenv("YIXINTONG_SEED_DB", str(seed_file))
    paths = resolve_paths(tmp_path / "YiXinTongData")
    assert not paths.db_file.exists()
    assert seed_database_if_needed(paths) is True
    assert paths.db_file.read_bytes() == b"seed-database-content"
    paths.db_file.write_bytes(b"user-data")
    assert seed_database_if_needed(paths) is False
    assert paths.db_file.read_bytes() == b"user-data"


def test_bundled_seed_database_has_records(tmp_path):
    seed_file = Path(__file__).resolve().parents[1] / "assets" / "yixintong_seed.db"
    assert seed_file.exists()
    copy_file = tmp_path / "seed_copy.db"
    copy_file.write_bytes(seed_file.read_bytes())
    connection = db.connect(copy_file)
    try:
        stats = db.dashboard_stats(connection)
        assert stats["bid_count"] >= 400
        assert stats["hospital_count"] >= 170
    finally:
        connection.close()


def test_parse_zfcg_hospital_record():
    item = hubei.parse_zfcg_record(_sample_zfcg_row())
    assert item is not None
    assert item["hospital_name"] == "武汉市第七医院"
    assert item["city"] == "武汉市"
    assert item["district"] == "武昌区"
    assert item["source_code"] == "hbggzy_zfcg"
    assert item["suppliers"][0]["name"] == "武汉某医疗科技有限公司"
    assert item["suppliers"][0]["address"].startswith("武汉市洪山区")
    assert item["winning_amount_text"] == "133.16 万元"
    assert abs(item["winning_amount_yuan"] - 1331600.0) < 0.01
    assert item["publish_date"] == "2026-12-07"


def test_parse_zfcg_excludes_hospital_being_supplier_not_buyer():
    row = _sample_zfcg_row()
    row["winBidBulletinContent"] = """
    <p>供应商名称：黄冈市人民医院</p>
    <p>中标（成交）金额：10（万元）</p>
    <p>1、采购人信息</p>
    <p>名称：黄冈市公安局</p>
    """
    assert hubei.parse_zfcg_record(row) is None


def test_parse_jsgc_hospital_record():
    html = """
    <p>招标人:</p><p>五峰土家族自治县人民医院</p>
    <p>建设地点</p><p>五峰土家族自治县渔洋关镇古潭路 25 号</p>
    <p>中标人:</p><p>湖北某建设项目管理有限公司</p>
    <p>中标价</p><p>元</p><p>309580.00元</p>
    <p>公告发布日期:</p><p>2026-12-17</p>
    """
    row = {
        "guid": "jsgc-guid-001",
        "bulletinName": "五峰土家族自治县人民医院改造项目中标结果公告",
        "bulletinIssueTime": "2026-12-17",
        "bulletincontent": html,
        "tenderProjectName": "五峰土家族自治县人民医院改造项目",
        "tenderProjectCode": "A4200002714",
        "regionCode": "420529",
    }
    item = hubei.parse_jsgc_record(row)
    assert item is not None
    assert item["hospital_name"] == "五峰土家族自治县人民医院"
    assert item["city"] == "宜昌市"
    assert item["district"] == "五峰土家族自治县"
    assert item["suppliers"][0]["name"] == "湖北某建设项目管理有限公司"
    assert abs(item["winning_amount_yuan"] - 309580.0) < 0.01


def test_target_hospital_filter():
    assert hubei.is_target_hospital("武汉市第七医院")
    assert hubei.is_target_hospital("五峰土家族自治县人民医院")
    assert hubei.is_target_hospital("某街道社区卫生服务中心")
    assert not hubei.is_target_hospital("武汉市某宠物医院")
    assert not hubei.is_target_hospital("湖北某医院管理有限公司")
    assert not hubei.is_target_hospital("黄冈市公安局")


def test_upsert_search_and_relation_queries(conn):
    parsed = hubei.parse_zfcg_record(_sample_zfcg_row())
    result = db.upsert_winning_bid(conn, parsed)
    conn.commit()
    assert result["created"] is True
    assert result["new_hospital"] is True
    assert result["new_companies"] == 1
    # 重复写入不新增
    again = db.upsert_winning_bid(conn, parsed)
    conn.commit()
    assert again["created"] is False
    assert db.count_bids(conn) == 1
    rows = db.search_bids(conn, keyword="彩超")
    assert len(rows) == 1
    assert rows[0]["hospital_display"] == "武汉市第七医院"
    assert "武汉某医疗科技有限公司" in rows[0]["company_names"]
    assert db.count_bids(conn, hospital="第七医院") == 1
    assert db.count_bids(conn, company="医疗科技") == 1
    assert db.count_bids(conn, min_amount=1000000) == 1
    assert db.count_bids(conn, max_amount=1000000) == 0
    hospitals = db.list_hospitals(conn)
    assert hospitals[0]["bid_count"] == 1
    companies = db.list_companies(conn)
    assert companies[0]["name"] == "武汉某医疗科技有限公司"
    detail = db.get_bid_detail(conn, rows[0]["id"])
    assert detail and detail["companies"][0]["company_name"] == "武汉某医疗科技有限公司"
    stats = db.dashboard_stats(conn)
    assert stats["bid_count"] == 1
    assert stats["hospital_count"] == 1
    assert stats["company_count"] == 1


def test_hospital_region_filters(conn):
    db.upsert_hospital(conn, "武汉市第七医院", city="武汉市", district="武昌区", address="武汉市武昌区")
    db.upsert_hospital(conn, "五峰土家族自治县人民医院", city="宜昌市", district="五峰土家族自治县", address="宜昌市五峰县")
    conn.commit()
    assert db.count_hospitals(conn, province="湖北省") == 2
    assert db.count_hospitals(conn, province="湖南省") == 0
    assert db.count_hospitals(conn, city="武汉市") == 1
    assert db.count_hospitals(conn, city="武汉市", district="武昌区") == 1
    assert db.count_hospitals(conn, city="武汉市", district="洪山区") == 0
    rows = db.list_hospitals(conn, city="宜昌市", district="五峰土家族自治县")
    assert len(rows) == 1 and rows[0]["name"] == "五峰土家族自治县人民医院"
    options = db.get_hospital_region_options(conn)
    assert options["provinces"] == ["湖北省"]
    assert set(options["cities"]) == {"武汉市", "宜昌市"}
    assert options["districts_by_city"]["武汉市"] == ["武昌区"]
    assert "五峰土家族自治县" in options["all_districts"]
    options = db.get_hospital_region_options(conn, keyword="武汉")
    assert options["cities"] == ["武汉市"]
    assert options["all_districts"] == ["武昌区"]


def test_company_followup_and_hospital_details(conn, tmp_path):
    first = hubei.parse_zfcg_record(_sample_zfcg_row())
    second = dict(first)
    second.update(
        {
            "source_notice_id": "zfcg-guid-002",
            "announcement_title": "黄石市中心医院设备采购中标结果公告",
            "project_name": "黄石市中心医院设备采购项目",
            "hospital_name": "黄石市中心医院",
            "hospital_address": "黄石市黄石港区",
            "city": "黄石市",
            "district": "黄石港区",
            "publish_date": "2026-12-08",
            "winning_amount_text": "50.00 万元",
            "winning_amount_yuan": 500000.0,
        }
    )
    db.upsert_winning_bid(conn, first)
    db.upsert_winning_bid(conn, second)
    conn.commit()
    company = db.list_companies(conn)[0]
    company_id = int(company["id"])
    assert company["follow_status"] == "未跟进"
    assert company["hospital_count"] == 2
    detail = db.get_company_detail(conn, company_id)
    assert detail and detail["bid_count"] == 2 and detail["hospital_count"] == 2
    bids = db.list_company_bids(conn, company_id)
    assert len(bids) == 2
    hospitals = db.list_company_hospitals(conn, company_id)
    assert {row["hospital_name"] for row in hospitals} == {"武汉市第七医院", "黄石市中心医院"}
    assert db.update_company_followup(
        conn,
        company_id,
        follow_status="跟进中",
        remark="联系人张经理，下周电话回访",
    )
    with pytest.raises(ValueError):
        db.update_company_followup(conn, company_id, follow_status="未知分类")
    detail = db.get_company_detail(conn, company_id)
    assert detail["follow_status"] == "跟进中"
    assert "张经理" in detail["remark"]
    assert db.count_companies(conn, follow_status="跟进中") == 1
    assert db.count_companies(conn, keyword="张经理") == 1
    assert db.count_companies(conn, follow_status="特别优秀") == 0
    counts = db.company_status_counts(conn)
    assert counts["跟进中"] == 1 and counts["未跟进"] == 0
    bid_detail = db.get_bid_detail(conn, bids[0]["id"])
    assert bid_detail["companies"][0]["company_follow_status"] == "跟进中"
    assert "张经理" in bid_detail["companies"][0]["company_remark"]
    out = tmp_path / "companies.csv"
    count = db.export_companies_csv(conn, out, follow_status="跟进中")
    assert count == 1
    text = out.read_text(encoding="utf-8-sig")
    assert "跟进中" in text and "张经理" in text and "黄石市中心医院" in text


def test_schema_migrates_old_company_table(tmp_path):
    import sqlite3

    old_file = tmp_path / "old.db"
    legacy = sqlite3.connect(str(old_file))
    legacy.executescript(
        """
        CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL, note TEXT);
        INSERT INTO schema_migrations(version, applied_at, note) VALUES (1, '2026-01-01 00:00:00', 'v1');
        CREATE TABLE company (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            normalized_name TEXT NOT NULL UNIQUE,
            address TEXT NOT NULL DEFAULT '',
            credit_code TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        INSERT INTO company(name, normalized_name, created_at, updated_at)
        VALUES ('老企业', '老企业', '2026-01-01 00:00:00', '2026-01-01 00:00:00');
        """
    )
    legacy.commit()
    legacy.close()
    connection = db.connect(old_file)
    try:
        version = db.ensure_schema(connection)
        assert version == 2
        row = connection.execute("SELECT * FROM company WHERE name = '老企业'").fetchone()
        assert row["follow_status"] == "未跟进"
        assert row["remark"] == ""
        migrations = {
            int(r["version"]) for r in connection.execute("SELECT version FROM schema_migrations")
        }
        assert {1, 2}.issubset(migrations)
    finally:
        connection.close()


def test_export_csv(conn, tmp_path):
    parsed = hubei.parse_zfcg_record(_sample_zfcg_row())
    db.upsert_winning_bid(conn, parsed)
    conn.commit()
    out = tmp_path / "bids.csv"
    count = db.export_bids_csv(conn, out)
    assert count == 1
    text = out.read_text(encoding="utf-8-sig")
    assert "武汉市第七医院" in text
    assert "武汉某医疗科技有限公司" in text
    assert "133.16 万元" in text


def test_sync_sources_incremental_with_fake_api(tmp_path, monkeypatch):
    paths = resolve_paths(tmp_path / "data")
    config = AppConfig(request_delay_ms=0, incremental_pages=2)
    calls = []
    row = _sample_zfcg_row()

    def fake_fetch(source, page, page_size, **kwargs):
        calls.append((source["code"], page, page_size, kwargs.get("keyword")))
        if page == 1:
            return [row], {"totalPages": 1}
        return [], {}

    monkeypatch.setattr(crawler, "fetch_source_page", fake_fetch)
    result = crawler.sync_sources(
        paths.db_file,
        config,
        source_codes=["hbggzy_zfcg"],
        mode="incremental",
        only_enabled=False,
        progress=lambda message: None,
    )
    assert result["new_bids"] == 1
    assert result["new_hospitals"] == 1
    assert result["new_companies"] == 1
    assert calls and calls[0][0] == "hbggzy_zfcg"
    connection = db.connect(paths.db_file)
    try:
        assert db.count_bids(connection) == 1
        states = {item["code"]: item for item in db.get_source_states(connection)}
        assert states["hbggzy_zfcg"]["last_success_at"]
        assert states["hbggzy_zfcg"]["last_error"] == ""
    finally:
        connection.close()
