"""Poll the jobs table and execute factory work. Run: python -m app.worker_loop"""

from __future__ import annotations

import logging
import sys

from app.db import SessionLocal
from app.services.worker_runner import poll_forever

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("appforge.worker")


def main() -> None:
    logger.info("AppForge factory worker starting (Ctrl+C to stop)")
    try:
        poll_forever(SessionLocal, sleep_seconds=2.0)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
        sys.exit(0)


if __name__ == "__main__":
    main()