import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CODEX_API = REPO_ROOT / "modules" / "api-switcher" / "bin" / "codex_api"

CONFIG = """model_provider = "PACIFIC-Lab"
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

[model_providers.deepseek]
name = "DeepSeek"
base_url = "https://api.deepseek.com/"
wire_api = "responses"

[features]
js_repl = false
"""

PROFILES = {
    "PACIFIC-Lab": {
        "model": "gpt-6.2-sol",
        "model_reasoning_effort": "xhigh",
    },
    "kimi": {
        "model": "kimi-k3.1-pro",
        "model_context_window": 1048576,
        "auth": "env_key",
        "env_key": "KIMI_API_KEY",
        "model_catalog": "kimi.models.json",
    },
    "deepseek": {
        "model": "deepseek-flash",
        "model_reasoning_effort": "high",
        "auth": "bearer_token",
        "top_level": {
            "preferred_auth_method": "apikey",
            "forced_login_method": "api",
            "show_raw_agent_reasoning": True,
            "suppress_unstable_features_warning": True,
        },
        "model_catalog": "deepseek.models.json",
        "features": {"standalone_web_search": True},
    },
}


class CodexApiProfileTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self._tmp.name)
        (self.codex_home / "config.toml").write_text(CONFIG, encoding="utf-8")
        (self.codex_home / "auth_list.json").write_text(
            json.dumps(
                {
                    "PACIFIC-Lab": "key-a",
                    "kimi": "key-k",
                    "deepseek": "key-d",
                }
            ),
            encoding="utf-8",
        )
        (self.codex_home / "provider_models.json").write_text(
            json.dumps(PROFILES), encoding="utf-8"
        )
        catalogs = self.codex_home / "model-catalogs"
        catalogs.mkdir()
        for name in ("deepseek.models.json", "kimi.models.json"):
            (catalogs / name).write_text(json.dumps({"models": []}), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_api(self, *arguments):
        environment = dict(os.environ)
        environment["CODEX_HOME"] = str(self.codex_home)
        environment["KIMI_API_KEY"] = "key-k"
        return subprocess.run(
            [sys.executable, str(CODEX_API), *arguments],
            cwd=REPO_ROOT,
            env=environment,
            check=False,
            capture_output=True,
            text=True,
        )

    def config_text(self):
        text = (self.codex_home / "config.toml").read_text(encoding="utf-8")
        tomllib.loads(text)
        return text

    def test_switch_to_env_key_provider_writes_env_key_and_clears_globals(self):
        result = self.run_api("--switch", "kimi")

        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.config_text()
        self.assertIn('env_key = "KIMI_API_KEY"', config)
        self.assertNotIn("experimental_bearer_token", config)
        self.assertEqual(config.count("requires_openai_auth"), 1)
        self.assertIn('model = "kimi-k3.1-pro"', config)
        self.assertIn("model_context_window = 1048576", config)
        self.assertIn(
            "model_catalog_json = "
            + json.dumps(
                str(self.codex_home / "model-catalogs" / "kimi.models.json").replace(
                    "\\", "/"
                )
            ),
            config,
        )
        self.assertNotIn("preferred_auth_method", config)
        self.assertNotIn("standalone_web_search", config)
        self.assertIn("js_repl = false", config)

    def test_deepseek_profile_sets_auth_mode_catalog_and_features(self):
        result = self.run_api("--switch", "deepseek")

        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.config_text()
        self.assertIn('experimental_bearer_token = "key-d"', config)
        self.assertIn('preferred_auth_method = "apikey"', config)
        self.assertIn('forced_login_method = "api"', config)
        self.assertIn("show_raw_agent_reasoning = true", config)
        self.assertIn("suppress_unstable_features_warning = true", config)
        self.assertIn(
            "model_catalog_json = "
            + json.dumps(
                str(self.codex_home / "model-catalogs" / "deepseek.models.json").replace(
                    "\\", "/"
                )
            ),
            config,
        )
        self.assertIn('model = "deepseek-flash"', config)
        self.assertIn('model_reasoning_effort = "high"', config)
        self.assertNotIn("model_context_window", config)
        self.assertIn("standalone_web_search = true", config)

    def test_switch_back_removes_all_provider_specific_settings(self):
        self.assertEqual(self.run_api("--switch", "deepseek").returncode, 0)

        result = self.run_api("--switch", "PACIFIC-Lab")

        self.assertEqual(result.returncode, 0, result.stderr)
        config = self.config_text()
        self.assertNotIn("experimental_bearer_token", config)
        self.assertNotIn("env_key", config)
        self.assertNotIn("preferred_auth_method", config)
        self.assertNotIn("forced_login_method", config)
        self.assertNotIn("show_raw_agent_reasoning", config)
        self.assertNotIn("suppress_unstable_features_warning", config)
        self.assertNotIn("model_catalog_json", config)
        self.assertNotIn("standalone_web_search", config)
        self.assertIn('model_provider = "PACIFIC-Lab"', config)
        self.assertIn('model = "gpt-6.2-sol"', config)
        self.assertIn('model_reasoning_effort = "xhigh"', config)
        self.assertEqual(config.count("requires_openai_auth"), 1)
        self.assertIn("js_repl = false", config)

    def test_missing_catalog_fails_without_changing_config(self):
        (self.codex_home / "model-catalogs" / "deepseek.models.json").unlink()
        before = self.config_text()

        result = self.run_api("--switch", "deepseek")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing model catalog", result.stderr)
        self.assertEqual(self.config_text(), before)


if __name__ == "__main__":
    unittest.main()
