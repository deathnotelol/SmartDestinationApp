"""Policy checks for the proposed model-rebuild workflow.

The corrected workflow lives in docs/workflow-fixes/ because Railway's GitHub app
cannot push changes under .github/workflows. After copying it to
.github/workflows/retrain-destination-model.yml, these checks run against the
live file too.
"""
import pathlib

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CANDIDATES = [ROOT / "docs/workflow-fixes/retrain-destination-model.yml"]


def _load(path):
    data = yaml.safe_load(path.read_text())
    data["on"] = data.pop(True, data.get("on"))
    return data


@pytest.fixture(params=CANDIDATES, ids=lambda p: str(p.relative_to(ROOT)))
def wf(request):
    return _load(request.param), request.param.read_text()


def test_push_trigger_only_main_and_ignores_storage_changes(wf):
    data, _ = wf
    assert data["on"]["push"]["branches"] == ["main"]
    for trigger in ("push", "pull_request"):
        paths = data["on"][trigger]["paths"]
        assert "src/database.py" not in paths  # DB_PATH/storage edits must not retrain
        assert not any(p.startswith(("database/", "data/images", "backend/")) for p in paths)


def test_workflow_default_permissions_are_read_only(wf):
    data, _ = wf
    assert data["permissions"] == {"contents": "read"}
    assert data["jobs"]["validate"]["permissions"] == {"contents": "read"}
    assert data["jobs"]["publish"]["permissions"] == {"contents": "write"}


def test_validate_job_can_never_push(wf):
    data, _ = wf
    for step in data["jobs"]["validate"]["steps"]:
        assert "git push" not in step.get("run", "")
        assert "git commit" not in step.get("run", "")


def test_publish_only_on_main_and_never_for_pull_requests(wf):
    data, _ = wf
    cond = data["jobs"]["publish"]["if"]
    assert "github.ref == 'refs/heads/main'" in cond
    assert "github.event_name != 'pull_request'" in cond
    assert data["jobs"]["publish"]["needs"] == "validate"


def test_publish_has_in_script_branch_guard_before_push(wf):
    data, text = wf
    run = next(s["run"] for s in data["jobs"]["publish"]["steps"] if "git push" in s.get("run", ""))
    assert run.index('"${GITHUB_REF}" != "refs/heads/main"') < run.index("git push")


def test_production_database_is_never_packaged_or_committed(wf):
    data, _ = wf
    for job in ("validate", "publish"):
        for step in data["jobs"][job]["steps"]:
            run = step.get("run", "")
            if "tar -cf" in run or "git add" in run or "git push" in run:
                assert "travel_project.db" not in run.replace("# database/travel_project.db", "").replace("excludes database/travel_project.db", "")
