# 医信通 YiXinTong

**湖北省公立医院中标记录数据库**（Windows 桌面版，Python + PySide6 + SQLite）。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-v1.2.0-blue.svg)](../../releases)

> 开源协议：**MIT** · 当前版本：**v1.2.0** · 支持 Windows 10/11

## 产品定位

只做一件事：把**湖北省公立医院**（作为采购人/招标人）的**中标记录**整理成可查询的本地数据库，
并持续自动更新网上新增的中标信息。

仅保存三类信息，其余内容一律不收录：

- 医院信息：医院名称、所属省/市/区县、医院地址
- 中标信息：发布日期、项目名称、项目编号、中标金额、公告标题、数据来源、原文链接
- 中标企业信息：企业名称、企业地址、统一社会信用代码

## 主要功能

- **数据总览**：中标记录数、公立医院数、中标企业数、覆盖地区数，数据源状态与最新中标
- **中标记录查询**：关键词、医院、中标企业、日期区间、金额区间、地区、排序、分页，支持导出 CSV
- **公立医院库**：按省/市/区县三级联动筛选，双击查看该医院全部中标记录
- **中标企业库**：
  - 每个中标企业可设置跟进分类：未跟进 / 跟进中 / 无效 / 不愿接触 / 跟进良好 / 特别优秀
  - 每个中标企业可填写备注（联系人、电话、主营产品、合作意向、回访时间等）
  - 中标医院明细：逐条查看该企业在哪些医院中标、项目与金额
  - 按跟进分类筛选、按备注搜索，支持导出完整企业跟进清单 CSV
- **数据源与刷新**：可启用/停用来源，立即刷新、全量补录、停止刷新，配置自动刷新开关、间隔、增量页数与抓取间隔

## 数据来源

仅使用公开、无需登录的渠道，跨来源自动去重：

| 数据源 | 内容 | 获取方式 |
| --- | --- | --- |
| 湖北公共资源交易平台 · 政府采购中标(成交)结果 | 医疗设备、耗材、信息化、服务等采购中标结果 | 公开结果接口 `/jyxxAjax/zfcg/zbjggs` |
| 中国湖北政府采购网 · 中标(成交)结果公告 | 官方检索入口的中标/成交结果公告，补充平台转载延迟或遗漏 | 官方检索页 + 公告详情页 |
| 湖北公共资源交易平台 · 政府采购合同公告 | 政府采购合同公告，作为中标结果补充来源 | 合同公告接口 `/jyxxAjax/zfcg/cghts` |
| 湖北公共资源交易平台 · 工程建设中标结果 | 医院新建、改扩建、信息化工程等中标结果 | 公开结果接口 `/jyxxAjax/jsgcZbjggs` |

- 跨来源去重：按「医院 + 项目 + 中标企业 + 中标金额」生成去重指纹，
  同一中标结果在多个渠道出现时只收录一次；刷新结果会显示跳过的重复数量。
- 严格按“采购人/招标人”判断是否为公立医院，医院作为中标供应商、宠物医院、
  医院管理公司、行政机关等不会误收录。
- 不保存公告全文与附件，不绕过验证码、登录、访问控制或付费墙。

## 下载与安装

- 前往本仓库 **Releases** 页面下载最新 `YiXinTong.exe`（Windows 64 位单文件）。
- 双击即可运行，无需安装 Python、数据库或额外运行库。
- 首次启动会自动释放内置的医院与中标基础数据库，之后每次刷新只做增量更新。
- 使用数据目录：`%APPDATA%\YiXinTongData\`。

## 本地运行

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
python run_yixintong.py
```

自检（只初始化数据库并退出）：

```bash
python run_yixintong.py --selftest
```

## 测试

```bash
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python -m pytest -q tests\test_yixintong.py
```

## 打包

```bash
pyinstaller --noconfirm YiXinTong.spec
```

产物为 `dist/YiXinTong.exe` 单文件，内置初始数据库（`assets/yixintong_seed.db`），
复制到任意 Windows 10/11 电脑即可运行；首次启动会把内置数据库释放到
`%APPDATA%\YiXinTongData\database\yixintong.db`，已有数据不会被覆盖。

## 目录结构

```
yixintong/
├─ app.py                  # 图形界面启动入口（建库、日志、主题、主窗口）
├─ version.py              # 版本与品牌信息
├─ core/
│  ├─ paths.py             # 数据目录（默认 %APPDATA%/YiXinTongData）
│  ├─ config.py            # 刷新配置
│  ├─ db.py                # 表结构、迁移、查询、写入、导出
│  ├─ seed.py              # 首次运行内置数据库释放
│  └─ logging_setup.py     # 轮转日志
├─ collect/
│  ├─ hubei.py             # 湖北公开接口抓取与解析、公立医院判定
│  └─ crawler.py           # 增量刷新 / 全量补录调度
└─ ui/                     # 主窗口、页面、组件、主题、公众号二维码
```

## 数据目录

| 内容 | 路径 |
| --- | --- |
| 数据库 | `%APPDATA%\YiXinTongData\database\yixintong.db` |
| 配置 | `%APPDATA%\YiXinTongData\config.json` |
| 日志 | `%APPDATA%\YiXinTongData\logs\yixintong.log` |

迁移或备份：关闭软件 → 复制整个 `YiXinTongData` 目录即可。

## 开源协议

本项目基于 **MIT License** 开源，你可以自由使用、复制、修改、合并、发布、分发、再许可和/或销售本软件的副本，
但需在副本中保留版权声明与许可声明。完整条款见 [LICENSE](LICENSE)。

```
Copyright (c) 2026 jianggong95-netizen
```

## 免责声明

本软件仅归档公开发布的中标公告信息，用于个人检索与研究；数据版权归原发布方所有。
请遵守目标网站的服务条款与相关法律法规，合理控制抓取频率。

## 关注公众号

微信扫码关注「姜工的AI小助手」，获取版本更新与使用技巧（二维码见软件内「查看公众号二维码」）。
