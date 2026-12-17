#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""班迹 ClassTrace · 本机 HTTP 中转接口网关（gateway.py）

作用：四个外部平台（QQ 群相册 / 智慧团建 / PU 口袋校园 / 学校 OA）在本机没有公开读取接口，
本服务把已归档到项目 data/gateway/ 的学校系统 / 平台数据以标准 JSON 接口提供，供 server.py
的「对接平台 → HTTP 中转接口」真实调用（带 Token 校验）。

启动：
  - 随 server.py 一起启动（默认 127.0.0.1:8770，占用时跳过）；
  - 或单独运行：python gateway.py
环境变量：
  CLASSTRACE_GATEWAY_HOST（默认 127.0.0.1）
  CLASSTRACE_GATEWAY_PORT（默认 8770）
  CLASSTRACE_GATEWAY_TOKEN（默认 classtrace-local-gateway-token，与 server.py 保持一致）
  CLASSTRACE_GATEWAY_DATA（默认 app/data/gateway）

接口（均需请求头 Authorization: Bearer <token> 或 X-Gateway-Token）：
  GET /health                           健康检查
  GET /api/qq-album                     群相册待导入照片列表（含 image_url）
  GET /api/qq-album/images/<file>       照片原图（JPEG）
  GET /api/zhihui/league-records        智慧团建团务记录
  GET /api/pu/pu-records                PU 口袋校园第二课堂记录
  GET /api/oa/notices                   学校 OA 通知
"""
import json
import os
import re
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
GATEWAY_HOST = os.environ.get("CLASSTRACE_GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.environ.get("CLASSTRACE_GATEWAY_PORT", "8770"))
GATEWAY_TOKEN = os.environ.get("CLASSTRACE_GATEWAY_TOKEN", "classtrace-local-gateway-token")
GATEWAY_DATA = os.environ.get("CLASSTRACE_GATEWAY_DATA") or os.path.join(os.environ.get("CLASSTRACE_DATA") or os.path.join(BASE, "data"), "gateway")

DATA_FILES = {
    "/api/qq-album": "qq_album.json",
    "/api/zhihui/league-records": "zhihui_league.json",
    "/api/pu/pu-records": "pu_records.json",
    "/api/oa/notices": "oa_notices.json",
}
IMG_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def _load(name):
    fp = os.path.join(GATEWAY_DATA, name)
    with open(fp, "r", encoding="utf-8") as f:
        return json.load(f)


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "ClassTraceGateway/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[gateway %s] %s\n" % (datetime.now().strftime("%H:%M:%S"), fmt % args))

    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _authorized(self, query):
        auth = self.headers.get("Authorization") or ""
        tok = ""
        if auth.lower().startswith("bearer "):
            tok = auth[7:].strip()
        if not tok:
            tok = (self.headers.get("X-Gateway-Token") or "").strip()
        if not tok:
            tok = (query.get("token", [""])[0] or "").strip()
        return bool(tok) and tok == GATEWAY_TOKEN

    def do_GET(self):
        u = urlparse(self.path)
        path, query = u.path, parse_qs(u.query)
        if not self._authorized(query):
            self._send(401, {"code": "UNAUTHORIZED", "message": "缺少或无效的接口令牌（Authorization: Bearer <token>）"})
            return
        if path in ("/health", "/api/health"):
            self._send(200, {"ok": True, "service": "classtrace-gateway", "version": "1.0",
                             "routes": sorted(list(DATA_FILES.keys()) + ["/api/qq-album/images/<file>", "/health"]),
                             "time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")})
            return
        if path in DATA_FILES:
            try:
                data = _load(DATA_FILES[path])
            except Exception as e:
                self._send(500, {"code": "DATA_ERROR", "message": "网关数据读取失败：%s" % str(e)[:120]})
                return
            items = data.get("items", []) if isinstance(data, dict) else data
            self._send(200, {"code": "OK", "source": data.get("source", "") if isinstance(data, dict) else "",
                             "count": len(items) if isinstance(items, list) else 0, "items": items})
            return
        m = re.match(r"^/api/qq-album/images/([A-Za-z0-9_.\-]+)$", path)
        if m:
            name = os.path.basename(m.group(1))
            ext = os.path.splitext(name)[1].lower()
            fp = os.path.normpath(os.path.join(GATEWAY_DATA, "images", name))
            root = os.path.normpath(os.path.join(GATEWAY_DATA, "images"))
            if ext not in IMG_TYPES or not fp.startswith(root + os.sep) or not os.path.isfile(fp):
                self._send(404, {"code": "NOT_FOUND", "message": "图片不存在"})
                return
            with open(fp, "rb") as f:
                blob = f.read()
            self._send(200, blob, IMG_TYPES[ext])
            return
        self._send(404, {"code": "NOT_FOUND", "message": "网关接口不存在：%s" % path})

    def do_POST(self):
        self._send(405, {"code": "METHOD_NOT_ALLOWED", "message": "本机中转接口网关仅支持 GET 读取"})


class GatewayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_background():
    """后台线程启动网关；端口被占用（例如网关已由其它进程启动）时返回 None。"""
    try:
        srv = GatewayServer((GATEWAY_HOST, GATEWAY_PORT), GatewayHandler)
    except OSError as e:
        sys.stderr.write("[gateway] 端口 %s:%d 未绑定（%s），如已有网关进程在运行则直接复用。\n" % (GATEWAY_HOST, GATEWAY_PORT, e))
        return None
    th = threading.Thread(target=srv.serve_forever, name="classtrace-gateway", daemon=True)
    th.start()
    return srv


def main():
    try:
        srv = GatewayServer((GATEWAY_HOST, GATEWAY_PORT), GatewayHandler)
    except OSError as e:
        print("启动失败：%s:%d 无法绑定（%s）" % (GATEWAY_HOST, GATEWAY_PORT, e))
        return 1
    print("班迹本机中转接口网关已启动： http://%s:%d" % (GATEWAY_HOST, GATEWAY_PORT))
    print("数据目录：%s（QQ 群相册 / 智慧团建 / PU 口袋校园 / 学校 OA）" % GATEWAY_DATA)
    print("鉴权：Authorization: Bearer <CLASSTRACE_GATEWAY_TOKEN>")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
