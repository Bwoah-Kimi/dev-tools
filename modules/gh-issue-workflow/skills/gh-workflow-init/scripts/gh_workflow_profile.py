#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

from workflow_config import (
    _ALLOWED_KEYS,
    DEFAULT_CONFIG,
    ConfigError,
    _merge,
    discover_repo_root,
    validate_config_data,
)

# Answer keys that describe project-context.md rather than config.json.
CONTEXT_KEYS = {"required_documents", "constraints", "remove_documents", "remove_constraints"}
_NO_DOCUMENTS = "No additional normative documents were confirmed."
_NO_COMMANDS = "No repository-specific validation commands were confirmed."
_NO_CONSTRAINTS = "No additional repository-specific constraints were confirmed."
_DOCUMENT_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")


class ProfileError(RuntimeError):
    pass


def _safe_relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value:
        raise ProfileError(f"Required document must be repository-relative: {value}")
    return path.as_posix()


def _string_list(answers: dict, key: str) -> list[str]:
    values = answers.get(key, [])
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise ProfileError(f"{key} must be a list of strings")
    return [value.strip() for value in values if value.strip()]


def _check_answer_keys(answers: dict) -> None:
    unknown = set(answers) - _ALLOWED_KEYS - CONTEXT_KEYS
    if unknown:
        raise ProfileError(
            f"Unknown answer keys: {', '.join(sorted(unknown))}. Record protected areas, "
            "compatibility requirements, and PR evidence as `constraints` entries."
        )


def _check_commands(config: dict) -> None:
    validation = config.get("validation", {})
    for group in ("setup", "commands"):
        for command in validation.get(group, []):
            try:
                valid = isinstance(command, str) and bool(shlex.split(command))
            except ValueError:
                valid = False
            if not valid:
                raise ProfileError(f"Validation command must be a nonempty, well-quoted string: {command!r}")


def _parse_context(text: str) -> tuple[list[str], list[str]]:
    documents: list[str] = []
    constraints: list[str] = []
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if not line.startswith("- "):
            continue
        item = line[2:].strip()
        if section == "Normative Documents":
            match = _DOCUMENT_LINK.fullmatch(item)
            if match:
                documents.append(match.group(1))
        elif section == "Repository Constraints" and item != _NO_CONSTRAINTS:
            constraints.append(item)
    return documents, constraints


def _merge_entries(existing: list[str], added: list[str], removed: list[str], label: str) -> list[str]:
    missing = [value for value in removed if value not in existing and value not in added]
    if missing:
        raise ProfileError(f"Cannot remove {label} not in the current profile: {missing}")
    merged = [value for value in existing if value not in removed]
    for value in added:
        if value not in merged and value not in removed:
            merged.append(value)
    return merged


def _context_markdown(documents: list[str], constraints: list[str], commands: list[str]) -> str:
    lines = ["# Repository Workflow Context", "", "## Normative Documents", ""]
    lines.extend(f"- [{document}](../../{document})" for document in documents)
    if not documents:
        lines.append(f"- {_NO_DOCUMENTS}")
    lines.extend(["", "## Required Validation", ""])
    lines.extend(f"- `{command}`" for command in commands)
    if not commands:
        lines.append(f"- {_NO_COMMANDS}")
    lines.extend(["", "## Repository Constraints", ""])
    lines.extend(f"- {constraint}" for constraint in constraints)
    if not constraints:
        lines.append(f"- {_NO_CONSTRAINTS}")
    return "\n".join(lines) + "\n"


def write_profile(
    repo: Path,
    answers: dict,
    confirmed: bool = False,
    reviewed_change_set: bool = False,
    dry_run: bool = False,
) -> tuple[Path, Path]:
    root = discover_repo_root(repo)
    profile_dir = root / ".agents" / "gh-issue-workflow"
    config_path = profile_dir / "config.json"
    context_path = profile_dir / "project-context.md"
    if dry_run:
        print(f"preview profile: {config_path}")
        print(f"preview context: {context_path}")
        return config_path, context_path
    if not confirmed:
        raise ProfileError("Profile writes require explicit confirmation")
    if (config_path.exists() or context_path.exists()) and not reviewed_change_set:
        raise ProfileError("Existing profile requires a reviewed change set")
    _check_answer_keys(answers)

    current = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    settings = {key: value for key, value in answers.items() if key not in CONTEXT_KEYS}
    config = _merge(current or DEFAULT_CONFIG, settings)
    try:
        validate_config_data(config, source="init answers")
    except ConfigError as exc:
        raise ProfileError(str(exc)) from exc
    _check_commands(config)

    existing_documents, existing_constraints = (
        _parse_context(context_path.read_text(encoding="utf-8")) if context_path.exists() else ([], [])
    )
    documents = _merge_entries(
        existing_documents,
        [_safe_relative_path(value) for value in _string_list(answers, "required_documents")],
        [_safe_relative_path(value) for value in _string_list(answers, "remove_documents")],
        "documents",
    )
    constraints = _merge_entries(
        existing_constraints,
        _string_list(answers, "constraints"),
        _string_list(answers, "remove_constraints"),
        "constraints",
    )
    for document in documents:
        if not (root / document).is_file():
            raise ProfileError(f"Required document does not exist: {document}")

    profile_dir.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    commands = list(config.get("validation", {}).get("commands", []))
    context_path.write_text(_context_markdown(documents, constraints, commands), encoding="utf-8")
    return config_path, context_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a reviewed repository workflow profile")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--answers", required=True, type=Path)
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--reviewed-change-set", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        answers = json.loads(args.answers.read_text(encoding="utf-8"))
        if not isinstance(answers, dict):
            raise ProfileError("Answers must be a JSON object")
        write_profile(
            args.repo, answers, confirmed=args.confirmed,
            reviewed_change_set=args.reviewed_change_set, dry_run=args.dry_run,
        )
    except (OSError, json.JSONDecodeError, ProfileError, ConfigError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
