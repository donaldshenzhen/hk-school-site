#!/usr/bin/env python3
"""生成「香港插班」单页站。

数据来源：
  1. 家校会《学校概览》官方 CSV（data.gov.hk 开放数据，简体版）——全港中小学名录
  2. data/admissions.json —— 手工维护的插班／中一入学招生信息

用法：
  python3 build.py            # 用已有 CSV 生成 data/schools.json 与 index.html
  python3 build.py --refresh  # 重新下载官方 CSV 后再生成
"""

import csv
import base64
import html
import io
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"
RAW = DATA / "raw"

SOURCES = {
    "primary": "https://www.chsc.hk/datagovhk/psp_2026_sc.csv",
    "secondary": "https://www.chsc.hk/datagovhk/ssp_2025_2026_sc.csv",
}

DISTRICTS = [
    "中西区", "湾仔区", "香港东区", "香港南区",
    "油尖旺区", "深水埗区", "九龙城区", "黄大仙区", "观塘区",
    "荃湾区", "屯门区", "元朗区", "北区", "大埔区", "西贡区", "沙田区", "葵青区", "离岛区",
]

REGION_OF = {
    "中西区": "港岛", "湾仔区": "港岛", "香港东区": "港岛", "香港南区": "港岛",
    "油尖旺区": "九龙", "深水埗区": "九龙", "九龙城区": "九龙", "黄大仙区": "九龙", "观塘区": "九龙",
    "荃湾区": "新界", "屯门区": "新界", "元朗区": "新界", "北区": "新界",
    "大埔区": "新界", "西贡区": "新界", "沙田区": "新界", "葵青区": "新界",
    "离岛区": "离岛",
}

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def download(refresh=False):
    RAW.mkdir(parents=True, exist_ok=True)
    for level, url in SOURCES.items():
        path = RAW / f"{level}.csv"
        if path.exists() and not refresh:
            continue
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Referer": "https://data.gov.hk/"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            path.write_bytes(resp.read())
        print(f"下载 {level}: {path} ({path.stat().st_size} bytes)")


def load(level):
    raw = (RAW / f"{level}.csv").read_bytes().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(raw)))


def clean(value):
    """去标签、还原实体、压缩空白。"""
    if not value:
        return ""
    text = str(value)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t\u3000]+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln and ln != "-")


def fmt_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 8:
        return f"{digits[:4]} {digits[4:]}"
    return (value or "").strip()


def fmt_site(value):
    site = clean(value)
    if not site:
        return ""
    if not re.match(r"^https?://", site, re.I):
        site = "https://" + site
    return site


def fmt_fee(value):
    fee = clean(value)
    if not fee:
        return ""
    digits = re.sub(r"[^\d]", "", fee)
    return f"HK${int(digits):,}/年" if digits and int(digits) > 0 else ""


def strip_site(url):
    return re.sub(r"^https?://(www\.)?", "", url).rstrip("/")


def build_schools():
    schools = []

    for row in load("primary"):
        site = fmt_site(row.get("学校网址"))
        schools.append({
            "id": "p" + str(len(schools)),
            "level": "primary",
            "name": clean(row.get("学校名称")),
            "district": clean(row.get("区域")),
            "address": clean(row.get("学校地址")),
            "phone": fmt_phone(row.get("学校电话")),
            "fax": fmt_phone(row.get("学校传真")),
            "email": clean(row.get("学校电邮")),
            "site": site,
            "type": clean(row.get("学校类别1")),
            "gender": clean(row.get("学生性别")),
            "lang": clean(row.get("教学语言")),
            "religion": clean(row.get("宗教")),
            "sponsor": clean(row.get("办学团体")),
            "founded": clean(row.get("创校年份")),
            "net": re.sub(r"\D", "", clean(row.get("小一学校网"))),
            "classes": clean(row.get("本学年总班数")),
            "fee": fmt_fee(row.get("学费")),
            "through": clean(row.get("一条龙中学")) or clean(row.get("直属中学")) or clean(row.get("联系中学")),
            "bus": " / ".join(x for x in [clean(row.get("校车")), clean(row.get("保姆车"))] if x and x != "没有"),
            "principal": clean(row.get("校长姓名")),
        })

    for row in load("secondary"):
        site = fmt_site(row.get("学校网址"))
        schools.append({
            "id": "s" + str(len(schools)),
            "level": "secondary",
            "name": clean(row.get("学校名称")),
            "district": clean(row.get("区域")),
            "address": clean(row.get("学校地址")),
            "phone": fmt_phone(row.get("学校电话")),
            "fax": fmt_phone(row.get("学校传真")),
            "email": clean(row.get("学校电邮")),
            "site": site,
            "type": clean(row.get("学校类别")),
            "gender": clean(row.get("学生性别")),
            "religion": clean(row.get("宗教")),
            "sponsor": clean(row.get("办学团体")),
            "founded": clean(row.get("创校年份")),
            "classes": clean(row.get("本学年中一班数")),
            "fee": fmt_fee(row.get("2025_2026学年学费S1")),
            "transport": clean(row.get("直达学校的公共交通工具")),
            "s1": clean(row.get("中一入学")),
            "principal": clean(row.get("校长姓名")),
        })

    for school in schools:
        for key in list(school.keys()):
            if school[key] in ("", "-", "不适用"):
                del school[key]
        school["region"] = REGION_OF.get(school.get("district"), "")
    return schools


def attach_bands(schools, bands):
    """Band 只有坊间参考值，仅覆盖部分中学。"""
    for school in schools:
        band = bands.get(school["name"])
        if band:
            school["band"] = band
            school["bandGroup"] = re.match(r"[123]", band).group(0)


