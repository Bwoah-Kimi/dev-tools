import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1]
INSTALLER = MODULE / "install" / "gh_issue_workflow.py"


def make_git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", str(path)], check=True, capture_output=True)
    return path


def run_install(repo: Path, action: str = "install", *extra: str):
    return subprocess.run([
        sys.executable, str(INSTALLER), action, "--repo", str(repo), *extra
    ], text=True, capture_output=True, check=False)


def load_installer():
    spec = importlib.util.spec_from_file_location("gh_issue_workflow_installer", INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_install_and_update_preserve_profile(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    result = run_install(repo)
    assert result.returncode == 0, result.stderr
    profile = repo / ".agents" / "gh-issue-workflow" / "config.json"
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text('{"version": 1, "custom": true}\n', encoding="utf-8")
    managed = repo / ".agents" / "skills" / "_shared" / "issue_bundle.py"
    managed.write_text("# locally changed\n", encoding="utf-8")
    result = run_install(repo, "update")
    assert result.returncode != 0
    assert "managed file changed" in result.stderr
    assert profile.read_text(encoding="utf-8") == '{"version": 1, "custom": true}\n'


def test_dry_run_writes_nothing(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    before = set(repo.rglob("*"))
    result = run_install(repo, "install", "--dry-run")
    assert result.returncode == 0, result.stderr
    assert set(repo.rglob("*")) == before


def test_repeated_install_is_idempotent(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    first = run_install(repo)
    assert first.returncode == 0, first.stderr
    manifest = repo / ".agents" / "gh-issue-workflow" / "managed-files.json"
    before = manifest.read_bytes()
    second = run_install(repo, "update")
    assert second.returncode == 0, second.stderr
    assert manifest.read_bytes() == before
    assert (repo / ".agents" / "skills" / "gh-workflow-init" / "SKILL.md").is_file()


def test_non_git_target_is_refused(tmp_path):
    target = tmp_path / "not-a-repo"
    target.mkdir()
    result = run_install(target)
    assert result.returncode != 0
    assert "Git repository" in result.stderr


def test_link_failure_is_actionable(tmp_path, monkeypatch):
    installer = load_installer()
    repo = make_git_repo(tmp_path / "repo")
    monkeypatch.setattr(installer, "_platform_link", lambda link, target: (_ for _ in ()).throw(OSError("denied")))
    try:
        installer.make_compatibility_link(repo, "claude", dry_run=False)
    except RuntimeError as exc:
        assert "claude" in str(exc)
        assert "symlink" in str(exc) or "junction" in str(exc)
    else:
        raise AssertionError("expected link failure")


def _fail_link(link, target):
    raise OSError("denied")


def test_existing_real_skills_directory_is_rejected_before_any_write(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    (repo / ".claude" / "skills").mkdir(parents=True)
    result = run_install(repo)
    assert result.returncode != 0
    assert "not a link to .agents/skills" in result.stderr
    assert not (repo / ".agents").exists()
    (repo / ".claude" / "skills").rmdir()
    retry = run_install(repo)
    assert retry.returncode == 0, retry.stderr


def test_link_failure_after_copy_can_be_retried(tmp_path, monkeypatch):
    installer = load_installer()
    repo = make_git_repo(tmp_path / "repo")
    monkeypatch.setattr(installer, "_platform_link", _fail_link)
    with pytest.raises(RuntimeError, match="symlink/junction"):
        installer.run_filesystem_action(repo, "install", dry_run=False)
    monkeypatch.undo()
    installer.run_filesystem_action(repo, "install", dry_run=False)
    assert (repo / ".agents" / "gh-issue-workflow" / "managed-files.json").is_file()
    assert (repo / ".claude" / "skills" / "_shared").is_dir()


def _fake_module(root: Path, installer) -> Path:
    for name in installer.MANAGED_SKILLS:
        skill = root / "skills" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
    cache = root / "skills" / "_shared" / "__pycache__"
    cache.mkdir()
    (cache / "issue_bundle.cpython-312.pyc").write_bytes(b"\x00\x01")
    (root / "skills" / "_shared" / "stale.pyc").write_bytes(b"\x00\x02")
    for host in ("claude", "codex"):
        (root / "agents" / host).mkdir(parents=True)
    return root


def test_bytecode_is_neither_installed_nor_managed(tmp_path):
    installer = load_installer()
    module = _fake_module(tmp_path / "module", installer)
    repo = make_git_repo(tmp_path / "repo")
    installer.run_filesystem_action(repo, "install", dry_run=False, module=module)
    assert not list((repo / ".agents").rglob("__pycache__"))
    assert not list((repo / ".agents").rglob("*.pyc"))
    manifest = json.loads((repo / installer.MANIFEST).read_text(encoding="utf-8"))
    assert not [path for path in manifest["files"] if "pyc" in path or "__pycache__" in path]


def test_line_ending_conversion_is_not_a_local_change(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    assert run_install(repo).returncode == 0
    installed = repo / ".agents" / "skills" / "_shared" / "issue_bundle.py"
    data = installed.read_bytes()
    converted = data.replace(b"\r\n", b"\n")
    if converted == data:
        converted = data.replace(b"\n", b"\r\n")
    installed.write_bytes(converted)
    result = run_install(repo, "update")
    assert result.returncode == 0, result.stderr


def test_first_install_refuses_to_overwrite_custom_agent(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    agent = repo / ".claude" / "agents" / "gh-implementer.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("# project-specific implementer\n", encoding="utf-8")
    result = run_install(repo)
    assert result.returncode != 0
    assert "unmanaged file" in result.stderr
    assert agent.read_text(encoding="utf-8") == "# project-specific implementer\n"
    assert not (repo / ".agents").exists()


def test_identical_existing_agent_is_adopted(tmp_path):
    repo = make_git_repo(tmp_path / "repo")
    agent = repo / ".codex" / "agents" / "gh-preflight.toml"
    agent.parent.mkdir(parents=True)
    agent.write_bytes((MODULE / "agents" / "codex" / "gh-preflight.toml").read_bytes())
    result = run_install(repo)
    assert result.returncode == 0, result.stderr


def test_update_removes_unchanged_files_dropped_upstream(tmp_path):
    installer = load_installer()
    repo = make_git_repo(tmp_path / "repo")
    module = _fake_module(tmp_path / "module", installer)
    extra = module / "skills" / "_shared" / "retired.py"
    extra.write_text("RETIRED = True\n", encoding="utf-8")
    installer.run_filesystem_action(repo, "install", dry_run=False, module=module)
    assert (repo / ".agents" / "skills" / "_shared" / "retired.py").is_file()
    extra.unlink()
    installer.run_filesystem_action(repo, "update", dry_run=False, module=module)
    assert not (repo / ".agents" / "skills" / "_shared" / "retired.py").exists()
