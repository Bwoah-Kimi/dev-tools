import re
import subprocess
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1]


def test_prompts_do_not_contain_product_or_model_locks():
    files = list((MODULE / "skills").rglob("*.md"))
    files += list((MODULE / "agents").rglob("*"))
    text = "\n".join(path.read_text(encoding="utf-8") for path in files if path.is_file())
    for forbidden in ("LLVM/MLIR 21", "uv run --extra dev", "fable", "gpt-5.6-sol"):
        assert forbidden not in text


def test_work_queue_documents_policy_branches_and_merge_guard():
    text = (MODULE / "skills" / "gh-work-queue" / "SKILL.md").read_text(encoding="utf-8")
    for required in ("spec_policy", "openspec", "optional", "none", "project-context.md", "--admin", "opt-in"):
        assert required in text


def test_reviewers_are_specification_policy_aware():
    for role in ("gh-bundle-reviewer", "gh-spec-reviewer"):
        for path in (MODULE / "agents" / "claude" / f"{role}.md", MODULE / "agents" / "codex" / f"{role}.toml"):
            text = path.read_text(encoding="utf-8")
            for required in ("spec_policy", "`openspec`", "`optional`", "`none`"):
                assert required in text, f"{path.name} lacks {required}"


def test_agents_and_templates_do_not_hardcode_the_parent_issue_type():
    paths = list((MODULE / "agents").rglob("*")) + [MODULE / "templates" / "parent_issue.yml"]
    for path in paths:
        if path.is_file():
            assert not re.search(r"\bFeature\b", path.read_text(encoding="utf-8")), path.name


def test_sync_help_describes_configured_issue_types():
    script = MODULE / "skills" / "gh-sync-issues" / "scripts" / "gh_sync_plan.py"
    result = subprocess.run([sys.executable, str(script), "--help"], text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "Issue Type = Feature" not in result.stdout
    assert "Issue Type = Task" not in result.stdout
    assert "configured" in result.stdout


def test_setup_hint_points_to_an_existing_file():
    sys.path.insert(0, str(MODULE / "skills" / "_shared"))
    from paths import SETUP_HINT, SETUP_DOC

    assert SETUP_DOC.is_file()
    assert str(SETUP_DOC) in SETUP_HINT
