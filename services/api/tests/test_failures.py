from app.db import SessionLocal
from app.models.tables import Approval, Project, RequirementVersion, Task, WorkflowRun
from app.orchestration.failures import handle_task_failure
from app.orchestration.support import _signature


def test_error_signature_uses_command_exit_code_and_first_line():
    assert _signature("pytest", "\nAssertionError: boom\nsecond", 1) == "pytest|1|AssertionError: boom"


def _running_task(client):
    project_id = client.post(
        "/projects",
        json={"name": "Failure", "profiles": ["rest-fastapi", "web-next"], "budget_eur": 50},
    ).json()["id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.status = "planned"
        db.add(RequirementVersion(project_id=project_id, number=1, status="approved", plan_summary="plan"))
        db.commit()
    finally:
        db.close()
    run = client.post(f"/projects/{project_id}/runs").json()
    task = next(item for item in run["tasks"] if item["key"] == "api_impl")
    return run["id"], task["id"]


def test_same_error_three_times_blocks_the_task(client):
    run_id, task_id = _running_task(client)
    db = SessionLocal()
    try:
        run = db.get(WorkflowRun, run_id)
        task = db.get(Task, task_id)
        for _ in range(3):
            handle_task_failure(db, run, task, "AssertionError: boom", command="pytest", exit_code=1)
        db.commit()
        db.refresh(task)
        db.refresh(run)
        assert task.status == "blocked"
        assert task.error_repeat_count == 3
        assert run.status == "blocked"
        approval = db.query(Approval).filter(Approval.task_id == task_id, Approval.type == "stagnation").one()
        assert "repeated 3 times" in (approval.notes or "")
    finally:
        db.close()


def test_qa_failure_opens_a_developer_defect(client):
    run_id, _task_id = _running_task(client)
    db = SessionLocal()
    try:
        run = db.get(WorkflowRun, run_id)
        qa = next(task for task in run.tasks if task.key == "qa_api")
        handle_task_failure(db, run, qa, "assert failed", command="pytest", exit_code=1)
        db.commit()
        db.refresh(qa)
        defect = next(task for task in run.tasks if task.source_key == "api_impl")
        assert qa.status == "blocked"
        assert (qa.last_error or "").startswith("waiting_for_defect:")
        assert defect.status == "ready"
        assert defect.agent_key == "developer"
    finally:
        db.close()
