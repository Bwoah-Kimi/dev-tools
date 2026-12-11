import json
import sys

import pytest
import gh_cli
from gh_cli import GhCliError, run


def test_test_command_override_handles_paths_with_spaces(tmp_path, monkeypatch):
    folder = tmp_path / "dir with space"
    folder.mkdir()
    script = folder / "fake gh.py"
    script.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    monkeypatch.setenv(gh_cli.TEST_COMMAND_ENV, json.dumps([sys.executable, str(script)]))
    assert run(["gh", "repo", "view"], expect_json=True) == ["repo", "view"]


def test_malformed_test_command_override_is_rejected(monkeypatch):
    monkeypatch.setenv(gh_cli.TEST_COMMAND_ENV, "python fake.py")
    with pytest.raises(GhCliError, match=gh_cli.TEST_COMMAND_ENV):
        run(["gh", "--version"])


def test_windows_resolution_only_accepts_executables():
    queried = []

    def fake_which(name):
        queried.append(name)
        return r"C:\Program Files\GitHub CLI\gh.exe" if name == "gh.exe" else r"C:\shims\gh.cmd"

    resolved = gh_cli._resolve_executable("gh", platform="nt", which=fake_which)
    assert resolved == r"C:\Program Files\GitHub CLI\gh.exe"
    assert queried == ["gh.exe"]
    assert gh_cli._resolve_executable("gh", platform="nt", which=lambda name: None) == "gh"
    assert gh_cli._resolve_executable("gh", platform="posix", which=fake_which) == "gh"


def test_missing_executable_is_a_gh_cli_error(monkeypatch):
    monkeypatch.delenv(gh_cli.TEST_COMMAND_ENV, raising=False)
    with pytest.raises(GhCliError, match="not found"):
        run(["definitely-not-a-real-command-7f3a"])
