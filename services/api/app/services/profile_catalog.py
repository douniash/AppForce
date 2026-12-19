"""Load stack profile data from profiles/. Profiles contain commands and scaffolds, not approvals."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
PROFILES_ROOT = _REPO_ROOT / "profiles"


@lru_cache(maxsize=8)
def load_profile(key: str) -> dict:
    path = PROFILES_ROOT / key / "profile.json"
    if not path.is_file():
        raise RuntimeError(f"Profile data missing: {key}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("key") != key:
        raise RuntimeError(f"Profile key mismatch: {key}")
    return data


def scaffold_text(profile_key: str, relative_path: str) -> str:
    path = PROFILES_ROOT / profile_key / "scaffold" / relative_path
    if not path.is_file():
        raise RuntimeError(f"Profile scaffold missing: {profile_key}/{relative_path}")
    return path.read_text(encoding="utf-8")


def profile_for_task(task_key: str) -> tuple[str, dict | None]:
    if task_key in load_profile("web-next")["task_keys"]:
        return "web-next", None
    if task_key in load_profile("mobile-maui")["task_keys"]:
        return "mobile-maui", None
    rest = load_profile("rest-fastapi")
    for name, spec in rest["tasks"].items():
        if task_key in spec["task_keys"]:
            return "rest-fastapi", spec
    return "rest-fastapi", rest["tasks"][rest["default_task"]]
