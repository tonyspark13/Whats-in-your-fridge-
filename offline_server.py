#!/usr/bin/env python3
"""Dependency-free local server for the packaged Kitchen Intelligence Toolbox."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import sys
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
BACKEND_ROOT = ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.repository import (  # noqa: E402
    connect,
    create_schema,
    import_seed,
    list_recipes,
    list_sessions,
    save_session,
    search_ingredients,
)
from app.services.normalization import normalize_ingredient_list  # noqa: E402
from app.services.scoring import generate_meal_combinations, recommend_recipes  # noqa: E402
from app.services.seafood import seafood_timer  # noqa: E402


DEFAULT_WEB_ROOT = ROOT / "web"
DEFAULT_SEED = ROOT / "data" / "recipes.seed.json"
DEFAULT_BUNDLED_DB = (
    ROOT / "data" / "kitchen.db"
    if (ROOT / "data" / "kitchen.db").exists()
    else ROOT / "backend" / "kitchen.db"
)


def writable_data_dir() -> Path:
    override = os.environ.get("KITCHEN_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return ROOT / "user-data"


def initialize_database(data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "kitchen.db"
    if not db_path.exists() and DEFAULT_BUNDLED_DB.exists():
        shutil.copy2(DEFAULT_BUNDLED_DB, db_path)
    with connect(db_path) as conn:
        create_schema(conn)
        if not list_recipes(conn):
            import_seed(conn, DEFAULT_SEED)
    return db_path


class KitchenServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], web_root: Path, db_path: Path):
        super().__init__(address, KitchenRequestHandler)
        self.web_root = web_root.resolve()
        self.db_path = db_path.resolve()


class KitchenRequestHandler(BaseHTTPRequestHandler):
    server: KitchenServer

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def _json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        self._json({"detail": message}, status)

    def _body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError("请求内容必须是有效的 JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("请求内容必须是 JSON 对象")
        return payload

    def do_HEAD(self) -> None:  # noqa: N802
        self._route_get()

    def do_GET(self) -> None:  # noqa: N802
        self._route_get()

    def _route_get(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/health":
            self._json({"status": "ok", "mode": "offline"})
            return
        if path == "/recipes":
            with connect(self.server.db_path) as conn:
                self._json({"recipes": list_recipes(conn)})
            return
        if path == "/sessions":
            with connect(self.server.db_path) as conn:
                self._json({"sessions": list_sessions(conn)})
            return
        if path == "/ingredients/search":
            query = urllib.parse.parse_qs(parsed.query)
            term = query.get("q", [""])[0]
            try:
                limit = max(1, min(100, int(query.get("limit", ["20"])[0])))
            except ValueError:
                limit = 20
            with connect(self.server.db_path) as conn:
                self._json({"query": term, "ingredients": search_ingredients(conn, term, limit)})
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        try:
            payload = self._body()
            if path in {"/recommendations", "/meal-combinations"}:
                pantry_raw = payload.get("pantry", [])
                if not isinstance(pantry_raw, list):
                    raise ValueError("pantry 必须是数组")
                pantry = normalize_ingredient_list([str(item) for item in pantry_raw])
                with connect(self.server.db_path) as conn:
                    recipes = list_recipes(conn)
                    history = list_sessions(conn)
                if path == "/recommendations":
                    limit = max(1, min(100, int(payload.get("limit", 10))))
                    self._json({"pantry": pantry, "recommendations": recommend_recipes(recipes, pantry, history, limit)})
                else:
                    self._json({"pantry": pantry, "combinations": generate_meal_combinations(recipes, pantry, history)})
                return
            if path == "/sessions":
                record = payload.get("record")
                if not isinstance(record, dict):
                    raise ValueError("record 必须是对象")
                with connect(self.server.db_path) as conn:
                    session_id = save_session(conn, record)
                self._json({"id": session_id}, HTTPStatus.CREATED)
                return
            if path == "/seafood-timer":
                result = seafood_timer(str(payload.get("kind", "")), int(payload.get("weight_grams", 0)), str(payload.get("method", "")))
                self._json(result)
                return
            self._error("接口不存在", HTTPStatus.NOT_FOUND)
        except (KeyError, TypeError, ValueError) as exc:
            self._error(str(exc))
        except Exception as exc:  # Keep local server errors readable without exposing internals.
            self.log_error("Unhandled request error: %s", exc)
            self._error("本地服务处理请求失败", HTTPStatus.INTERNAL_SERVER_ERROR)

    def _serve_static(self, request_path: str) -> None:
        relative = urllib.parse.unquote(request_path).lstrip("/") or "index.html"
        candidate = (self.server.web_root / relative).resolve()
        if self.server.web_root not in candidate.parents and candidate != self.server.web_root:
            self._error("路径无效", HTTPStatus.FORBIDDEN)
            return
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            self._error("页面不存在", HTTPStatus.NOT_FOUND)
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if candidate.name == "index.html" else "public, max-age=31536000, immutable")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="启动 Kitchen Intelligence Toolbox 离线版")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", default=8765, type=int, help="监听端口（默认 8765；设为 0 自动选择）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--web-root", type=Path, default=DEFAULT_WEB_ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--data-dir", type=Path, default=None, help=argparse.SUPPRESS)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.web_root.joinpath("index.html").is_file():
        print(f"错误：未找到前端文件 {args.web_root / 'index.html'}", file=sys.stderr)
        return 2
    db_path = initialize_database(args.data_dir or writable_data_dir())
    server = KitchenServer((args.host, args.port), args.web_root, db_path)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    print("Kitchen Intelligence Toolbox 离线版已启动")
    print(f"访问地址：{url}")
    print(f"本地数据：{db_path}")
    print("按 Ctrl+C 停止服务。")
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止……")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
