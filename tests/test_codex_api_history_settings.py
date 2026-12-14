import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CODEX_API = REPO_ROOT / "modules" / "api-switcher" / "bin" / "codex_api"

CONFIG = """model_provider = "provider-a"
model = "old-model"

[model_providers.provider-a]
name = "provider-a"
base_url = "https://a.example/v1"
wire_api = "responses"
requires_openai_auth = true

[model_providers.provider-b]
name = "provider-b"
base_url = "https://b.example/v1"
wire_api = "responses"
requires_openai_auth = true
"""

SESSION_RECORDS = [
    {
        "type": "session_meta",
        "payload": {"id": "thread-1", "model_provider": "provider-a"},
    },
    {
        "type": "event_msg",
        "payload": {
            "type": "thread_settings_applied",
            "thread_settings": {
                "model": "old-model",
                "model_provider_id": "provider-a",
                "reasoning_effort": "old-effort",
                "collaboration_mode": {
                    "settings": {
                        "model": "old-model",
                        "reasoning_effort": "old-effort",
                    }
                },
            },
        },
    },
    {
        "type": "turn_context",
        "payload": {"model": "old-model", "effort": "old-effort"},
    },
    {
        "type": "response_item",
        "payload": {"type": "message", "text": "keep me"},
    },
]


class HistorySettingsMigrationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self._tmp.name)
        sessions = self.codex_home / "sessions" / "2026" / "12" / "14"
        sessions.mkdir(parents=True)
        self.session = sessions / "rollout-2026-12-14T10-00-00-thread-1.jsonl"
        self.session.write_text(
            "".join(json.dumps(record) + "\n" for record in SESSION_RECORDS),
            encoding="utf-8",
        )
        (self.codex_home / "config.toml").write_text(CONFIG, encoding="utf-8")
        (self.codex_home / "auth_list.json").write_text(
            json.dumps({"provider-a": "key-a", "provider-b": "key-b"}),
            encoding="utf-8",
        )
        (self.codex_home / "provider_models.json").write_text(
            json.dumps(
                {
                    "provider-a": {"model": "old-model"},
                    "provider-b": {
                        "model": "new-model",
                        "model_reasoning_effort": "new-effort",
                    },
                }
            ),
            encoding="utf-8",
        )
        connection = sqlite3.connect(self.codex_home / "state_5.sqlite")
        connection.execute(
            "CREATE TABLE threads ("
            "id TEXT PRIMARY KEY, rollout_path TEXT NOT NULL, "
            "model_provider TEXT NOT NULL, model TEXT, reasoning_effort TEXT)"
        )
        connection.execute(
            "INSERT INTO threads (id, rollout_path, model_provider, model, "
            "reasoning_effort) VALUES (?, ?, ?, ?, ?)",
            ("thread-1", str(self.session), "provider-a", "old-model", "old-effort"),
        )
        connection.commit()
        connection.close()

    def tearDown(self):
        self._tmp.cleanup()

    def run_api(self, *arguments):
        environment = dict(os.environ)
        environment["CODEX_HOME"] = str(self.codex_home)
        environment["CODEX_API_SKIP_PROCESS_CHECK"] = "1"
        return subprocess.run(
            [sys.executable, str(CODEX_API), *arguments],
            cwd=REPO_ROOT,
            env=environment,
            check=False,
            capture_output=True,
            text=True,
        )

    def records(self):
        return [
            json.loads(line)
            for line in self.session.read_text(encoding="utf-8").splitlines()
        ]

    def test_sync_rewrites_provider_model_and_effort(self):
        result = self.run_api("--sync-history", "provider-b")

        self.assertEqual(result.returncode, 0, result.stderr)
        records = self.records()
        self.assertEqual(records[0]["payload"]["model_provider"], "provider-b")
        settings = records[1]["payload"]["thread_settings"]
        self.assertEqual(settings["model_provider_id"], "provider-b")
        self.assertEqual(settings["model"], "new-model")
        self.assertEqual(settings["reasoning_effort"], "new-effort")
        self.assertEqual(settings["collaboration_mode"]["settings"]["model"], "new-model")
        self.assertEqual(
            settings["collaboration_mode"]["settings"]["reasoning_effort"],
            "new-effort",
        )
        self.assertEqual(records[2]["payload"]["model"], "new-model")
        self.assertEqual(records[2]["payload"]["effort"], "new-effort")
        self.assertEqual(records[3]["payload"], {"type": "message", "text": "keep me"})

        connection = sqlite3.connect(self.codex_home / "state_5.sqlite")
        row = connection.execute(
            "SELECT model_provider, model, reasoning_effort FROM threads "
            "WHERE id = 'thread-1'"
        ).fetchone()
        connection.close()
        self.assertEqual(row, ("provider-b", "new-model", "new-effort"))

    def test_sync_without_profile_only_changes_provider(self):
        (self.codex_home / "provider_models.json").write_text(
            json.dumps({"provider-b": {}}), encoding="utf-8"
        )

        result = self.run_api("--sync-history", "provider-b")

        self.assertEqual(result.returncode, 0, result.stderr)
        records = self.records()
        self.assertEqual(records[0]["payload"]["model_provider"], "provider-b")
        self.assertEqual(records[1]["payload"]["thread_settings"]["model"], "old-model")

    @unittest.skipUnless(os.name == "nt", "Windows file locking test")
    def test_locked_session_aborts_before_changes(self):
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        before = self.session.read_bytes()
        handle = kernel32.CreateFileW(
            str(self.session),
            0x80000000 | 0x40000000,
            0,
            None,
            3,
            0,
            None,
        )
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.run_api("--sync-history", "provider-b")
        finally:
            kernel32.CloseHandle(handle)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("in use by another process", result.stderr)
        self.assertEqual(self.session.read_bytes(), before)
        connection = sqlite3.connect(self.codex_home / "state_5.sqlite")
        provider = connection.execute(
            "SELECT model_provider FROM threads WHERE id = 'thread-1'"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(provider, "provider-a")


if __name__ == "__main__":
    unittest.main()
