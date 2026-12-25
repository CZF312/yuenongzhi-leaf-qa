"""Local-only HTTP interface. Uploaded images are processed in memory."""

import argparse
import base64
import json
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from PIL import Image
from leaf import BANK, QUESTION, ROOT, X, encode, review

SUMMARY = json.loads((ROOT / "results/summary.json").read_text(encoding="utf8"))
STRESS = json.loads((ROOT / "results/stress.json").read_text(encoding="utf8"))
SAMPLES = [int(i) for i in X["queries"]]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "web"), **kwargs)

    def reply(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path == "/info":
            self.reply(
                dict(bank=BANK, examples=SAMPLES, question=QUESTION, summary=SUMMARY, stress=STRESS)
            )
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/review":
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 12000000:
                return self.reply({"error": "请求过大或为空。"}, 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            question = data.get("question", QUESTION)
            if not isinstance(question, str) or not 0 < len(question.strip()) <= 180:
                return self.reply({"error": "请填写 1 至 180 字的问题。"}, 400)
            observation = data.get("observation", "")
            if observation not in ("", "unknown") and observation not in BANK:
                raise ValueError
            if data.get("photo"):
                feature = encode(base64.b64decode(data["photo"], validate=True))
                truth = ""
            else:
                sample = int(data["sample"])
                if sample not in SAMPLES:
                    raise ValueError
                feature = X["clean"][sample]
                truth = str(X["label"][sample])
            result = review(
                feature, question.strip(), bool(data.get("blur")), SUMMARY["threshold"], observation
            )
            self.reply(dict(result, truth=truth))
        except (ValueError, TypeError, KeyError, OSError, Image.DecompressionBombError):
            self.reply({"error": "图片或输入无效，请重新选择后重试。"}, 400)
        except Exception as exc:
            print(type(exc).__name__, str(exc), file=sys.stderr)
            self.reply({"error": "推理失败，请检查模型文件及运行窗口。"}, 500)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8876)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{args.port}"
        print(url, flush=True)
        if args.open:
            threading.Timer(0.4, webbrowser.open, args=[url]).start()
        server.serve_forever()
