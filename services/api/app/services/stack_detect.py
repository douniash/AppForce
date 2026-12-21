"""Detect stack profiles and unknown technologies in a repository checkout."""

from __future__ import annotations

import json
from pathlib import Path

ACTIVE_PROFILES = ("web-next", "rest-fastapi", "mobile-flutter")
_SKIP = {".git", "node_modules", ".next", "__pycache__", ".dart_tool", "build", "dist"}
_UNKNOWN_MARKERS = {
    "django": "Django",
    "flask": "Flask",
    "rails": "Ruby on Rails",
    "vue": "Vue",
    "angular": "Angular",
    "laravel": "Laravel",
    "spring": "Spring",
}


def detect_stack(root: Path) -> dict:
    profiles: set[str] = set()
    languages: set[str] = set()
    manifests: list[str] = []
    unknown: set[str] = set()
    if not root.is_dir():
        return {
            "profiles": [],
            "languages": [],
            "manifests": [],
            "unknown": ["Repository checkout is missing."],
        }

    for path in root.rglob("*"):
        if any(part in _SKIP for part in path.parts) or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        name = path.name.lower()
        suffix = path.suffix.lower()
        if suffix == ".py":
            languages.add("Python")
        elif suffix in {".ts", ".tsx", ".js", ".jsx"}:
            languages.add("JavaScript/TypeScript")
        elif suffix == ".dart":
            languages.add("Dart")
        if name in {"package.json", "requirements.txt", "pyproject.toml", "pubspec.yaml"}:
            manifests.append(rel)
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            if name == "package.json":
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    data = {}
                deps = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}
                if "next" in deps:
                    profiles.add("web-next")
                elif "react" in deps:
                    unknown.add("React without Next.js")
            if name in {"requirements.txt", "pyproject.toml"} and "fastapi" in text:
                profiles.add("rest-fastapi")
            if name == "pubspec.yaml" and "flutter" in text:
                profiles.add("mobile-flutter")
            for marker, label in _UNKNOWN_MARKERS.items():
                if marker in text:
                    unknown.add(label)

    return {
        "profiles": [key for key in ACTIVE_PROFILES if key in profiles],
        "languages": sorted(languages),
        "manifests": manifests[:40],
        "unknown": sorted(unknown),
    }
