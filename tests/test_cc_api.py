import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CC_API = REPO_ROOT / "modules" / "api-switcher" / "bin" / "cc_api"


class CcApiListTest(unittest.TestCase):
    def test_list_shows_key_state_and_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_dir = home / ".claude"
            claude_dir.mkdir()
            (claude_dir / "settings.json").write_text(
                json.dumps(
                    {
                        "env": {
                            "ANTHROPIC_BASE_URL": "https://filled.example",
                            "ANTHROPIC_AUTH_TOKEN": "real-token",
                        }
                    }
                ),
                encoding="utf-8",
            )
            (claude_dir / "provider_list.json").write_text(
                json.dumps(
                    {
                        "filled": {
                            "ANTHROPIC_BASE_URL": "https://filled.example",
                            "ANTHROPIC_AUTH_TOKEN": "real-token",
                        },
                        "empty": {
                            "ANTHROPIC_BASE_URL": "https://empty.example",
                            "ANTHROPIC_AUTH_TOKEN": "<fill-me>",
                        },
                    }
                ),
                encoding="utf-8",
            )

            env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
            result = subprocess.run(
                [sys.executable, str(CC_API), "-l"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("* filled  key: yes  match: yes", lines[0])
            self.assertIn("  empty  key: no  match: no", lines[1])


    def test_switch_swaps_provider_env_and_clears_provider_only_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_dir = home / ".claude"
            claude_dir.mkdir()
            (claude_dir / "settings.json").write_text(
                json.dumps(
                    {
                        "env": {
                            "ANTHROPIC_BASE_URL": "https://a.example",
                            "ANTHROPIC_AUTH_TOKEN": "key-a",
                            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                        },
                        "model": "claude-4-neon",
                    }
                ),
                encoding="utf-8",
            )
            (claude_dir / "provider_list.json").write_text(
                json.dumps(
                    {
                        "a": {
                            "ANTHROPIC_BASE_URL": "https://a.example",
                            "ANTHROPIC_AUTH_TOKEN": "key-a",
                        },
                        "kimi": {
                            "ANTHROPIC_BASE_URL": "https://api.moonshot.cn/anthropic",
                            "ANTHROPIC_AUTH_TOKEN": "key-k",
                            "ANTHROPIC_MODEL": "kimi-k3[1m]",
                            "CLAUDE_CODE_EFFORT_LEVEL": "max",
                        },
                    }
                ),
                encoding="utf-8",
            )
            env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))

            result = subprocess.run(
                [sys.executable, str(CC_API), "-s", "kimi"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            settings = json.loads(
                (claude_dir / "settings.json").read_text(encoding="utf-8")
            )
            self.assertEqual(settings["env"]["ANTHROPIC_MODEL"], "kimi-k3[1m]")
            self.assertEqual(
                settings["env"]["ANTHROPIC_BASE_URL"],
                "https://api.moonshot.cn/anthropic",
            )
            self.assertEqual(
                settings["env"]["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"], "1"
            )
            self.assertEqual(settings["model"], "claude-4-neon")

            result = subprocess.run(
                [sys.executable, str(CC_API), "-s", "a"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            settings = json.loads(
                (claude_dir / "settings.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("ANTHROPIC_MODEL", settings["env"])
            self.assertNotIn("CLAUDE_CODE_EFFORT_LEVEL", settings["env"])
            self.assertEqual(settings["env"]["ANTHROPIC_BASE_URL"], "https://a.example")


if __name__ == "__main__":
    unittest.main()
