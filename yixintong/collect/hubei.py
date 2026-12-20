"""湖北省公立医院中标记录采集：多个公开渠道统一解析与去重。

数据来源（均无需登录、公开访问）：
1. 中国湖北政府采购网中标（成交）结果公告：官方检索页 + 公告详情页
2. 湖北公共资源交易平台政府采购中标（成交）结果：``/jyxxAjax/zfcg/zbjggs``
3. 湖北公共资源交易平台政府采购合同公告：``/jyxxAjax/zfcg/cghts``
4. 湖北公共资源交易平台工程建设中标结果：``/jyxxAjax/jsgcZbjggs``

只保留公立医院作为采购人/招标人的中标记录，并提取医院、中标项目、
中标金额、中标企业等核心字段，不保存公告全文、附件等无关内容。
跨来源重复公告通过项目/医院/企业/金额指纹自动去重。
"""

from __future__ import annotations

import json
import logging
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

BASE_URL = "https://www.hbggzyfwpt.cn"
CCGP_HUBEI_BASE = "https://www.ccgp-hubei.gov.cn:9040"
CCGP_HUBEI_SEARCH = CCGP_HUBEI_BASE + "/quSer/search"
CCGP_HUBEI_SITE = "http://www.ccgp-hubei.gov.cn/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

SOURCES: list[dict[str, Any]] = [
    {
        "code": "hbggzy_zfcg",
        "name": "湖北公共资源交易平台 · 政府采购中标(成交)结果",
        "short_name": "政府采购结果",
        "category": "政府采购",
        "fetch_method": "公开结果接口",
        "url": BASE_URL + "/",
        "api_path": "/jyxxAjax/zfcg/zbjggs",
        "list_key": "jsgcZbjggsList",
        "description": "湖北省公共资源交易平台公开的政府采购中标/成交结果公告，覆盖全省公立医院货物、服务、信息化等采购。",
        "title_field": "winBidBulletinTitle",
        "title_filter_param": "winBidBulletinTitle",
        "detail_url_template": BASE_URL + "/jyxx/zfcg/zbjggsDetail?guid={guid}",
        "incremental_keywords": [],
        "backfill_keywords": [],
        "incremental_page_size": 20,
        "backfill_page_size": 100,
        "default_enabled": True,
    },
    {
        "code": "ccgp_hubei_zb",
        "name": "中国湖北政府采购网 · 中标(成交)结果公告",
        "short_name": "湖北政采官网",
        "category": "政府采购",
        "fetch_method": "官方网站检索",
        "url": CCGP_HUBEI_SITE,
        "api_path": "/quSer/search",
        "base_url": CCGP_HUBEI_BASE,
        "fetch_type": "ccgp_hubei_search",
        "description": "湖北省政府采购网官方检索入口的中标（成交）结果公告，补充平台转载延迟或遗漏，按项目、医院、供应商和金额自动去重。",
        "title_field": "winBidBulletinTitle",
        "title_filter_param": "",
        "detail_url_template": "",
        "incremental_keywords": ["医院", "卫生院", "妇幼", "卫生服务中心", "疗养院"],
        "backfill_keywords": ["医院", "卫生院", "妇幼", "卫生服务中心", "疗养院"],
        "incremental_page_size": 100,
        "backfill_page_size": 100,
        "incremental_max_pages": 1,
        "backfill_max_pages": 15,
        "stop_when_no_new": False,
        "default_enabled": True,
    },
    {
        "code": "hbggzy_cght",
        "name": "湖北公共资源交易平台 · 政府采购合同公告",
        "short_name": "政府采购合同",
        "category": "政府采购",
        "fetch_method": "合同公告接口",
        "url": BASE_URL + "/",
        "api_path": "/jyxxAjax/zfcg/cghts",
        "list_key": "beans",
        "description": "湖北省公共资源交易平台公开的政府采购合同公告，作为中标（成交）结果的补充来源；已在中标结果中出现的项目自动去重。",
        "title_field": "contractName",
        "title_filter_param": "",
        "detail_url_template": BASE_URL + "/jyxx/zfcg/cghtDetail?guid={guid}",
        "incremental_keywords": [],
        "backfill_keywords": [],
        "incremental_page_size": 50,
        "backfill_page_size": 100,
        "incremental_max_pages": 2,
        "backfill_max_pages": 10,
        "default_enabled": True,
    },
    {
        "code": "hbggzy_jsgc",
        "name": "湖北公共资源交易平台 · 工程建设中标结果",
        "short_name": "工程建设中标",
        "category": "工程建设",
        "fetch_method": "公开结果接口",
        "url": BASE_URL + "/",
        "api_path": "/jyxxAjax/jsgcZbjggs",
        "list_key": "jsgcZbjggsList",
        "description": "湖北省公共资源交易平台公开的工程建设中标结果公告，覆盖公立医院新建、改扩建、信息化工程等中标项目。",
        "title_field": "bulletinName",
        "title_filter_param": "bulletinName",
        "detail_url_template": BASE_URL + "/jyxx/jsgcXmxxDetail?guid={guid}&isOther=false",
        "incremental_keywords": ["医院", "卫生院", "妇幼", "卫生服务中心", "疗养院"],
        "backfill_keywords": ["医院", "卫生院", "妇幼", "卫生服务中心", "疗养院"],
        "incremental_page_size": 20,
        "backfill_page_size": 100,
        "default_enabled": True,
    },
]

