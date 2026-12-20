"""Developer agent: write owned files from the approved OpenAPI contract, then the sandbox tests them."""

from __future__ import annotations

import asyncio
import fnmatch
import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project, Task
from app.services import gateway
from app.services.analyst import _extract_json_object
from app.services.cost import record_usage
from app.services.intelligence import intelligence_block
from app.services.memory import context_block
from app.services.sandbox import workspace_dir

DEVELOPER_MAX_TOKENS = 12000
DEVELOPER_API_MAX_TOKENS = 16384

_TASK_HINTS = {
    "database": (
        "Write a PostgreSQL schema in db/schema.sql for the approved API "
        "(sessions, bookings, payments, customers, admins). "
        "Also write db/requirements.txt containing only pytest==8.3.4 and "
        "db/test_schema.py that reads schema.sql and asserts the table names exist. "
        "Tests must pass with: pip install -r requirements.txt && pytest"
    ),
    "api_impl": (
        "Write at most 4 files under apps/api/: main.py (one compact FastAPI app, in-memory stores, "
        "all listed paths), requirements.txt (fastapi, httpx, pytest only — pin minor versions), "
        "tests/test_api.py (TestClient: GET /sessions, POST /bookings, one admin path). "
        "No Postgres, no real PayPal/SendGrid. Keep main.py under 220 lines; almost no comments. "
        "Tests: pip install -r requirements.txt && pytest"
    ),
    "integrate_fix": (
        "A git merge stopped on conflict. Rewrite only the ownership files so every "
        "conflict marker is gone and both sides keep the behavior the approved API needs. "
        "Return the full file contents, not a patch."
    ),
    "mobile_impl": (
        "Write a small Flutter Android app under apps/mobile that consumes the approved OpenAPI. "
        "Keep pubspec.yaml, lib/main.dart, and a widget or unit test under apps/mobile/test that asserts the screen source uses /bookings. "
        "Keep the http dependency in pubspec.yaml. The app calls the approved API over HTTP. "
        "If you rename the Flutter package in pubspec.yaml, update every test import of package:<name>/main.dart. "
        "One screen should call GET /bookings. Target Android only. "
        "The sandbox runs flutter pub get, flutter test, and flutter build apk --debug."
    ),
    "mobile_impl_maui": (
        "Write a small .NET MAUI app under apps/mobile that consumes the approved OpenAPI. "
        "Include a MAUI project targeting the selected mobile framework, one screen that calls GET /bookings, "
        "and apps/mobile/MobileApp.Tests/MobileApp.Tests.csproj targeting net8.0 with a test that asserts the screen source uses /bookings. "
        "Every test file must include using Xunit; or the test project must declare Using Include=\"Xunit\". "
        "Remove or fix the template UnitTest1.cs so the test project compiles. "
        "Keep Platforms/Android/AndroidManifest.xml and Resources beside the MAUI csproj. "
        "The sandbox runs dotnet restore, dotnet test, and dotnet build for the selected target."
    ),
    "web_impl": (
        "Write a small Next.js app under apps/web. "
        "apps/web/package.json must include next, react, react-dom, typescript, @types/react, and @types/node, and scripts "
        '{"test":"node --test","build":"next build"}. '
        "Add apps/web/next.config.js with experimental.cpus set to 1, apps/web/app/layout.tsx, apps/web/app/page.tsx with a booking form for the approved API, "
        "and apps/web/booking.test.js using node:test that asserts the page or client uses /sessions and /bookings. "
        "Keep the app small. The sandbox runs npm install, npm test, and npm run build."
    ),
    "change_impl": (
        "This repository already exists. Read the repository intelligence before you change anything. "
        "Implement only the approved requirements. Do not recreate the application from a scaffold. "
        "Keep existing tests passing and stay inside the ownership globs."
    ),
    "qa_change": (
        "Add or update tests for the approved change in this existing repository. "
        "Do not rewrite the application. Keep the tests runnable with the project's existing test command."
    ),
}


def _matches(rel: str, globs: list[str]) -> bool:
    for pattern in globs:
        pattern = pattern.replace("\\", "/")
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
        elif fnmatch.fnmatch(rel, pattern):
            return True
    return False


def _destination(root: Path, rel: str, globs: list[str]) -> Path:
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        raise ValueError(f"Refusing path {rel}")
    if globs and not _matches(rel, globs):
        raise ValueError(f"Path outside task ownership: {rel}")
    dest = (root / rel).resolve()
    if not dest.is_relative_to(root.resolve()):
        raise ValueError(f"Refusing path {rel}")
    return dest


def _salvage_truncated_developer_json(text: str) -> dict:
    """Recover when the coder model hits max_tokens mid-JSON."""
    start = text.find("{")
    if start < 0:
        raise ValueError("Developer response is not valid JSON")
    fragment = text[start:]
    suffixes = [
        '"}]}',
        '"} ]}',
        '"}]}',
        '"}',
        '"}]}',
        "]}",
        "}",
    ]
    for suffix in suffixes:
        try:
            data = json.loads(fragment + suffix)
            if isinstance(data, dict) and isinstance(data.get("files"), list) and data["files"]:
                return data
        except json.JSONDecodeError:
            continue
    raise ValueError("Developer response is not valid JSON")


def _parse_files(raw: str) -> tuple[str, list[dict]]:
    try:
        data = _extract_json_object(raw)
    except ValueError as exc:
        try:
            data = _salvage_truncated_developer_json(raw)
        except ValueError:
            snippet = raw.strip().replace("\n", " ")[:240]
            raise ValueError(
                f"Developer response is not valid JSON ({exc}). Starts with: {snippet}"
            ) from exc
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Developer response did not include files")
    summary = str(data.get("summary") or "Implementation files written.")[:500]
    return summary, files


