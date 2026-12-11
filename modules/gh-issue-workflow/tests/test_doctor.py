import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "gh-workflow-init" / "scripts"))
from gh_workflow_doctor import run_doctor
from test_installer import make_git_repo


def make_runner(calls=None, issues=None):
    issues = [{"number": 1}] if issues is None else issues

    def runner(args, input_text=None, cwd=None):
        if calls is not None:
            calls.append({"args": args, "cwd": cwd})
        if args[:3] == ["gh", "repo", "view"]:
            return {"nameWithOwner": "o/r", "name": "r", "owner": {"login": "o"}}
        if args[:3] == ["gh", "api", "graphql"]:
            return {"data": {"repository": {"issueTypes": {"nodes": [
                {"id": "type-feature", "name": "Feature"},
                {"id": "type-task", "name": "Task"},
            ]}}}}
        if args[:2] == ["gh", "api"] and "/issues?" in args[2]:
            return issues
        if args[:2] == ["gh", "api"] and args[2].endswith("/sub_issues"):
            return []
        return ""
    return runner


fake_gh = make_runner()


def test_local_doctor_reports_missing_template(tmp_path):
    repo = make_git_repo(tmp_path)
    report = run_doctor(repo, github=False, gh_runner=fake_gh)
    assert report["ok"] is False
    assert any("template" in finding for finding in report["findings"])


def test_github_doctor_uses_only_read_operations(tmp_path):
    repo = make_git_repo(tmp_path)
    calls = []
    run_doctor(repo, github=True, gh_runner=make_runner(calls))
    assert calls
    for call in calls:
        args = call["args"]
        assert "create" not in args and "edit" not in args and "merge" not in args
        assert "POST" not in args and "PATCH" not in args and "DELETE" not in args


def test_github_checks_run_in_the_target_repository(tmp_path):
    repo = make_git_repo(tmp_path / "target")
    calls = []
    run_doctor(repo, github=True, gh_runner=make_runner(calls))
    assert calls
    assert {Path(call["cwd"]).resolve() for call in calls} == {repo.resolve()}


def test_invalid_auth_is_reported(tmp_path):
    repo = make_git_repo(tmp_path)
    base = make_runner()

    def denied(args, input_text=None, cwd=None):
        if args[:2] == ["gh", "auth", "status"]:
            raise RuntimeError("not authenticated")
        return base(args, input_text, cwd)
    report = run_doctor(repo, github=True, gh_runner=denied)
    assert any("auth" in finding for finding in report["findings"])


def test_repository_without_issues_is_a_note_not_a_failure(tmp_path):
    repo = make_git_repo(tmp_path)
    report = run_doctor(repo, github=True, gh_runner=make_runner(issues=[]))
    assert not any("sub-issue" in finding for finding in report["findings"])
    assert any("sub-issue" in note for note in report["notes"])


def test_pull_requests_are_skipped_by_the_sub_issue_probe(tmp_path):
    repo = make_git_repo(tmp_path)
    calls = []
    runner = make_runner(calls, issues=[{"number": 1, "pull_request": {}}, {"number": 2}])
    run_doctor(repo, github=True, gh_runner=runner)
    probes = [call["args"][2] for call in calls if call["args"][2:3] and call["args"][2].endswith("/sub_issues")]
    assert probes == ["repos/o/r/issues/2/sub_issues"]


def test_malformed_validation_command_is_a_finding(tmp_path):
    repo = make_git_repo(tmp_path)
    config = repo / ".agents" / "gh-issue-workflow" / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({
        "version": 1, "validation": {"setup": [], "commands": ['pytest -k "slow']},
    }), encoding="utf-8")
    report = run_doctor(repo, github=False, gh_runner=fake_gh)
    assert any("invalid command" in finding for finding in report["findings"])