SOURCE_BY_CODE: dict[str, dict[str, Any]] = {item["code"]: item for item in SOURCES}

HOSPITAL_INCLUDE_WORDS = (
    "医院",
    "卫生院",
    "妇幼保健院",
    "妇幼保健计划生育服务中心",
    "疗养院",
    "康复医院",
    "护理院",
    "社区卫生服务中心",
)
HOSPITAL_EXCLUDE_WORDS = (
    "宠物",
    "动物",
    "兽医",
    "畜牧",
    "诊所",
    "门诊部",
    "药店",
    "药房",
    "医药",
    "医疗器械",
    "医院管理",
    "医疗科技",
    "健康管理",
    "美容",
    "整形",
    "月子",
    "养老",
    "体检",
    "有限公司",
    "有限责任公司",
    "股份有限公司",
    "集团",
    "药械",
)

HUBEI_CITY_BY_CODE = {
    "4201": "武汉市",
    "4202": "黄石市",
    "4203": "十堰市",
    "4205": "宜昌市",
    "4206": "襄阳市",
    "4207": "鄂州市",
    "4208": "荆门市",
    "4209": "孝感市",
    "4210": "荆州市",
    "4211": "黄冈市",
    "4212": "咸宁市",
    "4213": "随州市",
    "4228": "恩施土家族苗族自治州",
}
HUBEI_CITIES = [
    "武汉市",
    "黄石市",
    "十堰市",
    "宜昌市",
    "襄阳市",
    "鄂州市",
    "荆门市",
    "孝感市",
    "荆州市",
    "黄冈市",
    "咸宁市",
    "随州市",
    "恩施土家族苗族自治州",
    "仙桃市",
    "潜江市",
    "天门市",
    "神农架林区",
]

# 县级行政区 -> 地级市/州，用于公告未给地区编码时从医院所在区县推断所属地市
HUBEI_COUNTY_CITY: dict[str, str] = {}
for _city, _counties in {
    "武汉市": ["江岸区", "江汉区", "硚口区", "汉阳区", "武昌区", "青山区", "洪山区", "东西湖区", "汉南区", "蔡甸区", "江夏区", "黄陂区", "新洲区"],
    "黄石市": ["黄石港区", "西塞山区", "下陆区", "铁山区", "阳新县", "大冶市"],
    "十堰市": ["茅箭区", "张湾区", "郧阳区", "郧西县", "竹山县", "竹溪县", "房县", "丹江口市"],
    "宜昌市": ["西陵区", "伍家岗区", "点军区", "猇亭区", "夷陵区", "远安县", "兴山县", "秭归县", "长阳土家族自治县", "五峰土家族自治县", "宜都市", "当阳市", "枝江市"],
    "襄阳市": ["襄城区", "樊城区", "襄州区", "南漳县", "谷城县", "保康县", "老河口市", "枣阳市", "宜城市"],
    "鄂州市": ["梁子湖区", "华容区", "鄂城区"],
    "荆门市": ["东宝区", "掇刀区", "京山市", "沙洋县", "钟祥市"],
    "孝感市": ["孝南区", "孝昌县", "大悟县", "云梦县", "应城市", "安陆市", "汉川市"],
    "荆州市": ["沙市区", "荆州区", "公安县", "江陵县", "石首市", "洪湖市", "松滋市", "监利市"],
    "黄冈市": ["黄州区", "团风县", "红安县", "罗田县", "英山县", "浠水县", "蕲春县", "黄梅县", "麻城市", "武穴市"],
    "咸宁市": ["咸安区", "嘉鱼县", "通城县", "崇阳县", "通山县", "赤壁市"],
    "随州市": ["曾都区", "随县", "广水市"],
    "恩施土家族苗族自治州": ["恩施市", "利川市", "建始县", "巴东县", "宣恩县", "咸丰县", "来凤县", "鹤峰县"],
    "仙桃市": ["仙桃市"],
    "潜江市": ["潜江市"],
    "天门市": ["天门市"],
    "神农架林区": ["神农架林区"],
}.items():
    for _county in _counties:
        HUBEI_COUNTY_CITY[_county] = _city


