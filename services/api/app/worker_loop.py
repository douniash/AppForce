"""Compatibility entry point. The worker process lives in workers/runner."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WORKERS = _REPO_ROOT / "workers"
if str(_WORKERS) not in sys.path:
    sys.path.insert(0, str(_WORKERS))

from runner.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
