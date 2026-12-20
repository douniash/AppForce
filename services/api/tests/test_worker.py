import sys
from pathlib import Path

from app.db import SessionLocal
from app.models.tables import Job, Project, RequirementVersion, Task, WorkflowRun

_WORKERS = Path(__file__).resolve().parents[3] / "workers"
if str(_WORKERS) not in sys.path:
    sys.path.insert(0, str(_WORKERS))

from runner.jobs import claim_next_job, process_job  # noqa: E402


def _planned_run(client):
    project_id = client.post(
        "/projects",
        json={"name": "Worker", "profiles": ["rest-fastapi", "web-next"], "budget_eur": 50},
    ).json()["id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.status = "planned"
        db.add(RequirementVersion(project_id=project_id, number=1, status="approved", plan_summary="plan"))
        db.commit()
    finally:
        db.close()
    return client.post(f"/projects/{project_id}/runs").json()["id"]


def test_worker_claims_a_ready_job(client):
    run_id = _planned_run(client)
    db = SessionLocal()
    try:
        job = claim_next_job(db, "worker-test")
        db.commit()
        assert job is not None
        assert job.run_id == run_id
        assert job.status == "running"
        assert job.locked_by == "worker-test"
    finally:
        db.close()


def test_worker_skips_jobs_on_a_paused_run(client):
    run_id = _planned_run(client)
    paused = client.post(f"/runs/{run_id}/pause")
    assert paused.status_code == 200
    db = SessionLocal()
    try:
        pending = db.query(Job).filter(Job.run_id == run_id, Job.status == "pending").count()
        assert pending >= 1
        claimed = claim_next_job(db, "worker-test")
        db.commit()
        assert claimed is None
        run = db.get(WorkflowRun, run_id)
        assert run.status == "paused"
    finally:
        db.close()


def test_worker_requeues_a_task_left_running(client, monkeypatch):
    run_id = _planned_run(client)
    db = SessionLocal()
    try:
        job = claim_next_job(db, "worker-test")
        db.commit()
        assert job is not None
        task_id = job.task_id

        def _leave_running(session, current_task_id):
            task = session.get(Task, current_task_id)
            task.status = "running"
            return True

        monkeypatch.setattr("runner.jobs.execute_task_stub", _leave_running)
        process_job(db, job)
        db.commit()
        task = db.get(Task, task_id)
        pending = db.query(Job).filter(Job.task_id == task_id, Job.status == "pending").count()
        assert task.status == "ready"
        assert pending == 1
        assert job.status == "completed"
        assert db.get(WorkflowRun, run_id).status == "running"
    finally:
        db.close()