def _load_openapi_dict(db: Session, project_id: str) -> dict:
    artifact = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "openapi")
        .order_by(Artifact.created_at.desc())
    )
    raw = ""
    if artifact and artifact.body.strip():
        raw = artifact.body
    else:
        path = workspace_dir(project_id) / "contracts" / "openapi.json"
        if path.is_file():
            raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("Approved OpenAPI contract was not found")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("OpenAPI artifact is not a JSON object")
    return data


def _contract_text(db: Session, project_id: str) -> str:
    return json.dumps(_load_openapi_dict(db, project_id), separators=(",", ":"))[:20000]


def _contract_paths_summary(db: Session, project_id: str) -> str:
    """Compact contract for large api_impl prompts (paths + schema names only)."""
    spec = _load_openapi_dict(db, project_id)
    lines = [f"API: {(spec.get('info') or {}).get('title', 'API')}"]
    paths = spec.get("paths") or {}
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            if not isinstance(op, dict):
                continue
            summary = (op.get("summary") or "").strip()
            lines.append(f"{method.upper()} {path}" + (f" — {summary}" if summary else ""))
    schemas = (spec.get("components") or {}).get("schemas") or {}
    if isinstance(schemas, dict) and schemas:
        lines.append("Schemas: " + ", ".join(sorted(schemas.keys())))
    text = "\n".join(lines)
    return text[:6000]


def instruction_key(task: Task) -> str:
    """Fix tasks reuse the original implementation key, including fix-api_impl-1."""
    if task.source_key:
        return task.source_key
    key = task.key or ""
    if key.startswith("fix-"):
        rest = key[4:]
        owner, sep, count = rest.rpartition("-")
        if sep and count.isdigit() and owner:
            return owner
    return key


def write_implementation(
    db: Session,
    *,
    project: Project,
    task: Task,
    feedback: str | None = None,
    root: Path | None = None,
) -> str:
    hint_key = instruction_key(task)
    if hint_key == "mobile_impl":
        keys = {item.profile_key for item in project.profiles}
        if "mobile-maui" in keys and "mobile-flutter" not in keys:
            hint_key = "mobile_impl_maui"
    hint = _TASK_HINTS.get(hint_key)
    if not hint:
        raise ValueError(f"No developer instructions for task {task.key}")
    if task.source_key:
        hint = (
            f"This is a defect fix for {task.source_key}. Stay inside the ownership globs. "
            + hint
        )
    if hint_key == "api_impl":
        contract = _contract_paths_summary(db, project.id)
        max_tokens = DEVELOPER_API_MAX_TOKENS
        file_cap = 4
    else:
        contract = _contract_text(db, project.id)
        max_tokens = DEVELOPER_MAX_TOKENS
        file_cap = 8
    system = (
        "You are the Developer agent for AppForge. "
        "Respond with ONE JSON object only, no markdown fence. "
        'Schema: {"summary":"one sentence","files":[{"path":"relative/path","content":"full file text"}]}. '
        f"At most {file_cap} files. Paths use forward slashes and stay inside the ownership globs. "
        "English only. The tests you write must fail if the behavior is missing."
    )
    user = (
        f"Task: {task.key} — {task.title}\n"
        f"Ownership: {', '.join(task.ownership_globs) or '(none)'}\n\n"
        f"{hint}\n\n"
        f"Approved API (paths summary):\n{contract}"
    )
    if feedback and feedback.strip():
        user += "\n\nThe previous attempt failed. Fix it.\n" + feedback.strip()[:4000]
    intelligence = intelligence_block(db, project.id)
    if intelligence:
        user += "\n\n" + intelligence
    memory = context_block(
        db,
        project_id=project.id,
        agent_key="developer",
        task_id=task.id,
        query=f"{task.key} {task.title} {feedback or ''}",
    )
    if memory:
        user += "\n\n" + memory

    def _invoke() -> str:
        usage: dict = {}
        raw = asyncio.run(
            gateway.complete_anthropic(
                model_class="coder",
                system=system,
                messages=[{"role": "user", "content": user}],
                max_tokens=max_tokens,
                timeout_seconds=240.0,
                usage_out=usage,
            )
        )
        if usage.get("model"):
            record_usage(
                db,
                project_id=project.id,
                model=str(usage["model"]),
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                agent_key=task.agent_key,
                task_id=task.id,
                cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
                cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
            )
        return raw

    parse_error: ValueError | None = None
    raw = _invoke()
    try:
        summary, files = _parse_files(raw)
    except ValueError as exc:
        parse_error = exc
        if hint_key == "api_impl" and re.search(r"truncat|not valid JSON", str(exc), re.I):
            user += (
                "\n\nYour last reply was truncated or invalid JSON. "
                "Return FEWER than 220 lines in main.py and only 3–4 small files."
            )
            raw = _invoke()
            summary, files = _parse_files(raw)
        else:
            raise parse_error from exc
    files = files[:file_cap]
    root = root or workspace_dir(project.id)
    written: list[str] = []
    for item in files[:file_cap]:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("path") or "")
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        dest = _destination(root, rel, list(task.ownership_globs or []))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        written.append(rel.replace("\\", "/"))
    if not written:
        raise ValueError("Developer response contained no writable files")
    return summary + "\n\nFiles:\n" + "\n".join(f"- {path}" for path in written)
