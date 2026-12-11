#!/usr/bin/env python3
"""本地复核服务：打开复核页 → 勾选 → 点「保存并重建站点」→ 自动写库并重生成 index.html。

用法：
    python3 scripts/review_server.py          # 默认 http://127.0.0.1:8766

流程结束后停掉终端即可；站点本身仍是静态单文件，不依赖这个服务。
"""

import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_review  # noqa: E402
import merge_review  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REVIEWED = ROOT / "data" / "crawl" / "reviewed.json"
PORT = 8766


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path in ("/", "/review.html", "/index.html"):
            make_review.main()  # 每次访问都按最新数据重新生成
            body = (ROOT / "data" / "crawl" / "review.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/save":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            entries = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self.send_error(400, "bad json")
            return

        REVIEWED.parent.mkdir(parents=True, exist_ok=True)
        REVIEWED.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
        added, skipped = merge_review.merge(entries)
        if added:
            merge_review.rebuild()

        payload = json.dumps({
            "added": added,
            "skipped": skipped[:10],
            "total": merge_review.total_items(),
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main():
    make_review.main()
    url = f"http://127.0.0.1:{PORT}/"
    print(f"复核服务已启动：{url}\n  · 勾选后点「保存并重建站点」即写入 data/admissions.json 并重生成 index.html")
    print("  · 站点预览仍是 http://127.0.0.1:8765/index.html（如果另一个服务还开着）")
    print("  · Ctrl+C 结束")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