class HubeiApiError(RuntimeError):
    """湖北公共资源交易平台接口调用失败。"""


class StopRequested(RuntimeError):
    """用户中止了刷新任务。"""


def is_target_hospital(name: str) -> bool:
    """判断采购人/招标人名称是否属于公立医院类机构。"""
    text = re.sub(r"\s+", "", name or "")
    if not text or len(text) < 4:
        return False
    if any(word in text for word in HOSPITAL_EXCLUDE_WORDS):
        return False
    if not any(word in text for word in HOSPITAL_INCLUDE_WORDS):
        return False
    # 排除明显不是医院的事业单位/行政机关（但仍包含“医院”二字的除外）
    if text.endswith("局") or text.endswith("委员会") or text.endswith("厅"):
        return False
    return True


def clean_text(value: Any) -> str:
    text = str(value or "").replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def html_to_lines(html: str) -> list[str]:
    """把公告 HTML 转成去除多余空格的文本行，便于按标签提取字段。"""
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    raw_text = soup.get_text("\n", strip=True)
    lines: list[str] = []
    for raw in raw_text.splitlines():
        # 去掉中文字段名中的排版空格，如“名   称：”
        line = re.sub(r"[ \t\u3000\xa0]+", "", raw).strip()
        if line:
            lines.append(line)
    return lines


def _split_kv(line: str) -> tuple[str, str] | None:
    match = re.match(r"^([^：:]{1,32})[：:](.*)$", line or "")
    if not match:
        return None
    return clean_text(match.group(1)), clean_text(match.group(2))


def _value_after_line(lines: list[str], index: int) -> str:
    if index + 1 >= len(lines):
        return ""
    nxt = lines[index + 1].strip()
    if _split_kv(nxt):
        return ""
    return nxt


def direct_value(lines: list[str], labels: tuple[str, ...], *, start: int = 0, end: int | None = None) -> str:
    stop = len(lines) if end is None else min(len(lines), end)
    for idx in range(max(0, start), stop):
        line = lines[idx]
        if line in labels:
            value = _value_after_line(lines, idx)
            if value:
                return value
        # 兼容“一、项目编号”“三、项目名称”等带序号的小标题
        stripped = re.sub(r"^[（(]?[一二三四五六七八九十0-9]+[）)、.．]\s*", "", line)
        if stripped != line and stripped in labels:
            value = _value_after_line(lines, idx)
            if value:
                return value
        kv = _split_kv(line)
        if not kv:
            continue
        key, val = kv
        if key in labels or any(key.endswith(label) for label in labels):
            if val:
                return val
            return _value_after_line(lines, idx)
    return ""


def section_value(
    lines: list[str],
    section_key: str,
    labels: tuple[str, ...],
    *,
    window: int = 10,
) -> str:
    for idx, line in enumerate(lines):
        if section_key in line:
            return direct_value(lines, labels, start=idx, end=idx + window)
    return ""


def all_values(lines: list[str], labels: tuple[str, ...]) -> list[str]:
    results: list[str] = []
    for idx, line in enumerate(lines):
        kv = _split_kv(line)
        if not kv:
            continue
        key, val = kv
        matched = key in labels or any(
            key.endswith(label) or (label in key and len(label) >= 4) for label in labels
        )
        if not matched:
            continue
        if not val:
            val = _value_after_line(lines, idx)
        val = clean_text(val)
        if val and val not in results:
            results.append(val)
    return results


