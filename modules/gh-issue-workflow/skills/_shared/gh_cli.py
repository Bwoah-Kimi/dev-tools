#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

# Test-only hook: a JSON array (for example ["python", "/path/gh_fake.py"]) that
# replaces the `gh` executable so subprocess-based tests can use a fake GitHub CLI.
TEST_COMMAND_ENV = "GH_WORKFLOW_TEST_GH_COMMAND"


class GhCliError(RuntimeError):
    pass


def _resolve_executable(
    name: str,
    *,
    platform: str = os.name,
    which: Callable[[str], str | None] = shutil.which,
) -> str:
    # On Windows accept only a real .exe: .cmd/.bat wrappers run through cmd.exe,
    # which reinterprets arguments such as "<!-- CHANGE_ID:... -->" as redirections.
    if platform != "nt" or Path(name).suffix:
        return name
    return which(f"{name}.exe") or name


def _command(args: list[str]) -> list[str]:
    override = os.environ.get(TEST_COMMAND_ENV)
    if override and args[0] == "gh":
        try:
            prefix = json.loads(override)
        except json.JSONDecodeError as exc:
            raise GhCliError(f"{TEST_COMMAND_ENV} must be a JSON array of strings") from exc
        if not isinstance(prefix, list) or not prefix or not all(isinstance(part, str) for part in prefix):
            raise GhCliError(f"{TEST_COMMAND_ENV} must be a JSON array of strings")
        return [*prefix, *args[1:]]
    return [_resolve_executable(args[0]), *args[1:]]


def run(
    args: list[str],
    *,
    expect_json: bool = False,
    input_text: str | None = None,
    cwd: str | os.PathLike | None = None,
) -> Any:
    try:
        proc = subprocess.run(
            _command(args),
            text=True,
            input=input_text,
            capture_output=True,
            cwd=cwd,
        )
    except FileNotFoundError as exc:
        raise GhCliError(f"Executable not found: {args[0]}. Install it and make sure it is on PATH.") from exc
    if proc.returncode != 0:
        raise GhCliError(
            "Command failed "
            f"({proc.returncode}): {' '.join(args)}\n{proc.stderr.strip()}"
        )
    output = proc.stdout.strip()
    if not expect_json:
        return output
    if not output:
        return {}
    try:
        return json.loads(output)
    except json.JSONDecodeError as exc:
        raise GhCliError(f"Invalid JSON from command: {' '.join(args)}\n{output}") from exc


def extract_list(payload: Any, preferred_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in preferred_keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        for value in payload.values():
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def parse_int(value: Any, *, label: str) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    raise GhCliError(f"Expected integer for {label}, got {value!r}")

