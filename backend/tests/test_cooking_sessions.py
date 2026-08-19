from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from backend.app.repository import connect, create_schema, list_sessions, save_session


class CookingSessionTests(unittest.TestCase):
    def test_list_sessions_returns_identity_time_and_recipe_snapshot(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as handle:
            conn = connect(Path(handle.name))
            try:
                create_schema(conn)
                session_id = save_session(
                    conn,
                    {
                        "name": "番茄鸡蛋 DIY",
                        "method": "DIY",
                        "ingredients": ["番茄", "鸡蛋"],
                        "flow": ["番茄切块", "鸡蛋炒熟", "合炒调味"],
                        "source": "diy",
                    },
                )
                sessions = list_sessions(conn)
            finally:
                conn.close()

        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], session_id)
        self.assertTrue(sessions[0]["cooked_at"])
        self.assertEqual(sessions[0]["ingredients"], ["番茄", "鸡蛋"])
        self.assertEqual(sessions[0]["flow"][-1], "合炒调味")


if __name__ == "__main__":
    unittest.main()