def parse_amount_value(text: str) -> tuple[float | None, str]:
    """把金额文本规范为 (元, 展示文本)。"""
    raw = clean_text(text)
    if not raw:
        return None, ""
    normalized = raw.replace(",", "").replace("，", "")
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(万元|元)", normalized)
    if match:
        number = float(match.group(1))
        unit = match.group(2)
        yuan = number * 10000 if unit == "万元" else number
        return yuan, f"{number:,.2f} {unit}"
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", normalized)
    if match:
        number = float(match.group(1))
        return number, f"{number:,.2f} 元"
    return None, raw


def extract_date(value: Any) -> str:
    match = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(value or ""))
    if not match:
        return ""
    try:
        year, month, day = (int(match.group(i)) for i in (1, 2, 3))
        return f"{year:04d}-{month:02d}-{day:02d}"
    except ValueError:
        return ""


def extract_region(text: str, region_code: Any = "", regulator: str = "") -> tuple[str, str]:
    haystack = clean_text(text)
    code = re.sub(r"\D", "", str(region_code or ""))
    city = HUBEI_CITY_BY_CODE.get(code[:4], "") if len(code) >= 4 else ""
    if not city:
        for item in HUBEI_CITIES:
            if item in haystack:
                city = item
                break
    district = ""
    reg_clean = re.sub(r"\s+", "", regulator or "")
    if reg_clean:
        reg_clean = re.sub(r"^(湖北省|项目监管地[：:])", "", reg_clean)
        if re.fullmatch(r"[\u4e00-\u9fa5]{2,12}(?:区|县|市|林区)", reg_clean):
            district = reg_clean
    if not district:
        for match in re.finditer(r"([\u4e00-\u9fa5]{2,10}(?:自治县|区|县|市))", haystack):
            candidate = match.group(1)
            candidate = re.sub(r"^(湖北省|湖北)", "", candidate)
            for _ in range(2):
                if city and candidate.startswith(city):
                    candidate = candidate[len(city):]
                else:
                    break
            if not candidate or candidate in HUBEI_CITIES or candidate in ("湖北省", "湖北", "中国"):
                continue
            if re.fullmatch(r"[\u4e00-\u9fa5]{2,10}(?:自治县|区|县|市)", candidate):
                district = candidate
                break
    if not city and district:
        city = HUBEI_COUNTY_CITY.get(district, "")
    if not city and district:
        for item in HUBEI_CITIES:
            if item.endswith(district) or district in item:
                city = item
                break
    if not city:
        for county, mapped_city in HUBEI_COUNTY_CITY.items():
            if county in haystack:
                city = mapped_city
                break
    return city, district


_DNS_PATCH_LOCK = threading.Lock()


def normalize_notice_url(value: Any) -> str:
    """归一化公告链接，用于跨来源判断是否已收录。"""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    text = text.split("#", 1)[0].split("?", 1)[0]
    text = re.sub(r"/{2,}", "/", text)
    return text.rstrip("/")


def _read_http(
    request: urllib.request.Request,
    *,
    timeout: int,
    site_name: str,
    insecure: bool = False,
) -> str:
    context = None
    if insecure:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    # 部分政务站点 IPv6 连接会先等待超时再回退 IPv4，这里优先使用 IPv4
    with _DNS_PATCH_LOCK:
        original_getaddrinfo = socket.getaddrinfo

        def ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
            infos = original_getaddrinfo(host, port, family, type, proto, flags)
            ipv4 = [item for item in infos if item[0] == socket.AF_INET]
            return ipv4 or infos

        socket.getaddrinfo = ipv4_first
        try:
            with urllib.request.urlopen(
                request, timeout=timeout, context=context
            ) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                raise HubeiApiError(
                    f"{site_name}暂时拒绝访问（HTTP {exc.code}），请稍后再试。"
                ) from exc
            raise HubeiApiError(f"{site_name}请求失败（HTTP {exc.code}）。") from exc
        except urllib.error.URLError as exc:
            raise HubeiApiError(f"无法连接{site_name}：{exc.reason}") from exc
        except TimeoutError as exc:
            raise HubeiApiError(f"{site_name}请求超时，请稍后重试。") from exc
        finally:
            socket.getaddrinfo = original_getaddrinfo


