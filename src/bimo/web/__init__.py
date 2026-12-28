"""Loopback-only preview. No downloads or external assets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import webbrowser

from ..errors import BimoError
from ..result import Result


def _fields(raw, allowed):
    if set(raw) - allowed:
        raise BimoError("请求允许的参数为 " + "、".join(sorted(allowed)))


def _style(pen, raw):
    op = raw.get("operation", "explore")
    space = pen.style
    if op == "explore":
        _fields(raw, {"operation", "seed", "amount", "style"})
        origin = space.resolve(raw["style"]) if "style" in raw else pen.get_style()
        v = pen.explore(origin=origin, seed=raw.get("seed"), amount=raw.get("amount"))
    elif op == "mix":
        _fields(raw, {"operation", "points", "weights"})
        v = space.mix(raw.get("points"), raw.get("weights"))
    elif op == "interpolate":
        _fields(raw, {"operation", "a", "b", "t"})
        v = space.interpolate(raw.get("a"), raw.get("b"), raw.get("t", 0.5))
    elif op == "distance":
        _fields(raw, {"operation", "a", "b"})
        return {"distance": space.distance(raw.get("a"), raw.get("b"))}
    else:
        raise BimoError("未知风格操作")
    return {"vector": v}


class Demo(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def local(self):
        base = 'http://'+self.server.expected
        return (self.headers.get('Host') == self.server.expected and
                self.headers.get('Origin', base) == base)

    def reply(self, status, payload, kind='application/json; charset=utf-8'):
        body = payload if isinstance(payload, bytes) else json.dumps(
            payload, ensure_ascii=False, allow_nan=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, code, message):
        self.reply(status, BimoError(message, code=code).as_dict())

    def do_GET(self):
        if not self.local():
            return self.fail(403, "forbidden", "仅允许本机同源请求")
        if self.path == '/':
            return self.reply(200, self.server.page, 'text/html; charset=utf-8')
        if self.path == '/style':
            pen = self.server.pen
            point = pen.get_style()
            return self.reply(200, {'name': pen.style.name(point), 'vector': point,
                                    'structure': all(pen.assets.available(k) for k in ('symbols', 'structure'))})
        if self.path == '/favicon.ico':
            return self.reply(204, b'')
        self.fail(404, "not_found", "未知接口")

    def do_POST(self):
        if not self.local():
            return self.fail(403, "forbidden", "仅允许本机同源请求")
        if self.path not in ('/style', '/write', '/layout'):
            return self.fail(404, "not_found", "未知接口")
        if self.headers.get_content_type() != 'application/json':
            return self.fail(415, "unsupported_media_type", "请使用 application/json")
        try:
            n = int(self.headers.get('Content-Length', '0'))
            limit = 32768 if self.path == "/style" else 2 * 1024 * 1024
            if not 1 <= n <= limit:
                raise BimoError(f"请求应在 1 至 {limit} 字节以内", code="invalid_size")
            raw = json.loads(self.rfile.read(n))
            if not isinstance(raw, dict):
                raise BimoError('请提供 JSON 对象')
            pen = self.server.pen
            if self.path == '/style':
                return self.reply(200, _style(pen, raw))
            if self.path == "/layout":
                _fields(raw, {"record", "layout"})
                rec = raw.get("record")
                if not isinstance(rec, dict) or not isinstance(rec.get("glyphs"), list) or len(rec["glyphs"]) > 16:
                    raise BimoError("请提供 1 到 16 个单元的完整记录", code="invalid_record")
                saved = Result.from_dict(rec)
                result = saved.layout(raw["layout"]) if raw.get("layout") is not None else saved
                return self.reply(200, result.to_dict())
            _fields(raw, {"text", "style", "map_punctuation", "continuous", "prefix", "partial", "layout"})
            style = pen.style.resolve(raw["style"]) if "style" in raw else None
            result = pen.write(raw.get("text"), style=style, max_glyphs=16,
                               continuous=raw.get("continuous"), layout=raw.get("layout"),
                               prefix=raw.get("prefix"), partial=raw.get("partial"),
                               map_punctuation=raw.get("map_punctuation"))
            self.reply(200, result.to_dict())
        except BimoError as exc:
            self.reply(400, exc.as_dict())
        except RecursionError:
            self.fail(400, "invalid_request", "输入嵌套过深")
        except (ValueError, OverflowError):
            self.fail(400, "invalid_request", "无效的请求长度或 JSON")


def server(pen, port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Demo)
    srv.expected = "127.0.0.1:" + str(srv.server_port)
    srv.page = Path(__file__).with_name("index.html").read_bytes()
    srv.pen = pen
    return srv


def serve(pen, port=0, browser=True):
    with server(pen, port) as srv:
        url = "http://" + srv.expected + "/"
        print(url, flush=True)
        print("Bimo 仅在本机运行，按 Ctrl+C 结束。", flush=True)
        if browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
