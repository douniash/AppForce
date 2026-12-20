"""Dependency findings that can block a merge approval."""

from __future__ import annotations

import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact

_SEVERITY = re.compile(r"\b(critical|high|moderate|low)\b", re.IGNORECASE)


def parse_scan_output(text: str) -> dict:
    findings: list[dict] = []
    payload = _extract_json(text)
    parsed_json = payload is not None
    if isinstance(payload, dict):
        findings.extend(_from_npm(payload))
        findings.extend(_from_pip_audit(payload))
    elif isinstance(payload, list):
        findings.extend(_from_pip_audit({"dependencies": payload}))
    if not findings and not parsed_json:
        for line in text.splitlines():
            match = _SEVERITY.search(line)
            if match and ("vulnerab" in line.lower() or "cve-" in line.lower()):
                findings.append(
                    {
                        "severity": match.group(1).lower(),
                        "package": "unknown",
                        "detail": line.strip()[:240],
                    }
                )
    unique: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for item in findings:
        key = (item["severity"], item["package"], item["detail"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    critical = sum(1 for item in unique if item["severity"] == "critical")
    return {"critical": critical, "findings": unique[:20]}


def _extract_json(text: str):
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        try:
            payload, _end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        return payload
    return None


def latest_scan(db: Session, project_id: str) -> dict | None:
    row = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "security_scan")
        .order_by(Artifact.created_at.desc())
    )
    if not row or not row.body:
        return None
    try:
        data = json.loads(row.body)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def merge_block_reason(db: Session, project_id: str) -> str | None:
    scan = latest_scan(db, project_id)
    if scan and int(scan.get("critical") or 0) > 0:
        return "A critical dependency finding blocks merge."
    ci = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "ci_status")
        .order_by(Artifact.created_at.desc())
    )
    if ci and ci.body and "failure" in ci.body.lower() and "success" not in ci.body.lower():
        return "GitHub Actions failed. Merge stays blocked until CI is green."
    return None


def scan_workspace(root: Path) -> dict:
    chunks: list[str] = []
    for relative in (
        "apps/web/package-lock.json",
        "apps/api/requirements.txt",
        "apps/mobile/pubspec.yaml",
    ):
        path = root / relative
        if path.is_file():
            chunks.append(path.read_text(encoding="utf-8", errors="replace")[:4000])
    return parse_scan_output("\n".join(chunks))


def run_dependency_scan(project_id: str, root: Path) -> dict:
    from app.services.sandbox import run_command

    findings: list[dict] = []
    notes: list[str] = []
    try:
        if (root / "apps" / "web" / "package.json").is_file():
            result = run_command(
                project_id=project_id,
                image="node:22",
                workdir="/workspace/apps/web",
                command=["npm", "audit", "--json"],
                host_root=root,
                timeout_seconds=180,
            )
            parsed = parse_scan_output(result.stdout or result.stderr)
            findings.extend(parsed["findings"])
        if (root / "apps" / "api" / "requirements.txt").is_file():
            result = run_command(
                project_id=project_id,
                image="python:3.12-slim",
                workdir="/workspace/apps/api",
                command=["sh", "-c", "pip install pip-audit && pip-audit -r requirements.txt -f json"],
                host_root=root,
                timeout_seconds=180,
            )
            parsed = parse_scan_output(result.stdout or result.stderr)
            findings.extend(parsed["findings"])
        if (root / "apps" / "mobile" / "pubspec.yaml").is_file():
            notes.append("Flutter has no dependency audit command in this sandbox.")
    except RuntimeError as exc:
        return {"critical": 0, "findings": [], "status": "unavailable", "detail": str(exc)[:400]}
    critical = sum(1 for item in findings if item.get("severity") == "critical")
    return {"critical": critical, "findings": findings[:20], "status": "completed", "notes": notes}


def store_scan(db: Session, project_id: str, result: dict) -> Artifact:
    artifact = Artifact(
        project_id=project_id,
        type="security_scan",
        title="Dependency scan",
        body=json.dumps(result),
    )
    db.add(artifact)
    db.flush()
    if int(result.get("critical") or 0) > 0:
        from app.services.cost import notify_once

        notify_once(
            db,
            project_id=project_id,
            type=f"security.critical.{project_id[:8]}",
            title="Critical dependency finding",
            body="A critical dependency finding blocks merge until it is resolved.",
        )
    return artifact


def _from_npm(payload: dict) -> list[dict]:
    findings: list[dict] = []
    vulns = payload.get("vulnerabilities")
    if isinstance(vulns, dict):
        for name, item in vulns.items():
            if not isinstance(item, dict):
                continue
            severity = str(item.get("severity") or "low").lower()
            findings.append({"severity": severity, "package": name, "detail": str(item.get("via") or "")[:240]})
    return findings


def _from_pip_audit(payload: dict) -> list[dict]:
    findings: list[dict] = []
    rows = payload.get("dependencies")
    if not isinstance(rows, list):
        return findings
    for row in rows:
        if not isinstance(row, dict):
            continue
        for vuln in row.get("vulns") or []:
            if not isinstance(vuln, dict):
                continue
            findings.append(
                {
                    "severity": str(vuln.get("severity") or "high").lower(),
                    "package": str(row.get("name") or "unknown"),
                    "detail": str(vuln.get("id") or vuln.get("description") or "")[:240],
                }
            )
    return findings