def attach_admissions(schools, payload):
    by_name = {s["name"]: s for s in schools}
    unmatched = []
    matched = []
    for item in payload["items"]:
        target = by_name.get(item["match"])
        if target is None:
            candidates = [s for s in schools
                          if s["name"].startswith(item["match"]) and s["level"] == item["level"]]
            target = candidates[0] if len(candidates) == 1 else None
        if target is None:
            unmatched.append(item["match"])
            continue
        target.setdefault("admissions", []).append({k: v for k, v in item.items()
                                                   if k not in ("match", "level")})
        matched.append((item, target))
    if unmatched:
        print("未匹配到学校：", "、".join(unmatched))
    return matched


def fee_text(school):
    fee = school.get("fee")
    if fee:
        return fee
    if school.get("type") in ("官立", "资助", "按位津贴"):
        return "免学费"
    return ""


def admission_card(item, school):
    status, label = admission_state(item)
    haystack = " ".join([school["name"], school.get("district", ""), school.get("type", ""),
                         item.get("kind", ""), item.get("grades", "")]).lower()
    attrs = {
        "data-s": haystack,
        "data-level": school.get("level", ""),
        "data-district": school.get("district", ""),
        "data-region": REGION_OF.get(school.get("district", ""), ""),
        "data-type": school.get("type", ""),
        "data-gender": school.get("gender", ""),
        "data-band": school.get("bandGroup", ""),
        "data-net": school.get("net", ""),
    }
    attr_text = " ".join(f'{k}="{html.escape(str(v), quote=True)}"' for k, v in attrs.items())
    lines = [
        f'<article class="ad {status}" {attr_text}>',
        f'<div class="ad-top"><h3>{html.escape(school["name"])}</h3>'
        f'<span class="pill {status}">{label}</span></div>',
        f'<p class="ad-meta">{html.escape(school.get("district", ""))} · {html.escape(school.get("type", ""))}'
        f' · {html.escape(item.get("kind", "插班"))} · {html.escape(item.get("grades", ""))}</p>',
    ]
    deadline = item.get("deadline", "")
    if deadline and valid_date(deadline):
        lines.append(f'<p class="ad-dead">截止 <b>{html.escape(deadline)}</b>'
                     f'<span class="left">{left_days(deadline)}</span></p>')
    elif deadline:
        lines.append(f'<p class="ad-line muted">校方原页日期写作「{html.escape(deadline)}」，未能识别，请以原页为准</p>')
    if item.get("window"):
        lines.append(f'<p class="ad-line">申请期 {html.escape(item["window"])}</p>')
    if item.get("apply"):
        lines.append(f'<p class="ad-line">递交方式：{html.escape(item["apply"])}</p>')
    if item.get("summary"):
        lines.append(f'<p class="ad-line">{html.escape(item["summary"])}</p>')
    if item.get("exam"):
        lines.append(f'<p class="ad-line">考核：{html.escape(item["exam"])}</p>')
    if item.get("phoneNote"):
        lines.append(f'<p class="ad-line muted">{html.escape(item["phoneNote"])}</p>')
    actions = []
    if school.get("phone"):
        actions.append(f'<a class="btn" href="tel:{school["phone"].replace(" ", "")}">致电 {school["phone"]}</a>')
    if school.get("site"):
        actions.append(f'<a class="btn ghost" href="{html.escape(school["site"])}" target="_blank" rel="noopener">学校官网</a>')
    if item.get("link"):
        actions.append(f'<a class="btn ghost" href="{html.escape(item["link"])}" target="_blank" rel="noopener">校方插班页</a>')
    if actions:
        lines.append('<div class="ad-actions">' + "".join(actions) + "</div>")
    lines.append("</article>")
    return "\n".join(lines)


def valid_date(value):
    import datetime
    try:
        datetime.date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def admission_state(item):
    if item.get("status") == "closed":
        return "closed", "已截止"
    if item.get("verified"):
        return "open", "官方已公布"
    return "check", "须致电确认"


def left_days(deadline):
    import datetime
    try:
        day = datetime.date.fromisoformat(deadline)
    except ValueError:
        return ""
    delta = (day - datetime.date.today()).days
    if delta < 0:
        return "已过期"
    if delta == 0:
        return "今天截止"
    return f"剩 {delta} 天"