def _ccgp_search_items(html: str) -> list[dict[str, str]]:
    """解析中国湖北政府采购网检索结果列表。"""
    soup = BeautifulSoup(html or "", "lxml")
    items: list[dict[str, str]] = []
    for li in soup.select("li.serach-page-results-item"):
        link = li.select_one(".title a") or li.find("a", href=True)
        if link is None:
            continue
        href = clean_text(link.get("href"))
        title = clean_text(link.get_text("", strip=True))
        time_node = li.select_one(".time")
        publish_date = extract_date(time_node.get_text(" ", strip=True)) if time_node else ""
        notice_type = ""
        buyer = ""
        for col in li.select(".type-col"):
            text = clean_text(col.get_text(" ", strip=True))
            if "公告类型" in text:
                notice_type = re.sub(r"^.*?[：:]", "", text).strip()
            elif "采购人" in text:
                buyer = re.sub(r"^.*?[：:]", "", text).strip()
        items.append(
            {
                "href": href,
                "title": title,
                "publish_date": publish_date,
                "notice_type": notice_type,
                "buyer": buyer,
            }
        )
    return items


def _fetch_ccgp_hubei_search_page(
    source: dict[str, Any],
    page: int,
    page_size: int,
    *,
    keyword: str | None,
    timeout: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    params = {
        "queryInfo.begin": "",
        "queryInfo.city": "湖北省",
        "queryInfo.district": "全省",
        "queryInfo.end": "",
        "queryInfo.key": keyword or "医院",
        "queryInfo.type": "xmgg",
        "queryInfo.pageNo": str(max(1, page)),
        "queryInfo.pageSize": str(max(1, page_size)),
    }
    search_url = CCGP_HUBEI_SEARCH + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        search_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": CCGP_HUBEI_SITE,
        },
        method="GET",
    )
    html = _read_http(
        request,
        timeout=max(timeout, 30),
        site_name="中国湖北政府采购网",
        insecure=True,
    )
    search_items = _ccgp_search_items(html)
    total_match = re.search(r'name="queryInfo\.pageTotle"[^>]*value="(\d+)"', html)
    total_pages = int(total_match.group(1)) if total_match else 0
    has_more = page < total_pages if total_pages else len(search_items) >= page_size

    rows: list[dict[str, Any]] = []
    known_urls = {
        normalize_notice_url(item)
        for item in (source.get("_known_urls") or set())
        if normalize_notice_url(item)
    }
    skipped_known = 0
    for item in search_items:
        notice_type = item["notice_type"]
        is_winning = (
            ("中标" in notice_type or "成交结果" in notice_type)
            and "候选人" not in notice_type
            and "更正" not in notice_type
            and "终止" not in notice_type
            and "废标" not in notice_type
        )
        if not is_winning:
            continue
        buyer = item["buyer"]
        if buyer and not is_target_hospital(buyer):
            continue
        detail_url = item["href"]
        if not detail_url:
            continue
        normalized_url = normalize_notice_url(detail_url)
        if normalized_url in known_urls:
            skipped_known += 1
            continue
        try:
            detail_request = urllib.request.Request(
                detail_url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "zh-CN,zh;q=0.9",
                    "Referer": search_url,
                },
                method="GET",
            )
            detail_html = _read_http(
                detail_request,
                timeout=max(timeout, 30),
                site_name="中国湖北政府采购网",
                insecure=True,
            )
        except HubeiApiError as exc:
            log.warning("抓取湖北政采公告详情失败 %s：%s", detail_url, exc)
            continue
        id_match = re.search(r"notice_([0-9A-Za-z]+)\.html", detail_url)
        notice_id = id_match.group(1) if id_match else re.sub(r"\W+", "", detail_url)[-32:]
        known_urls.add(normalized_url)
        rows.append(
            {
                "_source_code": "ccgp_hubei_zb",
                "guid": notice_id,
                "winBidBulletinTitle": item["title"],
                "winBidBulletinStartTime": item["publish_date"],
                "winBidBulletinContent": detail_html,
                "url": detail_url,
                "regionCode": "",
            }
        )
    return rows, {
        "currentPage": page,
        "totalPages": total_pages,
        "has_more": has_more,
        "search_items": len(search_items),
        "skipped_known": skipped_known,
    }


