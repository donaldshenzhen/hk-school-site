#!/usr/bin/env python3
"""把每日抓取的「强命中」结果自动收录进 data/admissions.json 并重建站点。

只收高置信条目，规则：
  1. 状态必须是「强命中」
  2. 不能带「疑似旧公告」提示
  3. 必须能解析出截止日，且落在 [今天-45 天, 今天+400 天]
  4. 该校站内已有一条未截止的记录时不再重复收录
  5. 同「校名 + 截止日」已存在则跳过

用法：
    python3 scripts/auto_publish.py              # 自动收录 + 重建
    python3 scripts/auto_publish.py --dry-run    # 只看会收哪些，不写文件
"""

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from merge_review import ADMISSIONS, merge, rebuild  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "data" / "crawl" / "candidates.json"

FULL_DATE = re.compile(r"(20\d{2})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})")
SHORT_DATE = re.compile(r"(?<![\d/])(\d{1,2})\s*月\s*(\d{1,2})\s*日")

PAST_TOLERANCE = 45   # 短日期推断年份时，早于 45 天的算下一年
FUTURE_LIMIT = 300    # 超过半年的日期多半是学年字段，不是截止日

APPLY_WORDS = ["申請", "申请", "報名", "报名", "招收", "招生", "遞交", "递交", "表格"]


def parse_dates(raw, today):
    """把「疑似日期」字段解析成 date 列表。短日期按今天推断年份。"""
    raw = raw or ""
    out, spans = [], []
    for m in FULL_DATE.finditer(raw):
        spans.append((m.start(), m.end()))
        try:
            out.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            continue
    for m in SHORT_DATE.finditer(raw):
        if any(a <= m.start() < b for a, b in spans):
            continue
        try:
            day = date(today.year, int(m.group(1)), int(m.group(2)))
        except ValueError:
            continue
        if day < today - timedelta(days=PAST_TOLERANCE):
            try:
                day = date(today.year + 1, int(m.group(1)), int(m.group(2)))
            except ValueError:
                continue
        out.append(day)
    return out


def pick_deadline(raw, today):
    """取合理区间内最晚的日期。只收还没截止的公告，过期的留给人工判断。"""
    hi = today + timedelta(days=FUTURE_LIMIT)
    ok = [d for d in parse_dates(raw, today) if today <= d <= hi]
    return max(ok).isoformat() if ok else ""


def live_schools(doc, today):
    """站内仍有未截止记录的学校，避免同一所学校叠多条。"""
    names = set()
    for item in doc["items"]:
        deadline = (item.get("deadline") or "").strip()
        if item.get("status") == "closed":
            continue
        if not deadline or deadline >= today.isoformat():
            names.add(item.get("match"))
    return names


def collect(today, max_add):
    if not CANDIDATES.exists():
        sys.exit(f"找不到 {CANDIDATES}，请先跑 crawl_admissions.py")
    rows = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    doc = json.loads(ADMISSIONS.read_text(encoding="utf-8"))
    live = live_schools(doc, today)

    picked, dropped = [], {"非强命中": 0, "旧公告": 0, "无可用截止日": 0,
                           "片段不明显": 0, "站内已有": 0}
    for r in rows:
        if r.get("状态") != "强命中":
            dropped["非强命中"] += 1
            continue
        if "旧公告" in (r.get("提示") or ""):
            dropped["旧公告"] += 1
            continue
        deadline = pick_deadline(r.get("疑似截止"), today)
        if not deadline:
            dropped["无可用截止日"] += 1
            continue
        snippet = r.get("片段") or ""
        if "插班" not in snippet or not any(w in snippet for w in APPLY_WORDS):
            dropped["片段不明显"] += 1
            continue
        name = (r.get("学校") or "").strip()
        if not name or name in live:
            dropped["站内已有"] += 1
            continue
        live.add(name)
        picked.append({
            "school": name,
            "level": "primary" if r.get("学段") == "小学" else "secondary",
            "grades": (r.get("年级") or "").strip(),
            "deadline": deadline,
            "link": (r.get("命中页") or r.get("官网") or "").strip(),
        })
    return picked[:max_add], dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max", type=int, default=60)
    args = ap.parse_args()

    today = date.today()
    picked, dropped = collect(today, args.max)
    print(f"候选池筛选：可收录 {len(picked)} 条，" +
          "，".join(f"{k} {v}" for k, v in dropped.items()))
    for e in picked[:15]:
        print(f"  + {e['school']}  截止 {e['deadline']}")
    if len(picked) > 15:
        print(f"  …… 其余 {len(picked) - 15} 条略")
    if args.dry_run:
        return

    added, skipped = merge(picked)
    print(f"实际新增 {added} 条，跳过 {len(skipped)} 条")
    for s in skipped[:10]:
        print("  -", s)

    doc = json.loads(ADMISSIONS.read_text(encoding="utf-8"))
    if added or doc.get("updated") != today.isoformat():
        doc["updated"] = today.isoformat()
        ADMISSIONS.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    rebuild()
    print(f"已重建 index.html，站内共 {len(doc['items'])} 条")


if __name__ == "__main__":
    main()
