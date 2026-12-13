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


if __name__ == "__main__":
    unittest.main()