def fetch_source_page(
    source: dict[str, Any],
    page: int,
    page_size: int,
    *,
    keyword: str | None = None,
    timeout: int = 25,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if source.get("fetch_type") == "ccgp_hubei_search":
        return _fetch_ccgp_hubei_search_page(
            source, page, page_size, keyword=keyword, timeout=timeout
        )
    base_url = str(source.get("base_url") or BASE_URL)
    url = base_url + source["api_path"]
    payload: dict[str, str] = {
        "pageSize": str(page_size),
        "currentPage": str(max(1, page)),
        "area": "",
    }
    filter_param = source.get("title_filter_param")
    if keyword and filter_param:
        payload[str(filter_param)] = keyword
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(payload).encode("utf-8"),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": base_url + "/",
        },
        method="POST",
    )
    raw = _read_http(request, timeout=timeout, site_name="湖北公共资源交易平台")
    if not raw.strip():
        raise HubeiApiError("湖北公共资源交易平台返回空内容。")
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise HubeiApiError("湖北公共资源交易平台返回内容格式异常。") from exc
    if not isinstance(data, dict):
        raise HubeiApiError("湖北公共资源交易平台返回格式异常。")
    rows = data.get(str(source.get("list_key") or "jsgcZbjggsList"))
    if not isinstance(rows, list):
        rows = []
    return rows, data


def _parse_suppliers(lines: list[str], fallback_bidder: str = "") -> list[dict[str, str]]:
    names = all_values(
        lines,
        (
            "供应商名称",
            "中标供应商名称",
            "成交供应商名称",
            "中标（成交）供应商名称",
            "中标(成交)供应商名称",
            "供应商",
            "成交供应商",
            "中标供应商",
        ),
    )
    if not names and fallback_bidder:
        names = [clean_text(fallback_bidder)]
    addresses = all_values(lines, ("供应商地址", "中标供应商地址", "成交供应商地址"))
    codes = all_values(lines, ("统一社会信用代码", "供应商统一社会信用代码"))
    suppliers: list[dict[str, str]] = []
    seen: set[str] = set()
    for idx, name in enumerate(names):
        name = clean_text(name)
        if not name or name in seen:
            continue
        seen.add(name)
        suppliers.append(
            {
                "name": name,
                "address": addresses[idx] if idx < len(addresses) else "",
                "credit_code": codes[idx] if idx < len(codes) else "",
            }
        )
    return suppliers


