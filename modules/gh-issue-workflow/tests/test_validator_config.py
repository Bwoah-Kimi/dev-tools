import copy
import json
import subprocess
import sys
from pathlib import Path

from workflow_config import DEFAULT_CONFIG

MODULE = Path(__file__).resolve().parents[1]
VALIDATOR = MODULE / "skills" / "gh-plan-to-issues" / "scripts" / "gh_validate_bundle.py"


def make_repo(tmp_path: Path, spec_policy: dict) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    config = copy.deepcopy(DEFAULT_CONFIG)
    config["spec_policy"] = spec_policy
    path = repo / ".agents" / "gh-issue-workflow" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(config), encoding="utf-8")
    return repo


def write_bundle(repo: Path, spec_impact: dict | None) -> Path:
    item = {
        "id": "S1", "title": "Task", "intent_and_contract": "Preserve behavior",
        "owned_atoms": ["A1: Behavior"], "implementation_plan": "Implement and test",
        "file_and_interface_scope": "src/module.py",
        "acceptance_checks": ["[A1] Behavior passes"],
    }
    if spec_impact is not None:
        item["spec_impact"] = spec_impact
    path = repo / "bundle.json"
    path.write_text(json.dumps({
        "parent": {"title": "Plan", "objective": "Ship", "atom_registry": ["A1: Behavior"]},
        "items": [item],
    }), encoding="utf-8")
    return path


def validate(repo: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), "--bundle", str(repo / "bundle.json"), *extra],
        cwd=repo, text=True, capture_output=True, check=False,
    )


def test_none_policy_from_config_accepts_missing_spec_impact(tmp_path):
    repo = make_repo(tmp_path, {"mode": "none", "roots": []})
    write_bundle(repo, None)
    result = validate(repo)
    assert result.returncode == 0, result.stderr


def test_openspec_policy_from_config_requires_spec_impact(tmp_path):
    repo = make_repo(tmp_path, {"mode": "openspec", "roots": []})
    write_bundle(repo, None)
    result = validate(repo)
    assert result.returncode == 1
    assert "spec_impact" in result.stderr


def test_optional_roots_come_from_config(tmp_path):
    repo = make_repo(tmp_path, {"mode": "optional", "roots": ["docs"]})
    write_bundle(repo, {"rationale": "Design note", "spec_paths": ["notes/design.md"]})
    result = validate(repo)
    assert result.returncode == 1
    assert "outside configured roots" in result.stderr


def test_cli_spec_mode_overrides_config(tmp_path):
    repo = make_repo(tmp_path, {"mode": "openspec", "roots": []})
    write_bundle(repo, None)
    result = validate(repo, "--spec-mode", "none")
    assert result.returncode == 0, result.stderr


def test_outside_a_repository_requires_an_explicit_mode(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    write_bundle(outside, None)
    refused = validate(outside)
    assert refused.returncode == 1
    assert "--spec-mode" in refused.stderr
    accepted = validate(outside, "--spec-mode", "none")
    assert accepted.returncode == 0, accepted.stderr
