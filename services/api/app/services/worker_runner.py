"""Compatibility import. The worker implementation lives in workers/runner."""

from __future__ import annotations

import sys
from pathlib import Path

_WORKERS = Path(__file__).resolve().parents[4] / "workers"
if str(_WORKERS) not in sys.path:
    sys.path.insert(0, str(_WORKERS))

from runner.jobs import (  # noqa: E402
    claim_next_job,
    poll_forever,
    process_job,
    reclaim_abandoned_jobs,
    reclaim_stale_jobs,
    run_once,
)

__all__ = [
    "claim_next_job",
    "poll_forever",
    "process_job",
    "reclaim_abandoned_jobs",
    "reclaim_stale_jobs",
    "run_once",
]
