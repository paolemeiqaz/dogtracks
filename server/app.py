"""HTTP API：小狗撒尿联机服务器入口。

    python server/app.py --host 0.0.0.0 --port 8765 --db server/data/server.db

接口（全部 JSON，除注册外都要 `Authorization: Bearer <token>`）：
    POST /api/register          {name?, color?} -> {token, sync}
    POST /api/session/start     -> {user}
    POST /api/fix               {lat, lon, accuracy} -> {sync}
    GET  /api/sync              -> {sync}
    GET  /api/nearby            -> {nearby}
    POST /api/territory         {kind:"loop", points:[[lat,lon],...]} -> {territory, sync}
    POST /api/pee               {lat, lon} -> {territory, sync}
    PUT  /api/me                {name?, color?} -> {sync}
    POST /api/duel/challenge    {target_id} -> {duel}
    POST /api/duel/respond      {duel_id, accept} -> {duel, sync}
    GET  /api/duel/<id>         -> {duel_id, status, result?}
    GET  /api/health            -> {ok: true}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import rules  # noqa: E402
from server.db import Store  # noqa: E402

MAX_BODY = 256 * 1024


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "DogTracksServer/0.1"
    store: Store

    # ------------------------------------------------------------ 基础
    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise rules.ApiError("请求体太大", 413)
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise rules.ApiError("JSON 格式错误")
        if not isinstance(data, dict):
            raise rules.ApiError("请求体必须是 JSON 对象")
        return data

    def _auth(self):
        header = self.headers.get("Authorization") or ""
        token = header[7:].strip() if header.startswith("Bearer ") else ""
        user = rules.user_by_token(self.store, token)
        if user is None:
            raise rules.ApiError("未登录或登录已失效", 401)
        return user

    def _query(self):
        return parse_qs(urlparse(self.path).query)

    # ------------------------------------------------------------ 路由
    def do_OPTIONS(self):
        self._send(204, {})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def _dispatch(self, method: str):
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            if path == "/api/health" and method == "GET":
                return self._send(200, {"ok": True, "time": rules.now_ts()})

            if path == "/api/register" and method == "POST":
                return self._register()

            user = self._auth()

            if path == "/api/session/start" and method == "POST":
                with self.store.lock:
                    user = rules.reset_session(self.store, user)
                return self._send(200, {"user": rules.sync_payload(self.store, user)["user"]})

            if path == "/api/fix" and method == "POST":
                data = self._read_json()
                with self.store.lock:
                    user = rules.apply_fix(self.store, user, data.get("lat"), data.get("lon"),
                                           data.get("accuracy"), rules.now_ts())
                    payload = rules.sync_payload(self.store, user)
                return self._send(200, {"sync": payload})

            if path == "/api/sync" and method == "GET":
                with self.store.lock:
                    payload = rules.sync_payload(self.store, user)
                return self._send(200, {"sync": payload})

            if path == "/api/nearby" and method == "GET":
                query = self._query()
                lat = float((query.get("lat") or [user.get("lat") or 0])[0])
                lon = float((query.get("lon") or [user.get("lon") or 0])[0])
                with self.store.lock:
                    nearby = rules.nearby_users(self.store, user, lat, lon, rules.now_ts())
                return self._send(200, {"nearby": nearby})

            if path == "/api/territory" and method == "POST":
                data = self._read_json()
                if data.get("kind", "loop") != "loop":
                    raise rules.ApiError("请用 /api/pee 撒尿")
                with self.store.lock:
                    territory = rules.create_loop(self.store, user, data.get("points"),
                                                  rules.now_ts())
                    payload = rules.sync_payload(self.store, user)
                return self._send(200, {"territory": territory, "sync": payload})

            if path == "/api/pee" and method == "POST":
                data = self._read_json()
                with self.store.lock:
                    territory = rules.create_pee(self.store, user, data.get("lat"),
                                                data.get("lon"), rules.now_ts())
                    payload = rules.sync_payload(self.store, user)
                return self._send(200, {"territory": territory, "sync": payload})

            if path == "/api/me" and method == "PUT":
                data = self._read_json()
                with self.store.lock:
                    user = rules.update_profile(self.store, user, data.get("name"),
                                                data.get("color"))
                    payload = rules.sync_payload(self.store, user)
                return self._send(200, {"sync": payload})

            if path == "/api/duel/challenge" and method == "POST":
                data = self._read_json()
                with self.store.lock:
                    duel = rules.create_challenge(self.store, user, data.get("target_id"),
                                                  rules.now_ts())
                return self._send(200, {"duel": duel})

            if path == "/api/duel/respond" and method == "POST":
                data = self._read_json()
                with self.store.lock:
                    result = rules.respond_challenge(
                        self.store, user, str(data.get("duel_id") or ""),
                        bool(data.get("accept")), rules.now_ts(),
                    )
                    payload = rules.sync_payload(self.store, rules.get_user(self.store, user["id"]))
                return self._send(200, {"duel": result, "sync": payload})

            if path == "/api/duel/cancel" and method == "POST":
                data = self._read_json()
                with self.store.lock:
                    result = rules.cancel_challenge(
                        self.store, user, str(data.get("duel_id") or ""), rules.now_ts())
                return self._send(200, {"duel": result})

            if path.startswith("/api/duel/") and method == "GET":
                duel_id = path.rsplit("/", 1)[-1]
                with self.store.lock:
                    payload = rules.duel_status(self.store, user, duel_id, rules.now_ts())
                return self._send(200, {"duel": payload})

            raise rules.ApiError("接口不存在", 404)
        except rules.ApiError as exc:
            return self._send(exc.status, {"error": exc.message})
        except BrokenPipeError:
            return
        except Exception as exc:  # pragma: no cover - 兜底日志
            traceback.print_exc()
            return self._send(500, {"error": f"服务器错误：{type(exc).__name__}"})

    # ------------------------------------------------------------ 注册
    def _register(self):
        data = self._read_json()
        with self.store.lock:
            user, token = rules.create_user(self.store, data.get("name"), data.get("color"))
            payload = rules.sync_payload(self.store, user)
        self._send(200, {"token": token, "user_id": user["id"], "sync": payload})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(host: str, port: int, db_path: str) -> Server:
    store = Store(db_path)
    handler = type("BoundHandler", (ApiHandler,), {"store": store})
    httpd = Server((host, port), handler)
    httpd.store = store  # 方便测试关闭
    return httpd


def main() -> None:
    parser = argparse.ArgumentParser(description="小狗撒尿联机服务器")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=str(ROOT / "server" / "data" / "server.db"))
    args = parser.parse_args()

    httpd = make_server(args.host, args.port, args.db if os.path.isabs(args.db)
                        else os.path.abspath(args.db))
    print(f"小狗撒尿服务器已启动：http://{args.host}:{args.port}")
    print(f"数据库：{args.db}")
    print("健康检查：GET /api/health")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭…")
    finally:
        httpd.server_close()
        httpd.store.close()


if __name__ == "__main__":
    main()