def render(schools, payload, matched):
    today = __import__("datetime").date.today().isoformat()
    live, expired = [], []
    for pair in matched:
        item = pair[0]
        days_left = left_days(item.get("deadline") or "")
        if item.get("status") == "closed" or days_left == "已过期":
            expired.append(pair)
        else:
            live.append(pair)
    live.sort(key=lambda pair: pair[0].get("deadline") or "9999")
    expired.sort(key=lambda pair: pair[0].get("deadline") or "0000", reverse=True)
    board_html = [admission_card(item, school) for item, school in live]
    expired_html = "".join(
        f'<li><b>{html.escape(school["name"])}</b> · {html.escape(item.get("kind", "插班"))}'
        f' · 截止 {html.escape(item.get("deadline") or "未公布")}</li>'
        for item, school in expired)
    timeline_html = "\n".join(
        f'<li><span class="tl-date">{html.escape(t["date"])}</span>'
        f'<span class="tl-text">{html.escape(t["text"])}</span></li>'
        for t in payload["timeline"])

    total = len(schools)
    n_primary = sum(1 for s in schools if s["level"] == "primary")
    n_secondary = total - n_primary
    n_band = sum(1 for s in schools if s.get("band"))
    data_json = json.dumps(schools, ensure_ascii=False, separators=(",", ":"))
    qr_file = ROOT / "assets" / "wechat-qr.jpg"
    qr_uri = ("data:image/jpeg;base64," + base64.b64encode(qr_file.read_bytes()).decode()
              if qr_file.exists() else "")

    return TEMPLATE \
        .replace("__QR__", qr_uri) \
        .replace("__DATA__", data_json) \
        .replace("__REGION_MAP__", json.dumps(REGION_OF, ensure_ascii=False)) \
        .replace("__TODAY__", today) \
        .replace("__UPDATED__", payload["updated"]) \
        .replace("__TOTAL__", str(total)) \
        .replace("__NPRIMARY__", str(n_primary)) \
        .replace("__NSECONDARY__", str(n_secondary)) \
        .replace("__NBAND__", str(n_band)) \
        .replace("__BOARD_COUNT__", str(len(board_html))) \
        .replace("__OPEN__", str(len(board_html))) \
        .replace("__BOARD__", "\n".join(board_html)) \
        .replace("__EXPIRED_COUNT__", str(len(expired))) \
        .replace("__EXPIRED__", expired_html) \
        .replace("__TIMELINE__", timeline_html)


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>港宝插班指南 · 香港中小学插班信息</title>
<meta name="description" content="港宝插班指南：全港 __TOTAL__ 所小学、中学，哪些学校正在收插班生、截止日期、电话、电邮、官网与报名方式，一页查完。">
<style>
*{box-sizing:border-box}
:root{--bg:#f5f6f8;--card:#fff;--ink:#111827;--mut:#6b7280;--line:#e4e7ec;--acc:#1d4ed8;--acc-soft:#eff3ff;--ok:#047857;--ok-soft:#ecfdf5;--warn:#b45309;--warn-soft:#fffbeb;--red:#b91c1c;--red-soft:#fef2f2}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
a{color:var(--acc);text-decoration:none}
.wrap{max-width:820px;margin:0 auto;padding:0 14px}
header{background:#fff;border-bottom:1px solid var(--line);padding:18px 0 16px}
.hwrap{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
.hqr{display:flex;align-items:center;gap:9px;background:#f9fafb;border:1px solid var(--line);border-radius:10px;padding:7px 10px}
.hqr img{display:block;width:82px;height:82px;border-radius:6px}
.hqr b{display:block;font-size:12px}
.hqr span{display:block;font-size:11px;color:var(--mut);line-height:1.55;margin-top:2px}
.stickybar{position:sticky;top:0;z-index:30;background:rgba(255,255,255,.97);border-bottom:1px solid var(--line);padding:8px 0}
.sb-inner{display:flex;align-items:center;gap:10px}
.sb-row{display:flex;align-items:center;gap:8px;flex:1;min-width:0;overflow-x:auto;scrollbar-width:none;-ms-overflow-style:none}
.sb-row::-webkit-scrollbar{display:none}
.sb-row .seg{flex:none}
.sb-row .sep{flex:none;width:1px;height:18px;background:var(--line)}
.sbc{flex:none;font-size:12px;color:var(--mut);white-space:nowrap;cursor:pointer}
#listSec{scroll-margin-top:58px}
h1{margin:0;font-size:22px;letter-spacing:.5px}
.sub{margin:6px 0 0;color:var(--mut);font-size:13px}
.stats{margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--mut)}
.stats span{background:var(--bg);border:1px solid var(--line);border-radius:20px;padding:3px 10px}
section{margin-top:22px}
h2{font-size:16px;margin:0 0 4px;display:flex;align-items:center;gap:8px}
h2 .n{font-size:12px;color:var(--mut);font-weight:400}
.hint{color:var(--mut);font-size:12px;margin:0 0 10px}
.board{display:grid;gap:10px}
.ad{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--ok);border-radius:12px;padding:12px 14px}
.ad.check{border-left-color:var(--warn)}
.ad.closed{border-left-color:#9ca3af;opacity:.7}
.ad-top{display:flex;align-items:flex-start;gap:8px;justify-content:space-between}
.ad h3{margin:0;font-size:15px;line-height:1.45}
.pill{flex:none;font-size:11px;padding:2px 8px;border-radius:20px;white-space:nowrap;background:var(--ok-soft);color:var(--ok)}
.pill.check{background:var(--warn-soft);color:var(--warn)}
.pill.closed{background:#f3f4f6;color:#6b7280}
.ad-meta{margin:4px 0 0;color:var(--mut);font-size:12px}
.ad-dead{margin:8px 0 0;font-size:13px}
.ad-dead b{color:var(--red)}
.ad-dead .left{color:var(--red);font-size:12px;margin-left:6px}
.ad-line{margin:6px 0 0;font-size:13px;color:#374151}
.ad-line.muted{color:var(--mut);font-size:12px}
.ad-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.expired{margin-top:10px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 13px}
.expired summary{cursor:pointer;font-size:12px;color:var(--mut)}
.expired ul{margin:8px 0 0;padding-left:16px;font-size:12px;color:var(--mut);line-height:1.9}
.btn{display:inline-block;font-size:12px;padding:6px 12px;border-radius:8px;background:var(--acc);color:#fff;border:1px solid var(--acc)}
.btn.ghost{background:#fff;color:var(--ink);border-color:var(--line)}
.filters{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;display:grid;gap:10px}
.search{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:9px;font-size:14px;outline:none}
.search:focus{border-color:var(--acc)}
.frow{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.frow .lbl{flex:none;width:34px;font-size:12px;color:var(--mut)}
.seg{display:flex;gap:6px;flex-wrap:wrap}
.seg button,.chip{font:inherit;font-size:12px;padding:5px 12px;border:1px solid var(--line);background:#fff;border-radius:20px;color:var(--ink);cursor:pointer}
.seg button.on,.chip.on{background:var(--acc);border-color:var(--acc);color:#fff}
select{font:inherit;font-size:13px;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink)}
.bar{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:14px 0 8px;font-size:12px;color:var(--mut)}
.list{display:grid;gap:8px}
.sch{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:11px 13px}
.sch h3{margin:0;font-size:14px;line-height:1.45;display:flex;gap:6px;align-items:baseline;flex-wrap:wrap}
.tag{font-size:11px;font-weight:400;color:var(--mut);border:1px solid var(--line);border-radius:6px;padding:0 6px}
.tag.hot{color:var(--red);border-color:#fecaca;background:var(--red-soft)}
.tag.band{color:#0f766e;border-color:#99f6e4;background:#f0fdfa}
.sch .addr{margin:3px 0 0;color:var(--mut);font-size:12px}
.sch .contact{margin:7px 0 0;display:flex;gap:10px;flex-wrap:wrap;font-size:12px}
.sch .contact a{border-bottom:1px dashed currentColor}
.sch details{margin-top:8px;border-top:1px dashed var(--line);padding-top:7px}
.sch summary{cursor:pointer;font-size:12px;color:var(--mut);list-style:none}
.sch summary::-webkit-details-marker{display:none}
.sch summary::before{content:"＋ ";color:var(--mut)}
.sch details[open] summary::before{content:"－ "}
.kv{margin:7px 0 0;display:grid;gap:4px;font-size:12px}
.kv div{display:flex;gap:8px}
.kv b{flex:none;color:var(--mut);font-weight:400;min-width:56px}
.kv span{color:#374151;white-space:pre-wrap}
.more{width:100%;margin-top:12px;padding:11px;font:inherit;font-size:13px;border:1px solid var(--line);background:#fff;border-radius:10px;cursor:pointer;color:var(--ink)}
.empty{padding:26px 12px;text-align:center;color:var(--mut);font-size:13px;background:var(--card);border:1px dashed var(--line);border-radius:12px}
.guide{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.guide ol{margin:8px 0 0;padding-left:18px}
.guide li{margin:6px 0;font-size:13px}
.tl{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:0}
.tl li{display:grid;grid-template-columns:118px 1fr;gap:10px;padding:8px 0;border-top:1px solid var(--line);font-size:13px}
.tl li:first-child{border-top:none}
.tl-date{color:var(--acc);font-size:12px}
footer{margin:26px 0 30px;padding-top:14px;border-top:1px solid var(--line);color:var(--mut);font-size:11px;line-height:1.8}
.float{position:fixed;right:14px;bottom:14px;z-index:50;display:flex;align-items:center;gap:10px;background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:0 8px 24px rgba(16,24,40,.16);padding:10px 12px}
.float img{display:block;width:86px;height:86px;border-radius:8px}
.float-text b{display:block;font-size:12px}
.float-text span{display:block;font-size:11px;color:var(--mut);line-height:1.5;margin-top:2px}
.float-close{position:absolute;top:-8px;right:-8px;width:22px;height:22px;border-radius:50%;border:1px solid var(--line);background:#fff;color:var(--mut);font-size:13px;line-height:1;cursor:pointer;padding:0}
.float-pill{position:fixed;right:14px;bottom:14px;z-index:50;border:none;border-radius:24px;background:var(--acc);color:#fff;font-size:13px;padding:10px 16px;cursor:pointer;box-shadow:0 6px 18px rgba(29,78,216,.35)}
@media(max-width:560px){.hwrap{flex-direction:column;gap:12px}.hqr{width:100%}.hqr img{width:76px;height:76px}}
@media(max-width:480px){.float{gap:8px;padding:8px 10px}.float img{width:68px;height:68px}.float-text span{font-size:10px}}
@media print{.float,.float-pill{display:none}}

@media(max-width:420px){.tl li{grid-template-columns:1fr;gap:2px}}

/* ——— 视觉升级 ——— */
:root{--bg:#f3f6f7;--card:#fff;--ink:#0f172a;--mut:#64748b;--line:#e3e8ef;
 --acc:#0f766e;--acc-soft:#e7f7f3;--ok:#0f766e;--ok-soft:#e7f7f3;
 --warn:#9a5b00;--warn-soft:#fff6e6;--red:#d92d20;--red-soft:#fef3f2;
 --shadow:0 1px 2px rgba(16,24,40,.04),0 10px 26px rgba(16,24,40,.06)}
body{background:
 radial-gradient(900px 320px at 50% -140px,#e6f4f0 0%,rgba(230,244,240,0) 70%),
 var(--bg);background-attachment:fixed}
header{background:transparent;border-bottom:none;padding:24px 0 4px}
.hwrap{align-items:center}
.brand{display:flex;align-items:center;gap:11px}
.logo{width:42px;height:42px;flex:none;border-radius:13px;color:#fff;font-size:20px;font-weight:700;
 display:grid;place-items:center;background:linear-gradient(140deg,#0f766e,#2dd4bf);
 box-shadow:0 8px 18px rgba(15,118,110,.28)}
h1{font-size:25px;font-weight:700;letter-spacing:.2px}
.sub{margin:4px 0 0;font-size:13px;color:var(--mut)}
.live{display:inline-flex;align-items:center;gap:7px;margin-top:12px;padding:4px 11px;border-radius:20px;
 font-size:12px;color:#0b5f57;background:#e7f7f3;border:1px solid #c7ece4}
.live b{font-weight:600}
.live i{width:7px;height:7px;border-radius:50%;background:#10b981;animation:pulse 2.2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(16,185,129,.55)}
 70%{box-shadow:0 0 0 7px rgba(16,185,129,0)}100%{box-shadow:0 0 0 0 rgba(16,185,129,0)}}
.hqr{background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow)}
.hero{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:20px}
.tile{background:#fff;border:1px solid var(--line);border-radius:15px;padding:13px 15px;box-shadow:var(--shadow)}
.tile b{display:block;font-size:22px;line-height:1.25;color:#0f766e;font-weight:700;letter-spacing:.3px}
.tile span{font-size:12px;color:var(--mut)}
.stickybar{background:rgba(255,255,255,.92);backdrop-filter:saturate(180%) blur(10px);
 border-bottom:1px solid var(--line);padding:9px 0;box-shadow:0 6px 18px rgba(16,24,40,.04)}
.seg button{border-radius:20px;background:#fff;border:1px solid #e3e8ef;font-size:12.5px;
 padding:5px 12px;transition:all .16s}
.seg button:hover{border-color:#b9c4d1}
.seg button.on{background:#0f766e;border-color:#0f766e;color:#fff;box-shadow:0 4px 12px rgba(15,118,110,.24)}
h2{font-size:17px;padding-left:12px;position:relative;margin-bottom:8px}
h2::before{content:"";position:absolute;left:0;top:3px;bottom:3px;width:4px;border-radius:4px;
 background:linear-gradient(180deg,#2dd4bf,#0f766e)}
h2 .n{font-size:12px;color:var(--mut);font-weight:400}
section{margin-top:26px}
.board{gap:12px}
.ad{border:none;border-radius:16px;padding:15px 16px 14px;box-shadow:var(--shadow);
 position:relative;overflow:hidden;transition:transform .16s ease,box-shadow .16s ease}
.ad::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:#0f766e}
.ad.check::before{background:#e8a33d}
.ad.closed::before{background:#cbd5e1}
.ad:hover{transform:translateY(-2px);box-shadow:0 14px 32px rgba(16,24,40,.11)}
.ad h3{font-size:15.5px;font-weight:650}
.ad-meta{color:var(--mut);font-size:12px}
.ad-dead{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px;font-size:13px}
.ad-dead b{color:var(--ink);font-weight:650}
.ad-dead .left{margin-left:0;background:var(--red-soft);color:#b42318;border-radius:20px;
 padding:1px 9px;font-size:11.5px;font-weight:500}
.ad-line{font-size:13px;color:#334155;margin-top:7px}
.ad-actions{margin-top:11px}
.btn{border-radius:10px;padding:7px 13px;font-size:12.5px;border:1px solid var(--acc);background:var(--acc);
 color:#fff;box-shadow:0 4px 10px rgba(15,118,110,.18);transition:.15s}
.btn:hover{filter:brightness(1.05)}
.btn.ghost{background:#fff;color:#334155;border-color:var(--line);box-shadow:none}
.btn.ghost:hover{border-color:#b9c4d1;background:#f8fafc}
.pill{border-radius:20px;padding:3px 9px;font-size:11px;font-weight:500}
.filters{border-radius:16px;box-shadow:var(--shadow);gap:11px}
.search{border-radius:11px;border-color:#e3e8ef;background:#fbfcfd}
.search:focus{border-color:#0f766e;box-shadow:0 0 0 3px rgba(15,118,110,.10);background:#fff}
.sch{border-radius:14px;transition:box-shadow .16s,transform .16s;box-shadow:0 1px 2px rgba(16,24,40,.03)}
.sch:hover{transform:translateY(-1px);box-shadow:var(--shadow)}
.expired{border-radius:14px;box-shadow:var(--shadow);border-color:var(--line)}
.more{border-radius:12px;background:#fff;box-shadow:var(--shadow);border:none}
.float{box-shadow:0 12px 30px rgba(16,24,40,.18)}
.float-pill{background:#0f766e;box-shadow:0 8px 20px rgba(15,118,110,.35)}
@media(max-width:480px){.hero{gap:8px}.tile{padding:11px 12px}.tile b{font-size:19px}
 .tile span{font-size:11px}h1{font-size:21px}.logo{width:36px;height:36px;font-size:17px}}
html,body{overflow-x:hidden}
</style>
</head>
<body>
<header>
  <div class="wrap hwrap">
    <div class="hmain">
      <div class="brand">
        <span class="logo">港</span>
        <div>
          <h1>港宝插班指南</h1>
          <p class="sub">全港小学、中学插班信息 —— 哪所在收、什么时候截止、怎么联系、怎么递表</p>
        </div>
      </div>
      <div class="live"><i></i>数据更新于 __UPDATED__ · 在招 <b>__OPEN__</b> 条</div>
    </div>
    <div class="hqr">
      <a href="__QR__" target="_blank" rel="noopener" title="点击放大二维码"><img src="__QR__" alt="微信二维码"></a>
      <div><b>微信扫码</b><span>每周最新插班信息<br>家长插班信息共享群</span></div>
    </div>
  </div>
  <div class="wrap hero">
    <div class="tile"><b>__OPEN__</b><span>正在招收</span></div>
    <div class="tile"><b>__TOTAL__</b><span>全港学校</span></div>
    <div class="tile"><b>__UPDATED__</b><span>最近更新</span></div>
  </div>
</header>

<div class="stickybar">
  <div class="wrap sb-inner">
    <div class="sb-row">
      <div class="seg" id="level">
        <button class="on" data-value="">全部</button>
        <button data-value="primary">小学</button>
        <button data-value="secondary">中学</button>
      </div>
      <span class="sep"></span>
      <div class="seg" id="region">
        <button class="on" data-value="">全部地区</button>
        <button data-value="港岛">港岛</button>
        <button data-value="九龙">九龙</button>
        <button data-value="新界">新界</button>
        <button data-value="离岛">离岛</button>
      </div>
    </div>
    <span class="sbc" id="sbCount"></span>
  </div>
</div>

<div class="wrap">
  <section>
    <h2>正在招收 <span class="n" id="boardCount">__BOARD_COUNT__ 条 · 按截止日排序</span></h2>
    <p class="hint">「官方已公布」＝已见校方原页或官方 PDF；「须致电确认」＝只见资讯汇总，递交前务必致电校务处核实年级空缺与截止日。</p>
    <div class="board" id="board">
__BOARD__
    </div>
    <div class="empty" id="boardEmpty" hidden>没有符合条件的招生信息，换个筛选条件或清空搜索试试</div>
    <details class="expired">
      <summary>已截止 __EXPIRED_COUNT__ 条</summary>
      <ul>__EXPIRED__</ul>
    </details>
  </section>

  <section id="listSec">
    <h2>全港学校 <span class="n">__TOTAL__ 所</span></h2>
    <div class="filters">
      <input class="search" id="q" type="search" placeholder="搜校名、区域或地址，例如「北区」「培侨」">
      <div class="frow"><span class="lbl">区域</span>
        <select id="district"><option value="">全部区域</option></select>
        <select id="net" hidden><option value="">全部校网</option></select>
      </div>
      <div class="frow"><span class="lbl">性别</span>
        <div class="seg" id="gender">
          <button class="on" data-value="">全部</button>
          <button data-value="男女">男女校</button>
          <button data-value="男">男校</button>
          <button data-value="女">女校</button>
        </div>
      </div>
      <div class="frow"><span class="lbl">类别</span>
        <div class="seg" id="types">
          <button class="on" data-value="">全部</button>
          <button data-value="官立">官立</button>
          <button data-value="资助">资助</button>
          <button data-value="直资">直资</button>
          <button data-value="私立">私立</button>
        </div>
      </div>
      <div class="frow" id="bandRow" hidden><span class="lbl">Band</span>
        <div class="seg" id="band">
          <button class="on" data-value="">不限</button>
          <button data-value="1">Band 1</button>
          <button data-value="2">Band 2</button>
          <button data-value="3">Band 3</button>
        </div>
      </div>
      <div class="frow"><span class="lbl"></span>
        <button class="chip" id="onlyAd">只看有招生公告</button>
        <button class="chip" id="reset">清空筛选</button>
      </div>
    </div>
    <p class="hint">Band 是坊间参考值，教育局并不公布学校 Banding；目前只收录 __NBAND__ 所中学，其余学校不参与 Band 筛选。</p>
    <div class="bar"><span id="count"></span><span>信息以学校及教育局最新公布为准</span></div>
    <div class="list" id="list"></div>
    <button class="more" id="more" hidden></button>
  </section>

  <section>
    <h2>插班怎么申请</h2>
    <div class="guide">
      <ol>
        <li><b>小学插班</b>：不经过统一派位，直接向学校递表。学校网页或校务处取插班申请表，有位才会安排笔试／面试。</li>
        <li><b>中学插班</b>：同样直接向学校申请，通常在中一至中四；中一入学则走「自行分配学位 + 统一派位」。</li>
        <li><b>常见材料</b>：最近两至三个学期成绩表、在读证明、身份证明或出生证明、证件照、住址证明、课外活动或奖项记录。</li>
        <li><b>非派位／新来港儿童</b>：可到教育局学位分配组领表（九龙塘沙福道 19 号西座平台，2832 7740），适用于从未参加派位的学生。</li>
        <li><b>跟进</b>：递表后 1–2 周致电校务处确认收表、考试安排与空缺年级；同时可报多所，但同一学年不要重复占位。</li>
      </ol>
    </div>
  </section>

  <section>
    <h2>关键日期 <span class="n">2027/28 学年中一入学</span></h2>
    <ul class="tl">
__TIMELINE__
    </ul>
  </section>

  <footer>
    本站免费，不代收报名、不收取任何费用，也不与任何中介合作。<br>
    学校联系方式来自家校会《学校概览》官方开放数据（2026 版）；招生信息来自校方公布页与教育局公告，逐条标注核实状态。<br>
    学位空缺、截止日期随时变动，递交前请以学校及教育局最新公布为准。
  </footer>
</div>

<script id="data" type="application/json">__DATA__</script>

<div class="float" id="floatBox">
  <button class="float-close" id="floatClose" aria-label="收起">×</button>
  <a href="__QR__" target="_blank" rel="noopener" title="点击放大二维码"><img src="__QR__" alt="微信二维码"></a>
  <div class="float-text"><b>微信扫码</b><span>最新插班信息<br>家长插班共享群</span></div>
</div>
<button class="float-pill" id="floatPill" hidden>微信扫码</button>
<script>
(function () {
  var DATA = JSON.parse(document.getElementById('data').textContent);
  var TODAY = '__TODAY__';
  var REGION = __REGION_MAP__;
  var PAGE = 30;
  var state = { q: '', level: '', region: '', district: '', net: '', gender: '', type: '', band: '', onlyAd: false, shown: PAGE };
  var listEl = document.getElementById('list');
  var countEl = document.getElementById('count');
  var moreEl = document.getElementById('more');
  var districtSel = document.getElementById('district');
  var netSel = document.getElementById('net');
  var bandRow = document.getElementById('bandRow');
  var DISTRICTS = [];
  DATA.forEach(function (s) { if (s.district && DISTRICTS.indexOf(s.district) === -1) DISTRICTS.push(s.district); });

  function fillDistricts() {
    var opts = ['<option value="">全部区域</option>'];
    DISTRICTS.forEach(function (d) {
      if (state.region && REGION[d] !== state.region) return;
      opts.push('<option value="' + esc(d) + '">' + esc(d) + '</option>');
    });
    districtSel.innerHTML = opts.join('');
    districtSel.value = state.district;
  }
  function fillNets() {
    var nets = [];
    DATA.forEach(function (s) { if (s.level === 'primary' && s.net && nets.indexOf(s.net) === -1) nets.push(s.net); });
    nets.sort(function (a, b) { return a - b; });
    netSel.innerHTML = '<option value="">全部校网</option>' + nets.map(function (n) {
      return '<option value="' + esc(n) + '">' + esc(n) + ' 网</option>';
    }).join('');
    netSel.value = state.net;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function days(deadline) {
    if (!deadline) return null;
    var d = new Date(deadline + 'T00:00:00');
    if (isNaN(d)) return null;
    return Math.round((d - new Date(TODAY + 'T00:00:00')) / 86400000);
  }
  function matched(s) {
    if (state.level && s.level !== state.level) return false;
    if (state.type && s.type !== state.type) return false;
    if (state.gender && s.gender !== state.gender) return false;
    if (state.district && s.district !== state.district) return false;
    if (state.region && REGION[s.district] !== state.region) return false;
    if (state.net && s.net !== state.net) return false;
    if (state.band && s.bandGroup !== state.band) return false;
    if (state.onlyAd && !s.admissions) return false;
    if (state.q) {
      var hay = [s.name, s.district, s.address, s.sponsor].join(' ').toLowerCase();
      if (hay.indexOf(state.q) === -1) return false;
    }
    return true;
  }
  function adBadge(s) {
    if (!s.admissions || !s.admissions.length) return '';
    var a = s.admissions[0];
    var label = '插班公告';
    if (a.status === 'closed') label = '已截止';
    else if (a.deadline) {
      var left = days(a.deadline);
      label = left === null ? '截止 ' + a.deadline : (left < 0 ? '已截止' : '截止 ' + a.deadline + '（剩 ' + left + ' 天）');
    } else label = '须致电确认';
    return '<span class="tag hot">' + esc(label) + '</span>';
  }
  function adDetail(a) {
    var rows = [];
    if (a.kind) rows.push(['类型', a.kind + (a.grades ? ' · ' + a.grades : '')]);
    if (a.window) rows.push(['申请期', a.window]);
    if (a.deadline) rows.push(['截止', a.deadline]);
    if (a.apply) rows.push(['递交', a.apply]);
    if (a.summary) rows.push(['要点', a.summary]);
    if (a.exam) rows.push(['考核', a.exam]);
    rows.push(['核实', a.verified ? '已见校方原页或官方 PDF' : '资讯汇总，需致电确认']);
    return rows;
  }
  function card(s) {
    var bits = [];
    bits.push('<div class="tag">' + esc(s.type || '-') + '</div>');
    if (s.gender) bits.push('<div class="tag">' + esc(s.gender === '男女' ? '男女校' : s.gender + '校') + '</div>');
    if (s.lang) bits.push('<div class="tag">' + esc(s.lang) + '</div>');
    if (s.band) bits.push('<div class="tag band">Band ' + esc(s.band) + '</div>');
    var contact = [];
    if (s.phone) contact.push('<a href="tel:' + esc(s.phone.replace(/\\s/g, '')) + '">☎ ' + esc(s.phone) + '</a>');
    if (s.email) contact.push('<a href="mailto:' + esc(s.email) + '">✉ ' + esc(s.email) + '</a>');
    if (s.site) contact.push('<a href="' + esc(s.site) + '" target="_blank" rel="noopener">官网 ↗</a>');
    var kv = [];
    if (s.band) kv.push(['Band 参考', s.band + '（坊间参考，非官方）']);
    if (s.net) kv.push(['校网', '第 ' + s.net + ' 网']);
    if (s.classes) kv.push(s.level === 'primary' ? ['班级', s.classes + ' 班'] : ['中一班数', s.classes + ' 班']);
    if (s.fee) kv.push(s.level === 'primary' ? ['学费', s.fee] : ['学费·中一', s.fee]);
    else if (s.type === '官立' || s.type === '资助') kv.push(['学费', '免学费']);
    if (s.religion) kv.push(['宗教', s.religion]);
    if (s.sponsor) kv.push(['办学团体', s.sponsor]);
    if (s.founded) kv.push(['创校', s.founded + ' 年']);
    if (s.through) kv.push(['联系中学', s.through]);
    if (s.bus) kv.push(['校车/保姆车', s.bus]);
    if (s.transport) kv.push(['交通', s.transport]);
    if (s.s1) kv.push(['中一收生', s.s1]);
    (s.admissions || []).forEach(function (a) {
      adDetail(a).forEach(function (r) { kv.push(['插班·' + r[0], r[1]]); });
      if (a.link) kv.push(['插班·链接', a.link]);
    });
    var html = '<article class="sch">';
    html += '<h3>' + esc(s.name) + adBadge(s) + bits.join('') + '</h3>';
    html += '<p class="addr">' + esc(s.district || '') + ' · ' + esc(s.address || '') + '</p>';
    if (contact.length) html += '<p class="contact">' + contact.join('') + '</p>';
    if (kv.length) {
      html += '<details><summary>详情</summary><div class="kv">';
      kv.forEach(function (r) {
        html += '<div><b>' + esc(r[0]) + '</b><span>' + esc(r[1]) + '</span></div>';
      });
      html += '</div></details>';
    }
    html += '</article>';
    return html;
  }
  function render() {
    var rows = DATA.filter(matched);
    countEl.textContent = '共 ' + rows.length + ' 所';
    document.getElementById('sbCount').textContent = rows.length + ' 所 ↓';
    filterBoard();
    var slice = rows.slice(0, state.shown);
    listEl.innerHTML = slice.length ? slice.map(card).join('') :
      '<div class="empty">没有符合条件的学校，换个关键词或区域试试</div>';
    if (rows.length > state.shown) {
      moreEl.hidden = false;
      moreEl.textContent = '加载更多（还有 ' + (rows.length - state.shown) + ' 所）';
    } else {
      moreEl.hidden = true;
    }
  }
  function filterBoard() {
    var cards = document.querySelectorAll('#board .ad');
    var shown = 0;
    cards.forEach(function (c) {
      var d = c.dataset;
      var hit = true;
      if (state.level && d.level !== state.level) hit = false;
      if (state.region && d.region !== state.region) hit = false;
      if (state.district && d.district !== state.district) hit = false;
      if (state.type && d.type !== state.type) hit = false;
      if (state.gender && d.gender !== state.gender) hit = false;
      if (state.band && d.band !== state.band) hit = false;
      if (state.net && d.net !== state.net) hit = false;
      if (state.q && (d.s || '').indexOf(state.q) === -1) hit = false;
      c.hidden = !hit;
      if (hit) shown++;
    });
    document.getElementById('boardCount').textContent = shown + ' 条 · 按截止日排序';
    document.getElementById('boardEmpty').hidden = shown > 0;
  }
  function jumpToList() {
    var sec = document.getElementById('listSec');
    if (sec.getBoundingClientRect().top > 60) sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function bindSeg(id, key) {
    var box = document.getElementById(id);
    box.addEventListener('click', function (e) {
      var btn = e.target.closest('button');
      if (!btn) return;
      box.querySelectorAll('button').forEach(function (b) { b.classList.remove('on'); });
      btn.classList.add('on');
      state[key] = btn.getAttribute('data-value') || '';
      if (key === 'level') {
        if (state.level !== 'primary') { state.net = ''; netSel.value = ''; }
        if (state.level !== 'secondary') { state.band = ''; resetSeg('band'); }
        syncVisible();
      }
      state.shown = PAGE;
      render();
      if (key !== 'level' && key !== 'region') jumpToList();
    });
  }
  function resetSeg(id) {
    var box = document.getElementById(id);
    box.querySelectorAll('button').forEach(function (b, i) { b.classList.toggle('on', i === 0); });
  }
  function syncVisible() {
    netSel.hidden = state.level !== 'primary';
    bandRow.hidden = state.level !== 'secondary';
  }
  bindSeg('level', 'level');
  bindSeg('region', 'region');
  bindSeg('gender', 'gender');
  bindSeg('types', 'type');
  bindSeg('band', 'band');
  document.getElementById('q').addEventListener('input', function (e) {
    state.q = e.target.value.trim().toLowerCase();
    state.shown = PAGE;
    render();
  });
  document.getElementById('q').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); jumpToList(); }
  });
  document.getElementById('sbCount').addEventListener('click', jumpToList);
  districtSel.addEventListener('change', function (e) {
    state.district = e.target.value;
    state.shown = PAGE;
    render();
    jumpToList();
  });
  netSel.addEventListener('change', function (e) {
    state.net = e.target.value;
    state.shown = PAGE;
    render();
    jumpToList();
  });
  document.getElementById('region').addEventListener('click', function (e) {
    if (!e.target.closest('button')) return;
    state.district = '';
    fillDistricts();
  });
  var onlyAd = document.getElementById('onlyAd');
  onlyAd.addEventListener('click', function () {
    state.onlyAd = !state.onlyAd;
    onlyAd.classList.toggle('on', state.onlyAd);
    state.shown = PAGE;
    render();
    jumpToList();
  });
  document.getElementById('reset').addEventListener('click', function () {
    state = { q: '', level: '', region: '', district: '', net: '', gender: '', type: '', band: '', onlyAd: false, shown: PAGE };
    document.getElementById('q').value = '';
    ['level', 'region', 'gender', 'types', 'band'].forEach(resetSeg);
    onlyAd.classList.remove('on');
    fillDistricts();
    fillNets();
    syncVisible();
    render();
  });
  moreEl.addEventListener('click', function () {
    state.shown += PAGE;
    render();
  });
  fillDistricts();
  fillNets();
  syncVisible();
  render();

  var floatBox = document.getElementById('floatBox');
  var floatPill = document.getElementById('floatPill');
  var dismissed = false;
  function updateFloat() {
    var show = window.scrollY > 240;
    floatBox.hidden = !show || dismissed;
    floatPill.hidden = !show || !dismissed;
  }
  window.addEventListener('scroll', updateFloat, { passive: true });
  document.getElementById('floatClose').addEventListener('click', function () {
    dismissed = true;
    updateFloat();
  });
  floatPill.addEventListener('click', function () {
    dismissed = false;
    updateFloat();
  });
  updateFloat();
})();
</script>
</body>
</html>
"""


def main():
    download(refresh="--refresh" in sys.argv)
    schools = build_schools()
    payload = json.loads((DATA / "admissions.json").read_text(encoding="utf-8"))
    bands = json.loads((DATA / "bands.json").read_text(encoding="utf-8"))["bands"]
    attach_bands(schools, bands)
    matched = attach_admissions(schools, payload)
    schools.sort(key=lambda s: (DISTRICTS.index(s.get("district")) if s.get("district") in DISTRICTS else 99,
                                s["level"] != "primary", s["name"]))
    (DATA / "schools.json").write_text(json.dumps(schools, ensure_ascii=False, indent=1), encoding="utf-8")
    page = render(schools, payload, matched)
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"学校 {len(schools)} 所；招生条目 {len(payload['items'])} 条；index.html {len(page)/1024:.0f} KB")


if __name__ == "__main__":
    main()
