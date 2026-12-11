import copy
import json
import subprocess

import pytest
from gh_context import resolve_cli_context, resolve_context
from gh_issues import GitHubIssueError, extract_issue_url
from workflow_config import DEFAULT_CONFIG


def _fake_repo_view(repo):
    name = repo or "o/r"
    owner, short = name.split("/", 1)
    return {"nameWithOwner": name, "name": short, "owner": {"login": owner},
            "url": f"https://github.com/{name}"}


def test_explicit_repo_resolves_outside_a_git_checkout(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    monkeypatch.setattr("gh_context._repo_view", _fake_repo_view)
    context = resolve_context(repo="o/r")
    assert context.repo == "o/r"
    assert context.repo_root == ""
    assert not any(outside.rglob("*"))


def test_cli_context_uses_the_configured_cache_path(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    config = copy.deepcopy(DEFAULT_CONFIG)
    config["paths"]["cache"] = "build/gh-cache"
    path = repo / ".agents" / "gh-issue-workflow" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.chdir(repo)
    monkeypatch.setattr("gh_context._repo_view", _fake_repo_view)
    context = resolve_cli_context("o/r")
    assert context.repo == "o/r"
    assert (repo / "build" / "gh-cache" / "context.json").is_file()
    assert not (repo / "out").exists()


def test_cli_context_works_outside_a_git_checkout(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    monkeypatch.setattr("gh_context._repo_view", _fake_repo_view)
    assert resolve_cli_context("o/r").repo == "o/r"
    assert not any(outside.rglob("*"))


def test_cache_cannot_override_current_repo(tmp_path, monkeypatch):
    cache = tmp_path / "cache.json"
    cache.write_text(json.dumps({
        "repo": "old/project", "repo_owner": "old", "repo_name": "project",
        "host": "github.com", "repo_root": str(tmp_path / "old")
    }), encoding="utf-8")
    monkeypatch.setattr("gh_context._repo_view", lambda repo: {
        "nameWithOwner": "new/current", "name": "current",
        "owner": {"login": "new"}, "url": "https://github.com/new/current"
    })
    context = resolve_context(repo_root=tmp_path, context_path=cache)
    assert context.repo == "new/current"


def test_dry_resolution_does_not_write_cache(tmp_path, monkeypatch):
    monkeypatch.setattr("gh_context._repo_view", lambda repo: {
        "nameWithOwner": "o/r", "name": "r", "owner": "o",
        "url": "https://git.example.com/o/r"
    })
    cache = tmp_path / "cache.json"
    context = resolve_context(repo_root=tmp_path, context_path=cache, write_cache=False)
    assert context.host == "git.example.com"
    assert not cache.exists()


def test_matching_cache_is_reused_without_network(tmp_path, monkeypatch):
    cache = tmp_path / "cache.json"
    cache.write_text(json.dumps({
        "repo": "o/r", "repo_owner": "o", "repo_name": "r",
        "host": "github.com", "repo_root": str(tmp_path.resolve())
    }), encoding="utf-8")
    monkeypatch.setattr("gh_context._repo_view", lambda repo: {
        "nameWithOwner": "o/r", "name": "r", "owner": "o",
        "url": "https://github.com/o/r"
    })
    context = resolve_context(repo_root=tmp_path, context_path=cache)
    assert context.repo == "o/r"


def test_enterprise_issue_url():
    output = "Created https://git.example.com/acme/tools/issues/42\n"
    assert extract_issue_url(output, "git.example.com") == "https://git.example.com/acme/tools/issues/42"
    with pytest.raises(GitHubIssueError):
        extract_issue_url(output, "other.example.com")
