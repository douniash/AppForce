from app.models.tables import Task
from app.services.factory import run_progress


def _task(status: str) -> Task:
    return Task(
        run_id="run",
        key=status,
        title=status,
        agent_key="developer",
        status=status,
    )


def test_progress_counts_passed_tasks():
    tasks = [_task("passed"), _task("ready"), _task("pending"), _task("running")]
    assert run_progress(tasks) == 25.0


def test_progress_excludes_cancelled_tasks():
    tasks = [_task("passed"), _task("cancelled"), _task("ready")]
    assert run_progress(tasks) == 50.0


def test_progress_is_zero_when_every_task_is_cancelled():
    assert run_progress([_task("cancelled")]) == 0.0
