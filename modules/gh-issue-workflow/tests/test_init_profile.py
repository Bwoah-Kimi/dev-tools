import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "gh-workflow-init" / "scripts"))
from gh_workflow_profile import ProfileError, write_profile
from test_installer import make_git_repo


def test_profile_contains_explicit_policy_and_references(tmp_path):
    repo = make_git_repo(tmp_path)
    (repo / "AGENTS.md").write_text("# Rules\nRun project tests.\n", encoding="utf-8")
    write_profile(repo, {
        "issue_types": {"parent": "Initiative", "work": "Work Item"},
        "spec_policy": {"mode": "none", "roots": []},
        "validation": {"setup": [], "commands": ["python -m pytest"]},
        "required_documents": ["AGENTS.md"],
    }, confirmed=True)
    config = json.loads((repo / ".agents/gh-issue-workflow/config.json").read_text())
    assert config["issue_types"]["work"] == "Work Item"
    context = (repo / ".agents/gh-issue-workflow/project-context.md").read_text()
    assert "[AGENTS.md](../../AGENTS.md)" in context


def test_existing_profile_requires_reviewed_change_set(tmp_path):
    repo = make_git_repo(tmp_path)
    profile = repo / ".agents/gh-issue-workflow/config.json"
    profile.parent.mkdir(parents=True)
    profile.write_text('{"version": 1, "custom": true}\n', encoding="utf-8")
    with pytest.raises(ProfileError, match="reviewed change set"):
        write_profile(repo, {"version": 1}, confirmed=True)


def test_unconfirmed_init_writes_nothing(tmp_path):
    repo = make_git_repo(tmp_path)
    with pytest.raises(ProfileError, match="confirmation"):
        write_profile(repo, {"spec_policy": {"mode": "none"}}, confirmed=False)
    assert not (repo / ".agents").exists()


def _context(repo: Path) -> str:
    return (repo / ".agents/gh-issue-workflow/project-context.md").read_text(encoding="utf-8")


def test_unknown_answer_key_is_rejected_before_writing(tmp_path):
    repo = make_git_repo(tmp_path)
    with pytest.raises(ProfileError, match="constraints"):
        write_profile(repo, {"protected_areas": ["vendor/"]}, confirmed=True)
    assert not (repo / ".agents").exists()


def test_invalid_close_keyword_is_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    with pytest.raises(ProfileError, match="close_keyword"):
        write_profile(repo, {"pr_policy": {"close_keyword": "Implements"}}, confirmed=True)
    assert not (repo / ".agents").exists()


def test_unbalanced_validation_command_is_a_profile_error(tmp_path):
    repo = make_git_repo(tmp_path)
    with pytest.raises(ProfileError, match="Validation command"):
        write_profile(
            repo,
            {"validation": {"setup": ['pytest -k "slow'], "commands": []}},
            confirmed=True,
        )


def test_reinit_keeps_confirmed_context_and_can_remove_entries(tmp_path):
    repo = make_git_repo(tmp_path)
    (repo / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
    write_profile(repo, {
        "validation": {"setup": [], "commands": ["python -m pytest"]},
        "required_documents": ["AGENTS.md"],
        "constraints": ["Never edit vendor/"],
    }, confirmed=True)

    write_profile(
        repo, {"constraints": ["Keep the CLI stable"]},
        confirmed=True, reviewed_change_set=True,
    )
    merged = _context(repo)
    assert "[AGENTS.md](../../AGENTS.md)" in merged
    assert "- Never edit vendor/" in merged
    assert "- Keep the CLI stable" in merged
    assert "- `python -m pytest`" in merged

    write_profile(
        repo, {"remove_constraints": ["Never edit vendor/"]},
        confirmed=True, reviewed_change_set=True,
    )
    reduced = _context(repo)
    assert "Never edit vendor/" not in reduced
    assert "- Keep the CLI stable" in reduced


def test_removing_unknown_context_entry_is_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    write_profile(repo, {"constraints": ["A"]}, confirmed=True)
    with pytest.raises(ProfileError, match="not in the current profile"):
        write_profile(
            repo, {"remove_constraints": ["B"]},
            confirmed=True, reviewed_change_set=True,
        )
