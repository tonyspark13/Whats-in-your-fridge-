from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import offline_server
from offline_server import KitchenServer, initialize_database


class OfflineServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        web = root / "web"
        web.mkdir()
        (web / "index.html").write_text("<!doctype html><title>Kitchen</title>", encoding="utf-8")
        with patch.object(offline_server, "DEFAULT_BUNDLED_DB", root / "missing-bundled.db"):
            database = initialize_database(root / "data")
        self.server = KitchenServer(("127.0.0.1", 0), web, database)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def request(self, path: str, payload: dict | None = None) -> tuple[int, dict]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers={"Content-Type": "application/json"} if body else {},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            return response.status, json.load(response)

    def test_health_and_recipe_library_are_available(self) -> None:
        status, health = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(health, {"status": "ok", "mode": "offline"})
        _, recipes = self.request("/recipes")
        seed = json.loads(offline_server.DEFAULT_SEED.read_text(encoding="utf-8"))
        self.assertEqual(len(recipes["recipes"]), len(seed["recipes"]))

    def test_recommendation_timer_and_session_round_trip(self) -> None:
        _, recommendations = self.request("/recommendations", {"pantry": ["番茄", "鸡蛋"], "limit": 3})
        self.assertTrue(recommendations["recommendations"])
        _, timer = self.request("/seafood-timer", {"kind": "黄鱼", "weight_grams": 600, "method": "蒸"})
        self.assertEqual(timer["suggested_minutes"], [12, 14])
        status, created = self.request("/sessions", {"record": {"name": "测试菜", "method": "炒", "rating": 8}})
        self.assertEqual(status, 201)
        _, sessions = self.request("/sessions")
        self.assertEqual(sessions["sessions"][0]["id"], created["id"])


if __name__ == "__main__":
    unittest.main()
