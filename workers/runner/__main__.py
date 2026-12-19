"""Start the factory worker: python -m runner"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_API_ROOT = _REPO_ROOT / "services" / "api"
_WORKERS_ROOT = _REPO_ROOT / "workers"
for path in (_API_ROOT, _WORKERS_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.db import SessionLocal
from app.services.schema import upgrade_schema
from runner.jobs import poll_forever

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("appforge.worker")


def main() -> None:
    logger.info("AppForge factory worker starting (Ctrl+C to stop)")
    upgrade_schema()
    try:
        poll_forever(SessionLocal, sleep_seconds=2.0)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
        sys.exit(0)


if __name__ == "__main__":
    main()
