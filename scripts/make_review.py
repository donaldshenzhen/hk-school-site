#!/usr/bin/env python3
"""把抓取结果做成本地复核页：逐条看、勾选、导出可直接贴进 admissions.json 的 JSON。

用法：python3 scripts/make_review.py
产物：data/crawl/review.html（双击打开）
"""

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "crawl" / "candidates.csv"
OUT = ROOT / "data" / "crawl" / "review.html"

MONTHS = re.compile(r"(20\d{2})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})")
DMY = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(20\d{2})")


def to_iso(dates, year_hint):
    """把「2026年12月21日」「10/12/2026」这类写法转成 YYYY-MM-DD。"""
    for d in dates.split(" / "):
        m = MONTHS.search(d)
        if m:
            y, mo, dd = m.groups()
            return f"{y}-{int(mo):02d}-{int(dd):02d}"
        m = DMY.search(d)
        if m:
            dd, mo, y = m.groups()
            return f"{y}-{int(mo):02d}-{int(dd):02d}"
    return ""


def main():
    rows = [r for r in csv.DictReader(SRC.open(encoding="utf-8-sig"))
            if r["状态"] in ("强命中", "PDF待看")]
    adm = ROOT / "data" / "admissions.json"
    have = set()
    if adm.exists():
        for i in json.loads(adm.read_text(encoding="utf-8"))["items"]:
            have.add((i.get("match"), i.get("deadline", "")))
    items = []
    for r in rows:
        deadline = to_iso(r["疑似日期"], "")
        items.append({
            "school": r["学校"],
            "level": "primary" if r["学段"] == "小学" else "secondary",
            "grades": r["年级"],
            "deadline": deadline,
            "page": r["命中页"],
            "site": r["官网"],
            "phone": r["电话"],
            "hint": r["提示"],
            "snippet": r["片段"],
            "dates": r["疑似日期"],
            "exists": (r["学校"], deadline) in have,
        })

    OUT.write_text(TEMPLATE.replace("__DATA__", json.dumps(items, ensure_ascii=False)),
                   encoding="utf-8")
    print(f"复核页：{OUT}（{len(items)} 条）")


