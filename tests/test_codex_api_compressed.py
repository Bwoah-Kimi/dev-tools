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

CONFIG = """model_provider = "PACIFIC-Lab"
model = "gpt-6.2-sol"

[model_providers.PACIFIC-Lab]
name = "PACIFIC-Lab"
base_url = "https://api.tianyuj.com/v1"
wire_api = "responses"
requires_openai_auth = true

[model_providers.kimi]
name = "Kimi"
base_url = "https://api.moonshot.cn/v1"
wire_api = "responses"
requires_openai_auth = true
"""

SESSION = (
    json.dumps(
        {
            "timestamp": "2026-05-04T06:28:51.612Z",
            "ordinal": 0,
            "type": "session_meta",
            "payload": {
                "id": "thread-1",
                "model_provider": "PACIFIC-Lab",
            },
        },
        separators=(",", ":"),
    )
    + "\n"
    + json.dumps({"type": "message", "payload": {"text": "keep me"}})
    + "\n"
)


def find_zstd():
    candidates = [
        ["zstd"],
        [str(Path.home() / "miniconda3" / "Library" / "bin" / "zstd.exe")],
        [str(Path.home() / "anaconda3" / "Library" / "bin" / "zstd.exe")],
    ]
    for command in candidates:
        try:
            result = subprocess.run(command + ["--version"], capture_output=True)
        except OSError:
            continue
        if result.returncode == 0:
            return command
    return None


class CompressedSessionMigrationTest(unittest.TestCase):
    def setUp(self):
        self.zstd = find_zstd()
        if self.zstd is None:
            self.skipTest("zstd binary is not available")

        self._tmp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self._tmp.name)
        sessions = self.codex_home / "sessions" / "2026" / "05" / "04"
        sessions.mkdir(parents=True)
        self.session = sessions / "rollout-2026-05-04T14-27-50-thread-1.jsonl.zst"
        result = subprocess.run(
            self.zstd + ["-q", "-c"],
            input=SESSION.encode("utf-8"),
            capture_output=True,
            check=True,
        )
        self.session.write_bytes(result.stdout)

        (self.codex_home / "config.toml").write_text(CONFIG, encoding="utf-8")
        (self.codex_home / "auth_list.json").write_text(
            json.dumps({"PACIFIC-Lab": "key-a", "kimi": "key-b"}),
            encoding="utf-8",
        )
        connection = sqlite3.connect(self.codex_home / "state_5.sqlite")
        connection.execute(
            "CREATE TABLE threads ("
            "id TEXT PRIMARY KEY, rollout_path TEXT NOT NULL, model_provider TEXT NOT NULL"
            ")"
        )
        connection.execute(
            "INSERT INTO threads (id, rollout_path, model_provider) VALUES (?, ?, ?)",
            ("thread-1", str(self.session), "PACIFIC-Lab"),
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

    def decompress(self):
        result = subprocess.run(
            self.zstd + ["-d", "-c", str(self.session)],
            capture_output=True,
            check=True,
        )
        return result.stdout.decode("utf-8")

    def test_sync_history_rewrites_compressed_session(self):
        result = self.run_api("--sync-history", "kimi")

        self.assertEqual(result.returncode, 0, result.stderr)
        lines = self.decompress().splitlines()
        meta = json.loads(lines[0])
        self.assertEqual(meta["payload"]["model_provider"], "kimi")
        self.assertEqual(json.loads(lines[1]), {"type": "message", "payload": {"text": "keep me"}})
        self.assertTrue(self.session.name.endswith(".jsonl.zst"))

        connection = sqlite3.connect(self.codex_home / "state_5.sqlite")
        provider = connection.execute(
            "SELECT model_provider FROM threads WHERE id = 'thread-1'"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(provider, "kimi")


if __name__ == "__main__":
    unittest.main()
