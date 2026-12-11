#!/usr/bin/env python3
"""扫描全港中小学官网，找出疑似「插班 / 收生」页面，输出待人工复核清单。

用法：
    python3 scripts/crawl_admissions.py                # 全量 943 所
    python3 scripts/crawl_admissions.py --limit 30     # 先跑 30 所试水
    python3 scripts/crawl_admissions.py --workers 12

输出：
    data/crawl/candidates.csv    待复核清单（Excel 可直接打开）
    data/crawl/candidates.json   同上，程序用
    data/crawl/run.log           抓取流水
"""

import argparse
import csv
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "crawl"

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# 链接文字/地址里出现这些词，认为可能是招生页
LINK_WORDS = ["插班", "入學", "入学", "招生", "收生", "申請", "申请", "學位", "学位",
              "叩門", "叩门", "admission", "apply", "enrol", "transfer", "新生"]

# 页面正文命中这些词，才算候选
PAGE_WORDS = ["插班", "學位空缺", "学位空缺", "學額", "学额", "招收", "收生", "叩門", "叩门",
              "入學申請", "入学申请", "轉校", "转校", "截止"]

GRADE_RE = re.compile(r"(中[一二三四五六]|小[一二三四五六]|P[1-6]|S[1-6]|K[1-3])")
DATE_RE = re.compile(r"(20\d{2}\s*[-/年.]\s*\d{1,2}\s*[-/月.]\s*\d{1,2}\s*日?)")
SHORT_DATE_RE = re.compile(r"(?<![\d/])(\d{1,2}\s*月\s*\d{1,2}\s*日)")
TAG_RE = re.compile(r"<[^>]+>")
LINK_RE = re.compile(r'<a\b[^>]*href=["\']?([^"\'>\s]+)["\']?[^>]*>(.*?)</a>', re.I | re.S)
STRIP_RE = re.compile(r"<(script|style|noscript)\b.*?</\1>", re.I | re.S)

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def fetch(url, timeout=12):
    """返回 (状态码, 正文, 最终地址)。失败时状态码为错误描述。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.8,*/*;q=0.5",
        "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            raw = resp.read(3_000_000)
            charset = resp.headers.get_content_charset() or ""
            return resp.status, decode(raw, charset), resp.geturl()
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}", "", url
    except urllib.error.URLError as e:
        return f"ERR {e.reason}"[:80], "", url
    except Exception as e:  # 超时、连接重置等
        return f"ERR {type(e).__name__}"[:80], "", url


def decode(raw, charset):
    """港校老站常见 Big5，逐种试，取乱码最少的结果。"""
    best, best_bad = "", 10 ** 9
    for enc in [charset, "utf-8", "big5", "big5hkscs", "latin-1"]:
        if not enc:
            continue
        try:
            text = raw.decode(enc, errors="replace")
        except LookupError:
            continue
        bad = text.count("\ufffd")
        if bad < best_bad:
            best, best_bad = text, bad
        if bad == 0:
            break
    return best


def plain(html_text):
    text = STRIP_RE.sub(" ", html_text)
    text = TAG_RE.sub(" ", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    return re.sub(r"\s+", " ", text)


def candidate_links(base, html_text):
    """从首页里挑出最像招生页的 3 条链接。"""
    hits = []
    for href, label in LINK_RE.findall(html_text):
        if href.startswith(("javascript:", "mailto:", "#")):
            continue
        text = plain(label)[:60]
        target = (text + " " + href).lower()
        score = sum(2 if w in target else 0 for w in LINK_WORDS)
        if "插班" in target:
            score += 6
        if score:
            hits.append((score, urllib.parse.urljoin(base, href), text))
    hits.sort(key=lambda x: -x[0])
    seen, out = set(), []
    for _, url, text in hits:
        if url not in seen:
            seen.add(url)
            out.append((url, text))
        if len(out) >= 3:
            break
    return out


STRONG_WORDS = ["截止", "學位空缺", "学位空缺", "招收", "招生", "申請表", "申请表格", "報名", "报名", "遞交", "递交"]


YEAR_RE = re.compile(r"20\d{2}")


def scan_page(text, keywords=PAGE_WORDS):
    """给页面打分：导航菜单里的「插班生」链接不算，必须有日期/空缺/年级同现。"""
    found = [w for w in keywords if w in text]
    if not found:
        return None
    dates = []
    for m in DATE_RE.findall(text) + SHORT_DATE_RE.findall(text):
        d = re.sub(r"\s+", "", m)
        if d not in dates:
            dates.append(d)
    grades = sorted(set(GRADE_RE.findall(text)))

    snippet, best, years, strong = "", -1, [], False
    for m in re.finditer("插班", text):
        i = m.start()
        win = text[max(0, i - 120): i + 180]
        has_date = bool(DATE_RE.search(win) or SHORT_DATE_RE.search(win))
        has_vac = any(w in win for w in ["學位空缺", "学位空缺", "學額", "學额", "尚餘", "尚余"])
        has_apply = any(w in win for w in ["招收", "招生", "申請表", "申请表格", "表格", "遞交", "递交", "報名", "报名", "截止"])
        score = (3 if has_date else 0) + (2 if has_vac else 0) + (1 if has_apply else 0) \
                + (1 if GRADE_RE.search(win) else 0)
        if score > best:
            best, snippet = score, win
            years = sorted(set(YEAR_RE.findall(win)))
            strong = has_vac or (has_date and has_apply)
    if best < 0:
        i = min(text.find(w) for w in found if text.find(w) >= 0)
        snippet, best = text[max(0, i - 90): i + 150], 0

    hint = ""
    if years and max(int(y) for y in years) < datetime.now().year:
        hint = f"疑似旧公告（{'/'.join(years)}）"

    return {"words": found[:6], "dates": dates[:4], "grades": grades[:6],
            "snippet": snippet, "strong": strong, "hint": hint,
            "years": years[-2:]}


def crawl_school(school):
    site = (school.get("site") or "").strip()
    row = {
        "状态": "", "学校": school["name"], "学段": "小学" if school["level"] == "primary" else "中学",
        "区域": school.get("district", ""), "类别": school.get("type", ""), "电话": school.get("phone", ""),
        "官网": site, "命中页": "", "命中词": "", "疑似日期": "", "年级": "", "片段": "",
        "提示": "", "抓取时间": "",
    }
    if not site:
        row["状态"] = "无官网"
        return row
    status, html_text, final = fetch(site)
    row["官网"] = final or site
    if status != 200 or not html_text:
        row["状态"] = f"打不开 {status}"
        return row

    best = None
    for url, label in candidate_links(final or site, html_text):
        if url.lower().endswith(".pdf"):
            info = {"words": ["PDF"], "dates": [], "grades": [], "snippet": label, "strong": False}
            row.update({"命中页": url, "状态": "PDF待看"})
            if not best:
                best = info
            continue
        st2, page, _ = fetch(url)
        if st2 != 200 or not page:
            continue
        info = scan_page(plain(page))
        if info and (not best or info["strong"] or len(info["words"]) > len(best["words"])):
            best = info
            best["url"] = url
            row["命中页"] = url
        if best and best.get("strong"):
            break

    if not best or not best.get("strong"):
        home = scan_page(plain(html_text))
        if home and (not best or home["strong"]):
            best = home
            best["url"] = final or site
            row["命中页"] = best["url"]

    if not best:
        row["状态"] = "未发现招生页"
        return row
    row.update({
        "状态": "强命中" if best.get("strong") else "待看",
        "命中词": "、".join(best["words"]),
        "疑似日期": " / ".join(best["dates"]),
        "年级": " ".join(best["grades"]),
        "片段": best["snippet"][:260],
        "提示": best.get("hint", ""),
        "抓取时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    if row["状态"] == "强命中" and not row["命中页"]:
        row["命中页"] = final or site
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--only", default="", help="只跑名字含该词的学校")
    args = ap.parse_args()

    schools = json.loads((ROOT / "data" / "schools.json").read_text(encoding="utf-8"))
    if args.only:
        schools = [s for s in schools if args.only in s["name"]]
    if args.limit:
        schools = schools[: args.limit]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.time()
    rows, done = [], 0
    print(f"开始扫描 {len(schools)} 所学校，并发 {args.workers}", flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(crawl_school, s): s for s in schools}
        for fut in as_completed(futures):
            done += 1
            try:
                row = fut.result()
            except Exception as e:
                s = futures[fut]
                row = {"状态": f"异常 {type(e).__name__}", "学校": s["name"], "学段": "", "区域": "",
                       "类别": "", "电话": s.get("phone", ""), "官网": s.get("site", ""), "命中页": "",
                       "命中词": "", "疑似日期": "", "年级": "", "片段": "", "抓取时间": ""}
            rows.append(row)
            if done % 20 == 0 or done == len(schools):
                hits = sum(1 for r in rows if r["状态"] in ("强命中", "PDF待看", "待看"))
                print(f"  进度 {done}/{len(schools)}  有线索 {hits}  用时 {int(time.time() - started)}s", flush=True)

    order = {"强命中": 0, "PDF待看": 1, "待看": 2}
    rows.sort(key=lambda r: (order.get(r["状态"], 9), r["学校"]))

    fields = ["状态", "学校", "学段", "区域", "类别", "电话", "官网", "命中页", "命中词", "疑似日期", "年级", "片段", "提示", "抓取时间"]
    csv_path = OUT_DIR / "candidates.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    (OUT_DIR / "candidates.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    strong = sum(1 for r in rows if r["状态"] == "强命中")
    weak = sum(1 for r in rows if r["状态"] == "待看")
    pdfs = sum(1 for r in rows if r["状态"] == "PDF待看")
    print(f"\n完成：{len(rows)} 所，强命中 {strong} 所，PDF待看 {pdfs} 所，待看 {weak} 所，"
          f"用时 {int(time.time() - started)}s\n清单：{csv_path}", flush=True)


if __name__ == "__main__":
    main()
