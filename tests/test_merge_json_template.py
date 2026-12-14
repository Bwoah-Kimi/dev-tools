import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
MERGE = REPO_ROOT / "modules" / "api-switcher" / "lib" / "merge_json_template.py"


class MergeJsonTemplateTest(unittest.TestCase):
    def run_merge(self, *arguments):
        return subprocess.run(
            [sys.executable, str(MERGE), *arguments],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_deep_merge_adds_nested_fields_without_overwriting_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "provider_models.json"
            template = Path(tmp) / "template.json"
            target.write_text(
                json.dumps({"kimi": {"model": "user-model"}}), encoding="utf-8"
            )
            template.write_text(
                json.dumps(
                    {
                        "kimi": {
                            "model": "template-model",
                            "auth": "bearer_token",
                            "top_level": {"preferred_auth_method": "apikey"},
                        }
                    }
                ),
                encoding="utf-8",
            )

            result = self.run_merge("--deep", str(target), str(template))

            self.assertEqual(result.returncode, 0, result.stderr)
            merged = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(merged["kimi"]["model"], "user-model")
            self.assertEqual(merged["kimi"]["auth"], "bearer_token")
            self.assertEqual(merged["kimi"]["top_level"]["preferred_auth_method"], "apikey")

    def test_plain_merge_does_not_add_nested_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "provider_models.json"
            template = Path(tmp) / "template.json"
            target.write_text(
                json.dumps({"kimi": {"model": "user-model"}}), encoding="utf-8"
            )
            template.write_text(
                json.dumps(
                    {"kimi": {"model": "template-model", "auth": "bearer_token"}}
                ),
                encoding="utf-8",
            )

            result = self.run_merge(str(target), str(template))

            self.assertEqual(result.returncode, 0, result.stderr)
            merged = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(merged["kimi"], {"model": "user-model"})


if __name__ == "__main__":
    unittest.main()
