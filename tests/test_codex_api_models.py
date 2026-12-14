import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CODEX_API = REPO_ROOT / "modules" / "api-switcher" / "bin" / "codex_api"

CONFIG_TEMPLATE = """model_provider = "PACIFIC-Lab"
model = "gpt-6.2-sol"
model_reasoning_effort = "xhigh"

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

[model_providers.unmapped]
name = "unmapped"
base_url = "https://unmapped.example/v1"
wire_api = "responses"
requires_openai_auth = true

[projects.'/tmp/keep']
trust_level = "trusted"
"""

PROVIDER_MODELS = {
    "PACIFIC-Lab": {
        "model": "gpt-6.2-sol",
        "model_reasoning_effort": "xhigh",
    },
    "kimi": {
        "model": "kimi-k3.1-pro",
        "model_context_window": 1048576,
    },
}


class CodexApiModelSwitchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self._tmp.name)
        (self.codex_home / "config.toml").write_text(CONFIG_TEMPLATE, encoding="utf-8")
        (self.codex_home / "auth_list.json").write_text(
            json.dumps(
                {"PACIFIC-Lab": "key-a", "kimi": "key-b", "unmapped": "key-c"}
            ),
            encoding="utf-8",
        )
        (self.codex_home / "provider_models.json").write_text(
            json.dumps(PROVIDER_MODELS), encoding="utf-8"
        )

    def tearDown(self):
        self._tmp.cleanup()

    def run_api(self, *arguments):
        environment = dict(os.environ)
        environment["CODEX_HOME"] = str(self.codex_home)
        return subprocess.run(
            [sys.executable, str(CODEX_API), *arguments],
            cwd=REPO_ROOT,
            env=environment,
            check=False,
            capture_output=True,
            text=True,
        )

    def config_text(self):
        return (self.codex_home / "config.toml").read_text(encoding="utf-8")

    def test_switch_sets_provider_model_and_context_window(self):
        result = self.run_api("--switch", "kimi")

        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.config_text()
        self.assertIn('model_provider = "kimi"', config)
        self.assertIn('model = "kimi-k3.1-pro"', config)
        self.assertIn("model_context_window = 1048576", config)
        self.assertNotIn("model_reasoning_effort", config)
        self.assertIn("[projects.'/tmp/keep']", config)
        auth = json.loads(
            (self.codex_home / "auth.json").read_text(encoding="utf-8")
        )
        self.assertEqual(auth, {"OPENAI_API_KEY": "key-b"})

    def test_switch_back_restores_fields_and_removes_context_window(self):
        self.assertEqual(self.run_api("--switch", "kimi").returncode, 0)

        result = self.run_api("--switch", "PACIFIC-Lab")

        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.config_text()
        self.assertIn('model_provider = "PACIFIC-Lab"', config)
        self.assertIn('model = "gpt-6.2-sol"', config)
        self.assertIn('model_reasoning_effort = "xhigh"', config)
        self.assertNotIn("model_context_window", config)

    def test_list_shows_configured_model(self):
        result = self.run_api("--list")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("kimi  key: yes  model: kimi-k3.1-pro", result.stdout)
        self.assertIn("unmapped  key: yes  model: -", result.stdout)

    def test_switch_without_profile_warns_and_clears_model(self):
        result = self.run_api("--switch", "unmapped")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no profile", result.stderr)
        config = self.config_text()
        self.assertIn('model_provider = "unmapped"', config)
        self.assertNotIn("model = ", config.replace("model_provider", ""))
        self.assertNotIn("model_reasoning_effort", config)


if __name__ == "__main__":
    unittest.main()