TEMPLATE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>插班信息复核</title>
<style>
:root{--ink:#111827;--mut:#6b7280;--line:#e5e7eb;--acc:#1d4ed8;--bg:#f6f7f9}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
header{background:#fff;border-bottom:1px solid var(--line);padding:12px 18px;
 position:sticky;top:0;z-index:9;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
h1{font-size:15px;margin:0 auto 0 0}
button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:7px;
 padding:5px 11px;cursor:pointer;color:var(--ink)}
button.on{background:var(--acc);border-color:var(--acc);color:#fff}
main{max-width:1000px;margin:0 auto;padding:14px}
.item{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:10px}
.item.sel{border-color:#22c55e;box-shadow:0 0 0 2px #dcfce7}
.top{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.name{font-weight:600;font-size:15px}
.tag{font-size:11px;color:var(--mut);border:1px solid var(--line);border-radius:5px;padding:1px 6px}
.date{color:var(--acc);font-weight:600}
.snip{color:var(--mut);font-size:13px;margin:6px 0}
.links a{font-size:12px;color:var(--acc);margin-right:12px}
.pick{margin-left:auto;display:flex;gap:8px}
textarea{width:100%;height:220px;font:12px/1.5 ui-monospace,Menlo,monospace;
 border:1px solid var(--line);border-radius:8px;padding:10px;background:#fff}
.foot{position:sticky;bottom:0;background:#fff;border-top:1px solid var(--line);
 padding:12px 18px;margin-top:14px}
.hint{color:var(--mut);font-size:12px;margin:4px 0 8px}
</style></head><body>
<header>
  <h1>插班信息复核 <span style="color:var(--mut);font-weight:400;font-size:12px" id="stat"></span></h1>
  <button data-f="all" class="on">全部</button>
  <button data-f="primary">小学</button>
  <button data-f="secondary">中学</button>
  <button data-f="dated">有日期</button>
</header>
<main id="list"></main>
<div class="foot">
  <div class="hint">勾选「收录」→ 点「保存并重建站点」，会写入 data/admissions.json 并自动重生成 index.html。</div>
  <textarea id="out" readonly placeholder="还没有勾选任何学校"></textarea>
  <div style="margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
    <button id="save" style="background:var(--acc);border-color:var(--acc);color:#fff">保存并重建站点</button>
    <button id="copy">复制 JSON</button>
    <span id="msg" style="font-size:12px;color:var(--mut)"></span>
  </div>
</div>
<script>
var DATA = __DATA__;
var sel = {}, filter = 'all';
function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function render(){
  var list = document.getElementById('list'), html = '';
  DATA.forEach(function(d,i){
    if (filter==='primary' && d.level!=='primary') return;
    if (filter==='secondary' && d.level!=='secondary') return;
    if (filter==='dated' && !d.deadline) return;
    html += '<div class="item'+(sel[i]?' sel':'')+(d.exists?' dup':'')+'">'+
      '<div class="top"><span class="name">'+esc(d.school)+'</span>'+
      '<span class="tag">'+(d.level==='primary'?'小学':'中学')+'</span>'+
      (d.grades?'<span class="tag">'+esc(d.grades)+'</span>':'')+
      (d.deadline?'<span class="date">'+d.deadline+'</span>':'')+
      (d.exists?'<span class="tag" style="color:#15803d;border-color:#86efac">已在站内</span>':'')+
      (d.hint?'<span class="tag" style="color:#b45309;border-color:#fcd34d">'+esc(d.hint)+'</span>':'')+
      '<span class="pick"><button data-i="'+i+'"'+(d.exists?' disabled style="opacity:.5"':'')+'>'+
      (d.exists?'已在站内':(sel[i]?'✓ 已收录':'收录'))+'</button></span></div>'+
      (d.snippet?'<div class="snip">'+esc(d.snippet)+'</div>':'')+
      '<div class="links"><a href="'+esc(d.page||d.site)+'" target="_blank">打开命中页</a>'+
      '<a href="'+esc(d.site)+'" target="_blank">学校官网</a>'+
      (d.phone?'<span style="font-size:12px;color:var(--mut)">☎ '+esc(d.phone)+'</span>':'')+
      '</div></div>';
  });
  list.innerHTML = html;
  var n = Object.keys(sel).length;
  document.getElementById('stat').textContent = n + ' / ' + DATA.length + ' 已收录';
  var arr = Object.keys(sel).map(function(i){
    var d = DATA[i];
    return {school:d.school, level:d.level, kind:'插班', grades:d.grades, deadline:d.deadline,
            apply:'', summary:'', exam:'', link:d.page||d.site, verified:false};
  });
  document.getElementById('out').value = arr.length ? JSON.stringify(arr, null, 2) : '';
}
document.addEventListener('click', function(e){
  var b = e.target.closest('button'); if(!b) return;
  if (b.dataset.f){ filter = b.dataset.f;
    document.querySelectorAll('header button').forEach(function(x){x.classList.toggle('on', x===b)});
    render(); return; }
  if (b.dataset.i !== undefined){ var i = b.dataset.i;
    if (sel[i]) delete sel[i]; else sel[i] = 1; render(); return; }
  if (b.id==='copy'){ var t = document.getElementById('out');
    t.select(); document.execCommand('copy');
    document.getElementById('msg').textContent = '已复制'; return; }
  if (b.id==='save'){ save(); }
});
function payload(){
  return Object.keys(sel).map(function(i){
    var d = DATA[i];
    return {school:d.school, level:d.level, kind:'插班', grades:d.grades, deadline:d.deadline,
            apply:'', summary:'', exam:'', link:d.page||d.site, verified:false};
  });
}
function save(){
  var keys = Object.keys(sel), arr = payload(), msg = document.getElementById('msg');
  if (!arr.length){ msg.textContent = '还没有勾选任何学校'; return; }
  msg.textContent = '保存中…';
  fetch('save', {method:'POST', headers:{'Content-Type':'application/json'},
                 body:JSON.stringify(arr)})
    .then(function(r){ if(!r.ok) throw new Error(r.status); return r.json(); })
    .then(function(res){
      keys.forEach(function(i){ DATA[i].exists = true; });
      sel = {};
      render();
      msg.textContent = '已保存：新增 '+res.added+' 条，站内共 '+res.total+' 条，index.html 已重建';
    })
    .catch(function(){
      msg.textContent = '保存失败：请用 python3 scripts/review_server.py 启动后再操作';
    });
}
render();
</script></body></html>
"""


if __name__ == "__main__":
    main()
