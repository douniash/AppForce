"""Inventory an existing repository before agents change it."""

from __future__ import annotations

import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project

_SKIP_DIRS = {".git", "node_modules", ".next", "__pycache__", ".dart_tool", "build", "dist"}
_ROUTE = re.compile(
    r"""(?:@\w+\.(get|post|put|patch|delete)|app\.(get|post|put|patch|delete)|router\.(get|post|put|patch|delete))\(\s*['"]([^'"]+)['"]""",
    re.IGNORECASE,
)
_ISSUE = re.compile(r"\b(TODO|FIXME|XXX)\b")


def scan_repository(root: Path) -> dict:
    files: list[str] = []
    modules: set[str] = set()
    tests: list[str] = []
    endpoints: list[str] = []
    schemas: list[str] = []
    issues: list[str] = []
    dependencies: dict[str, list[str]] = {}

    if not root.is_dir():
        return {
            "file_count": 0,
            "modules": [],
            "dependencies": {},
            "endpoints": [],
            "schemas": [],
            "tests": [],
            "known_issues": ["Repository checkout is missing."],
        }

    for path in root.rglob("*"):
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        files.append(rel)
        top = rel.split("/", 1)[0]
        if top and top != rel:
            modules.add(top)
        name = path.name.lower()
        if "test" in name or "/tests/" in f"/{rel}/":
            tests.append(rel)
        if name in {"schema.sql", "schema.prisma"} or rel.endswith("/schema.sql"):
            schemas.append(rel)
        if name in {"package.json", "requirements.txt", "pubspec.yaml", "pyproject.toml"}:
            dependencies[rel] = _dependency_names(path)
        if path.suffix in {".py", ".js", ".ts", ".tsx"} and path.stat().st_size < 200_000:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for match in _ROUTE.finditer(text):
                method = next(group for group in match.groups()[:3] if group)
                endpoints.append(f"{method.upper()} {match.group(4)}")
            for match in _ISSUE.finditer(text):
                issues.append(f"{rel}: {match.group(1)}")
                if len(issues) >= 20:
                    break

    openapi = root / "contracts" / "openapi.json"
    if openapi.is_file():
        endpoints.extend(_openapi_paths(openapi))

    return {
        "file_count": len(files),
        "modules": sorted(modules),
        "dependencies": dependencies,
        "endpoints": sorted(set(endpoints))[:80],
        "schemas": schemas[:40],
        "tests": tests[:80],
        "known_issues": issues[:20],
        "sample_files": files[:40],
    }


def store_intelligence(db: Session, project: Project, root: Path, *, task_id: str | None = None) -> dict:
    report = scan_repository(root)
    db.add(
        Artifact(
            project_id=project.id,
            task_id=task_id,
            type="repository_intelligence",
            title="Repository intelligence",
            body=json.dumps(report, indent=2),
        )
    )
    db.flush()
    return report


def latest_intelligence(db: Session, project_id: str) -> dict | None:
    row = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "repository_intelligence")
        .order_by(Artifact.created_at.desc())
    )
    if not row or not row.body:
        return None
    try:
        data = json.loads(row.body)
    except json.JSONDecodeError:
        return {"known_issues": [row.body[:500]]}
    return data if isinstance(data, dict) else None


def intelligence_block(db: Session, project_id: str) -> str:
    report = latest_intelligence(db, project_id)
    if not report:
        return ""
    return "Repository intelligence (read before changing the existing code):\n" + json.dumps(report)[:3500]


def _dependency_names(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if path.name == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        names = list((data.get("dependencies") or {}).keys()) + list((data.get("devDependencies") or {}).keys())
        return names[:40]
    if path.name == "pubspec.yaml":
        return [line.split(":", 1)[0].strip() for line in text.splitlines() if line.startswith("  ") and ":" in line][:40]
    names = []
    for line in text.splitlines():
        item = line.strip()
        if item and not item.startswith("#"):
            names.append(re.split(r"[<>=!~\[]", item, maxsplit=1)[0].strip())
    return names[:40]


def _openapi_paths(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    found = []
    for route, item in (data.get("paths") or {}).items():
        if isinstance(item, dict):
            for method in item:
                if method.lower() in {"get", "post", "put", "patch", "delete"}:
                    found.append(f"{method.upper()} {route}")
    return found
