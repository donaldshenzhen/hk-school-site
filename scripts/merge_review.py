#!/usr/bin/env python3
"""把复核页勾选的结果合并进 data/admissions.json，并重建站点。

单独使用：
    python3 scripts/merge_review.py                       # 读 data/crawl/reviewed.json
    python3 scripts/merge_review.py --file 某个文件.json

由 review_server.py 调用时只用 merge() 函数。
"""

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADMISSIONS = ROOT / "data" / "admissions.json"
DEFAULT_INPUT = ROOT / "data" / "crawl" / "reviewed.json"

DEFAULT_SUMMARY = "校方网页已列出插班资讯，细则、名额与考核方式以校方公布为准，递交前建议先致电校务处确认。"


def school_names():
    schools = json.loads((ROOT / "data" / "schools.json").read_text(encoding="utf-8"))
    return {s["name"] for s in schools}


def merge(entries):
    """返回 (新增条数, 跳过明细)。重复以「校名 + 截止日」判定。"""
    doc = json.loads(ADMISSIONS.read_text(encoding="utf-8"))
    items = doc["items"]
    names = school_names()
    seen = {(i.get("match"), i.get("deadline", "")) for i in items}

    added, skipped = 0, []
    for e in entries:
        name = (e.get("school") or "").strip()
        deadline = (e.get("deadline") or "").strip()
        if name not in names:
            skipped.append(f"{name or '(空)'}：校名与官方名录对不上")
            continue
        if (name, deadline) in seen:
            skipped.append(f"{name}：站内已有同一条")
            continue
        item = {
            "match": name,
            "level": e.get("level") or "",
            "kind": e.get("kind") or "插班",
            "grades": (e.get("grades") or "").strip(),
            "deadline": deadline,
            "apply": (e.get("apply") or "").strip(),
            "summary": (e.get("summary") or "").strip() or DEFAULT_SUMMARY,
            "exam": (e.get("exam") or "").strip(),
            "link": (e.get("link") or "").strip(),
            "verified": False,
        }
        items.append({k: v for k, v in item.items() if v != ""})
        seen.add((name, deadline))
        added += 1

    if added:
        doc["updated"] = date.today().isoformat()
        ADMISSIONS.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    return added, skipped


def rebuild():
    subprocess.run([sys.executable, str(ROOT / "build.py")], check=True,
                   stdout=subprocess.DEVNULL)


def total_items():
    return len(json.loads(ADMISSIONS.read_text(encoding="utf-8"))["items"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(DEFAULT_INPUT))
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        sys.exit(f"找不到 {path}")
    entries = json.loads(path.read_text(encoding="utf-8"))
    added, skipped = merge(entries)
    print(f"新增 {added} 条，跳过 {len(skipped)} 条")
    for s in skipped[:20]:
        print("  -", s)
    if added and not args.no_build:
        rebuild()
        print(f"已重建 index.html，站内招生条目共 {total_items()} 条")


if __name__ == "__main__":
    main()
