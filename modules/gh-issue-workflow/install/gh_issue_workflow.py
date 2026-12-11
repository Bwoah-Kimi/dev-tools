#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_ROOT / "skills" / "_shared"))
from workflow_doctor import run_doctor

MANAGED_SKILLS = (
    "gh-workflow-init", "gh-plan-to-issues", "gh-sync-issues", "gh-work-queue", "_shared",
)
MANIFEST = Path(".agents/gh-issue-workflow/managed-files.json")
LINK_HOSTS = ("claude", "codex")
_IGNORED_DIRS = {"__pycache__"}
_IGNORED_SUFFIXES = {".pyc", ".pyo"}


def file_sha256(path: Path) -> str:
    """Hash file content with line endings normalized so git autocrlf is not a local edit."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _is_ignored(relative: Path) -> bool:
    return any(part in _IGNORED_DIRS for part in relative.parts) or relative.suffix in _IGNORED_SUFFIXES


def validate_repository(repo: Path) -> Path:
    result = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
        text=True, capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Target is not a Git repository: {repo}: {result.stderr.strip()}")
    return Path(result.stdout.strip()).resolve()


def plan_managed_files(module: Path) -> dict[str, Path]:
    """Map repository-relative target paths to their module source files."""
    plan: dict[str, Path] = {}
    for name in MANAGED_SKILLS:
        source = module / "skills" / name
        if not source.is_dir():
            raise RuntimeError(f"Managed source is missing: {source}")
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source)
            if path.is_file() and not _is_ignored(relative):
                plan[(Path(".agents/skills") / name / relative).as_posix()] = path
    for host, pattern in (("claude", "*.md"), ("codex", "*.toml")):
        for path in sorted((module / "agents" / host).glob(pattern)):
            plan[(Path(f".{host}/agents") / path.name).as_posix()] = path
    return plan


def load_manifest(repo: Path) -> dict[str, str] | None:
    path = repo / MANIFEST
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    files = payload.get("files", {}) if isinstance(payload, dict) else None
    if not isinstance(files, dict):
        raise RuntimeError(f"Invalid manifest: {path}")
    return {
        relative: expected for relative, expected in files.items()
        if not _is_ignored(Path(relative))
    }


def verify_manifest(repo: Path, manifest: dict[str, str]) -> None:
    for relative, expected in manifest.items():
        installed = repo / relative
        if not installed.is_file() or file_sha256(installed) != expected:
            raise RuntimeError(
                f"managed file changed: {relative}. Restore it or move local changes "
                "outside managed paths before updating."
            )


def check_conflicts(repo: Path, plan: dict[str, Path], manifest: dict[str, str] | None) -> None:
    owned = set(manifest or {})
    for relative, source in plan.items():
        target = repo / relative
        if relative in owned or not os.path.lexists(target):
            continue
        if not target.is_file() or file_sha256(target) != file_sha256(source):
            raise RuntimeError(
                f"Refusing to overwrite unmanaged file: {relative}. Move or remove it, "
                "then rerun install."
            )


def _is_managed_link(link: Path, target: Path) -> bool:
    try:
        return (link.is_symlink() or link.is_junction()) and link.resolve() == target.resolve()
    except OSError:
        return False


def check_link_preconditions(repo: Path) -> None:
    target = repo / ".agents" / "skills"
    for host in LINK_HOSTS:
        link = repo / f".{host}" / "skills"
        if os.path.lexists(link) and not _is_managed_link(link, target):
            raise RuntimeError(
                f"{link} already exists and is not a link to .agents/skills. Move its "
                "contents into .agents/skills (or elsewhere), remove it, then rerun install."
            )


def _platform_link(link: Path, target: Path) -> None:
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            text=True, capture_output=True, check=False,
        )
        if result.returncode != 0:
            raise OSError(result.stderr.strip() or result.stdout.strip())
        return
    relative = os.path.relpath(target, link.parent)
    link.symlink_to(Path(relative), target_is_directory=True)


def make_compatibility_link(repo: Path, host: str, dry_run: bool) -> None:
    if host not in LINK_HOSTS:
        raise ValueError(host)
    link = repo / f".{host}" / "skills"
    target = repo / ".agents" / "skills"
    if dry_run:
        print(f"link {link} -> {target}")
        return
    if os.path.lexists(link):
        if _is_managed_link(link, target):
            return
        raise RuntimeError(f"Compatibility path already exists and is not a managed link: {link}")
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        _platform_link(link, target)
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(
            f"Unable to create {host} skills symlink/junction at {link}: {exc}. "
            "Enable symlink or directory-junction support, then rerun install."
        ) from exc


def _write_manifest(repo: Path, hashes: dict[str, str]) -> None:
    path = repo / MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": 1, "files": hashes}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _remove_retired(repo: Path, manifest: dict[str, str] | None, plan: dict[str, Path]) -> None:
    # Retired files were verified unchanged by verify_manifest, so removal loses no edits.
    for relative in sorted(set(manifest or {}) - set(plan)):
        path = repo / relative
        if path.is_file():
            path.unlink()


def run_filesystem_action(
    repo: Path, action: str, dry_run: bool, module: Path = MODULE_ROOT
) -> None:
    root = validate_repository(repo)
    manifest = load_manifest(root)
    if manifest is not None:
        verify_manifest(root, manifest)
    plan = plan_managed_files(module)
    # Every precondition is checked before the first write so a refused install leaves
    # the repository untouched and can simply be rerun.
    check_conflicts(root, plan, manifest)
    check_link_preconditions(root)
    hashes = {relative: file_sha256(source) for relative, source in plan.items()}

    if dry_run:
        for relative in plan:
            print(f"copy {relative}")
        for host in LINK_HOSTS:
            make_compatibility_link(root, host, dry_run=True)
        print(f"{action} preview: {root}")
        return

    for relative, source in plan.items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    _remove_retired(root, manifest, plan)
    # Record ownership before linking so a link failure can be fixed and retried.
    _write_manifest(root, hashes)
    for host in LINK_HOSTS:
        make_compatibility_link(root, host, dry_run=False)
    print(f"{action} complete: {root}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install or update GitHub Issue workflow skills")
    parser.add_argument("action", choices=("install", "update", "doctor"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--github", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "doctor":
            report = run_doctor(args.repo, args.github)
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0 if report["ok"] else 1
        run_filesystem_action(args.repo, args.action, args.dry_run)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