def _extract_content_amount(lines: list[str]) -> tuple[float | None, str]:
    joined = "\n".join(lines)
    patterns = [
        r"中标[（(]?成交[)）]?金额[：:]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*[（(]?\s*(万元|元)",
        r"中标[（(]?成交[）)]?总金额[：:]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*[（(]?\s*(万元|元)",
        r"中标价[（(]?元[)）]?[：:]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        r"中标[（(]?成交[)）]?价[：:]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*[（(]?\s*(万元|元)",
    ]
    for pattern in patterns:
        match = re.search(pattern, joined)
        if match:
            if match.lastindex and match.lastindex >= 2 and match.group(2):
                return parse_amount_value(f"{match.group(1)} {match.group(2)}")
            return parse_amount_value(f"{match.group(1)} 元")
    # 兼容表格单元格被拆成多行的情况，例如：“中标价” / “元” / “6853193.33元”
    for idx, line in enumerate(lines):
        if not any(key in line for key in ("中标价", "中标金额", "成交价", "成交金额")):
            continue
        window = " ".join(lines[idx : idx + 5])
        window = re.sub(r"中标价|中标金额|成交价|成交金额", "", window, count=1)
        match = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(万元|元)", window)
        if match:
            return parse_amount_value(f"{match.group(1)} {match.group(2)}")
        # 费率/折扣率类项目（如“中标价：0.73%”“中标（成交）金额：78.68%”）
        rate_window = " ".join(lines[idx : idx + 3])
        rate_window = re.sub(r"中标价|中标金额|成交价|成交金额", "", rate_window, count=1)
        rate = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*[（(]?\s*%", rate_window)
        if rate:
            return None, f"{float(rate.group(1)):g}%（费率/折扣率）"
    return None, ""


def parse_zfcg_record(row: dict[str, Any]) -> dict[str, Any] | None:
    """解析政府采购中标结果记录；非公立医院采购返回 None。"""
    if not isinstance(row, dict):
        return None
    title = clean_text(row.get("winBidBulletinTitle"))
    guid = clean_text(row.get("guid"))
    if not guid:
        return None
    lines = html_to_lines(str(row.get("winBidBulletinContent") or ""))
    buyer = section_value(lines, "采购人信息", ("名称", "采购人名称", "采购人"))
    if not buyer:
        buyer = direct_value(lines, ("采购人名称", "采购人", "采购单位"))
    buyer = clean_text(buyer)
    if not is_target_hospital(buyer):
        return None

    supplier_list = _parse_suppliers(lines, clean_text(row.get("bidderName")))
    if not supplier_list:
        return None

    buyer_address = section_value(lines, "采购人信息", ("地址", "采购人地址"))
    regulator = direct_value(lines, ("项目监管地", "监管地"))
    project_name = clean_text(row.get("purchaseProjectName")) or direct_value(
        lines, ("项目名称", "采购项目名称")
    ) or title
    project_code = clean_text(row.get("purchaseProjectCode")) or direct_value(
        lines, ("项目编号", "采购项目编号", "采购计划备案号")
    )
    amount_yuan, amount_text = _extract_content_amount(lines)
    if amount_yuan is None and not amount_text:
        price_text = clean_text(row.get("winBidPrice"))
        unit_code = clean_text(row.get("priceUnit"))
        if price_text:
            unit = "万元" if unit_code == "2" else "元"
            amount_yuan, amount_text = parse_amount_value(f"{price_text} {unit}")
    publish_date = extract_date(row.get("winBidBulletinStartTime")) or extract_date(
        direct_value(lines, ("发布日期", "公告发布日期", "发布时间"))
    )
    region_text = " ".join(part for part in (buyer, buyer_address, regulator, title) if part)
    city, district = extract_region(region_text, row.get("regionCode"), regulator)
    source_code = clean_text(row.get("_source_code")) or "hbggzy_zfcg"
    source_url = clean_text(row.get("url")) or clean_text(row.get("winBidBulletinUrl"))
    if not source_url and source_code in SOURCE_BY_CODE:
        source_url = SOURCE_BY_CODE[source_code].get("detail_url_template", "").format(guid=guid)
    return {
        "source_code": source_code,
        "source_notice_id": guid,
        "source_url": source_url,
        "announcement_title": title,
        "project_name": project_name,
        "project_code": project_code,
        "publish_date": publish_date,
        "winning_amount_text": amount_text,
        "winning_amount_yuan": amount_yuan,
        "hospital_name": buyer,
        "hospital_address": buyer_address,
        "city": city,
        "district": district,
        "suppliers": supplier_list,
    }


def parse_jsgc_record(row: dict[str, Any]) -> dict[str, Any] | None:
    """解析工程建设中标结果公告；非公立医院项目返回 None。"""
    if not isinstance(row, dict):
        return None
    title = clean_text(row.get("bulletinName"))
    guid = clean_text(row.get("guid"))
    if not guid:
        return None
    lines = html_to_lines(str(row.get("bulletincontent") or ""))
    buyer = direct_value(
        lines,
        (
            "招标人",
            "招标人名称",
            "招标单位",
            "建设单位(招标人)",
            "建设单位（招标人）",
        ),
    )
    buyer = clean_text(buyer)
    if not is_target_hospital(buyer):
        return None

    supplier_names = all_values(lines, ("中标人", "中标人名称", "中标单位", "中标单位名称"))
    suppliers = [
        {"name": clean_text(name), "address": "", "credit_code": ""}
        for name in supplier_names
        if clean_text(name)
    ]
    if not suppliers:
        return None

    location = direct_value(lines, ("建设地点", "项目地点", "工程地点"))
    project_name = clean_text(row.get("tenderProjectName")) or direct_value(
        lines, ("标段(包)名称", "标段（包）名称", "工程名称", "项目名称")
    ) or title
    project_code = clean_text(row.get("tenderProjectCode")) or direct_value(
        lines, ("标段(包)编号", "标段（包）编号", "项目编号", "招标编号")
    )
    amount_yuan, amount_text = _extract_content_amount(lines)
    publish_date = extract_date(row.get("bulletinIssueTime")) or extract_date(
        direct_value(lines, ("公告发布日期", "发布日期", "发布时间"))
    )
    second_area = clean_text(row.get("secondAreaName"))
    region_text = " ".join(part for part in (buyer, location, second_area, title) if part)
    city, district = extract_region(region_text, row.get("regionCode"), second_area)
    source_url = SOURCE_BY_CODE["hbggzy_jsgc"]["detail_url_template"].format(guid=guid)
    return {
        "source_code": "hbggzy_jsgc",
        "source_notice_id": guid,
        "source_url": source_url,
        "announcement_title": title,
        "project_name": project_name,
        "project_code": project_code,
        "publish_date": publish_date,
        "winning_amount_text": amount_text,
        "winning_amount_yuan": amount_yuan,
        "hospital_name": buyer,
        "hospital_address": location,
        "city": city,
        "district": district,
        "suppliers": suppliers,
    }


def parse_cght_record(row: dict[str, Any]) -> dict[str, Any] | None:
    """解析政府采购合同公告（作为中标结果补充来源）；非公立医院返回 None。"""
    if not isinstance(row, dict):
        return None
    guid = clean_text(row.get("guid"))
    buyer = clean_text(row.get("purchasername"))
    supplier_name = clean_text(row.get("supplierName"))
    if not guid or not buyer or not supplier_name:
        return None
    if not is_target_hospital(buyer):
        return None
    title = clean_text(row.get("contractName")) or clean_text(row.get("purchaseprojectname"))
    project_name = (
        clean_text(row.get("purchaseprojectname"))
        or clean_text(row.get("contractName"))
        or title
    )
    project_code = clean_text(row.get("purchaseprojectcode"))
    amount_raw = clean_text(row.get("contractAmount"))
    amount_yuan: float | None = None
    amount_text = ""
    if amount_raw:
        unit = "万元" if clean_text(row.get("priceUnit")) == "2" else "元"
        amount_yuan, amount_text = parse_amount_value(f"{amount_raw} {unit}")
    publish_date = extract_date(row.get("signingTime"))
    second_area = clean_text(row.get("secondAreaName"))
    region_text = " ".join(
        part for part in (buyer, project_name, title, second_area) if part
    )
    city, district = extract_region(region_text, "", second_area)
    source_url = clean_text(row.get("url"))
    if not source_url:
        source_url = SOURCE_BY_CODE["hbggzy_cght"]["detail_url_template"].format(guid=guid)
    return {
        "source_code": "hbggzy_cght",
        "source_notice_id": guid,
        "source_url": source_url,
        "announcement_title": title or project_name,
        "project_name": project_name,
        "project_code": project_code,
        "publish_date": publish_date,
        "winning_amount_text": amount_text,
        "winning_amount_yuan": amount_yuan,
        "hospital_name": buyer,
        "hospital_address": "",
        "city": city,
        "district": district,
        "suppliers": [
            {
                "name": supplier_name,
                "address": "",
                "credit_code": clean_text(row.get("suppliercode")),
            }
        ],
    }


PARSERS: dict[str, Callable[[dict[str, Any]], dict[str, Any] | None]] = {
    "hbggzy_zfcg": parse_zfcg_record,
    "ccgp_hubei_zb": parse_zfcg_record,
    "hbggzy_cght": parse_cght_record,
    "hbggzy_jsgc": parse_jsgc_record,
}


__all__ = [
    "BASE_URL",
    "HubeiApiError",
    "PARSERS",
    "SOURCES",
    "SOURCE_BY_CODE",
    "StopRequested",
    "all_values",
    "clean_text",
    "direct_value",
    "extract_date",
    "extract_region",
    "fetch_source_page",
    "html_to_lines",
    "is_target_hospital",
    "normalize_notice_url",
    "parse_amount_value",
    "parse_cght_record",
    "parse_jsgc_record",
    "parse_zfcg_record",
    "section_value",
]
