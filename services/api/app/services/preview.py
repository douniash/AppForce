"""Start a web preview container bound only to localhost."""

from __future__ import annotations

import http.client
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.services.docker_status import docker_env, docker_executable

_REPO_ROOT = Path(__file__).resolve().parents[4]
PREVIEW_ROOT = _REPO_ROOT / "data" / "preview"
_PORT_BASE = 41000
_API_PORT_BASE = 42000

_SERVER_JS = r"""
const http = require('http');
const fs = require('fs');
const path = require('path');

const root = '/workspace';
const previewRoot = '/preview';
const apiPort = process.env.API_PORT || '';

function send(res, code, type, body) {
  res.writeHead(code, { 'content-type': type });
  res.end(body);
}

function proxy(req, res) {
  if (!apiPort) {
    send(res, 502, 'application/json', '{"detail":"API preview is not running"}');
    return;
  }
  const upstream = http.request({
    hostname: 'host.docker.internal',
    port: Number(apiPort),
    path: req.url.replace(/^\/api/, '') || '/',
    method: req.method,
    headers: Object.assign({}, req.headers, { host: '127.0.0.1:' + apiPort }),
  }, (incoming) => {
    res.writeHead(incoming.statusCode || 502, incoming.headers);
    incoming.pipe(res);
  });
  upstream.on('error', () => {
    send(res, 502, 'application/json', '{"detail":"API preview is not reachable"}');
  });
  req.pipe(upstream);
}

function serveFile(res, file) {
  fs.readFile(file, (err, data) => {
    if (err) {
      send(res, 404, 'text/plain', 'Not found');
      return;
    }
    const ext = path.extname(file);
    const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
    send(res, 200, types[ext] || 'application/octet-stream', data);
  });
}

http.createServer((req, res) => {
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  if (urlPath === '/api' || urlPath.startsWith('/api/')) {
    proxy(req, res);
    return;
  }
  if (urlPath === '/' || urlPath === '/index.html') {
    const workspaceIndex = path.join(root, 'index.html');
    const previewIndex = path.join(previewRoot, 'index.html');
    if (fs.existsSync(workspaceIndex)) {
      serveFile(res, workspaceIndex);
      return;
    }
    serveFile(res, previewIndex);
    return;
  }
  const file = path.normalize(path.join(root, urlPath));
  if (!file.startsWith(root)) {
    send(res, 403, 'text/plain', 'Forbidden');
    return;
  }
  serveFile(res, file);
}).listen(3000, '0.0.0.0');
"""

_INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>App preview</title>
  <link rel="stylesheet" href="/styles/theme.css">
  <style>
    body { font-family: sans-serif; margin: 2rem; background: var(--color-background, #0c1220); color: var(--color-text, #f8fafc); }
    h1 { margin-bottom: 0.25rem; }
    .muted { color: var(--color-text-muted, #94a3b8); }
    .card { border: 1px solid var(--color-border, #334155); border-radius: 12px; padding: 1rem; margin: 0.75rem 0; background: var(--color-surface, transparent); }
    button, input, select { font: inherit; padding: 0.4rem 0.6rem; }
    form { display: grid; gap: 0.5rem; max-width: 28rem; margin-top: 1.5rem; }
    pre { white-space: pre-wrap; }
  </style>
</head>
<body>
  <h1>Class schedule</h1>
  <p class="muted">Local preview of the generated booking app.</p>
  <p id="status">Loading sessions…</p>
  <div id="sessions"></div>
  <form id="book">
    <label>Session <select id="session" required></select></label>
    <label>Name <input id="name" required></label>
    <label>Email <input id="email" type="email" required></label>
    <button type="submit">Book session</button>
  </form>
  <pre id="result"></pre>
  <script>
    const statusEl = document.getElementById('status');
    const sessionsEl = document.getElementById('sessions');
    const selectEl = document.getElementById('session');
    const resultEl = document.getElementById('result');

    function when(value) {
      const date = new Date(value);
      return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
    }

    async function loadSessions() {
      const response = await fetch('/api/sessions');
      if (!response.ok) {
        statusEl.textContent = 'The preview API did not return sessions.';
        return;
      }
      const rows = await response.json();
      if (!Array.isArray(rows) || rows.length === 0) {
        statusEl.textContent = 'No upcoming sessions.';
        return;
      }
      statusEl.textContent = rows.length + ' upcoming sessions';
      sessionsEl.innerHTML = '';
      selectEl.innerHTML = '';
      for (const row of rows) {
        const card = document.createElement('div');
        card.className = 'card';
        card.innerHTML = '<strong>' + (row.title || 'Session') + '</strong>'
          + '<div class="muted">' + when(row.starts_at) + ' · '
          + (row.spots_left ?? '?') + ' spots left · EUR ' + (row.price ?? '') + '</div>';
        sessionsEl.appendChild(card);
        const option = document.createElement('option');
        option.value = row.id;
        option.textContent = (row.title || 'Session') + ' · ' + when(row.starts_at);
        selectEl.appendChild(option);
      }
    }

    document.getElementById('book').addEventListener('submit', async (event) => {
      event.preventDefault();
      const response = await fetch('/api/bookings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: selectEl.value,
          name: document.getElementById('name').value,
          email: document.getElementById('email').value,
        }),
      });
      const body = await response.json();
      resultEl.textContent = JSON.stringify(body, null, 2);
      if (response.ok) await loadSessions();
    });

    loadSessions().catch((error) => {
      statusEl.textContent = error.message;
    });
  </script>
</body>
</html>
"""


def preview_port(project_id: str) -> int:
    digest = int(project_id.replace("-", "")[:6] or "0", 16)
    return _PORT_BASE + (digest % 500)


def api_preview_port(project_id: str) -> int:
    digest = int(project_id.replace("-", "")[:6] or "0", 16)
    return _API_PORT_BASE + (digest % 500)


def preview_name(project_id: str) -> str:
    return f"appforge-preview-{project_id[:8]}"


def api_preview_name(project_id: str) -> str:
    return f"appforge-preview-api-{project_id[:8]}"


def preview_command(web: Path) -> str:
    package = json.loads((web / "package.json").read_text(encoding="utf-8"))
    scripts = package.get("scripts") or {}
    deps = {**(package.get("dependencies") or {}), **(package.get("devDependencies") or {})}
    install = "npm install && " if deps or (web / "package-lock.json").is_file() else ""
    if "start" in scripts:
        return install + "npm start"
    if "next" in deps:
        build = "npm run build && " if "build" in scripts else ""
        return install + build + "npx next start -H 0.0.0.0 -p 3000"
    return install + "node /preview/server.js"


def preview_status(project_id: str) -> dict:
    port = preview_port(project_id)
    running = _container_running(preview_name(project_id))
    url = f"http://127.0.0.1:{port}"
    reachable = running and _http_ok(f"{url}/")
    return {
        "project_id": project_id,
        "url": url if running else None,
        "port": port,
        "status": "running" if running else "stopped",
        "reachable": reachable,
    }


def start_web_preview(project_id: str, host_root: Path) -> dict:
    web = host_root / "apps" / "web"
    if not (web / "package.json").is_file() and (host_root / "package.json").is_file():
        web = host_root
    if not (web / "package.json").is_file():
        raise RuntimeError("apps/web has no package.json to preview")
    exe = docker_executable()
    if not exe:
        raise RuntimeError("Docker CLI not installed")
    stop_preview(project_id)
    preview_dir = _write_preview_files(project_id, web)
    api_port = None
    api_root = host_root / "apps" / "api"
    if not (api_root / "main.py").is_file() and (host_root / "main.py").is_file():
        api_root = host_root
    if (api_root / "main.py").is_file():
        api_port = _start_api_preview(project_id, api_root)
    port = preview_port(project_id)
    name = preview_name(project_id)
    command = preview_command(web)
    argv = [
        exe,
        "run",
        "-d",
        "--name",
        name,
        "--label",
        f"appforge.project_id={project_id}",
        "--label",
        "appforge.role=preview",
        "--add-host",
        "host.docker.internal:host-gateway",
        "-p",
        f"127.0.0.1:{port}:3000",
        "-v",
        f"{web}:/workspace",
        "-v",
        f"{preview_dir}:/preview",
        "-w",
        "/workspace",
    ]
    if api_port:
        argv.extend(["-e", f"API_PORT={api_port}"])
    argv.extend(["node:22", "sh", "-c", command])
    result = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=60,
        env=docker_env(),
        check=False,
    )
    if result.returncode != 0:
        stop_preview(project_id)
        detail = (result.stderr or result.stdout or "preview failed").strip()
        raise RuntimeError(detail[-800:])
    try:
        _wait_for_preview(name, f"http://127.0.0.1:{port}/")
    except RuntimeError:
        stop_preview(project_id)
        raise
    return preview_status(project_id)


def stop_preview(project_id: str) -> None:
    exe = docker_executable()
    if not exe:
        return
    for name in (preview_name(project_id), api_preview_name(project_id)):
        subprocess.run(
            [exe, "rm", "-f", name],
            capture_output=True,
            text=True,
            timeout=30,
            env=docker_env(),
            check=False,
        )
    remember_preview_branch(project_id, None)


def preview_index_html(web: Path) -> str:
    """Fallback page that loads the project's own stylesheets so ticket changes are visible."""
    links: list[str] = []
    if web.is_dir():
        for css in sorted(web.rglob("*.css")):
            if any(part in {"node_modules", ".git", ".next"} for part in css.parts):
                continue
            rel = css.relative_to(web).as_posix()
            links.append(f'  <link rel="stylesheet" href="/{rel}">')
    if not links:
        return _INDEX_HTML
    injected = "\n".join(links) + "\n</head>"
    return _INDEX_HTML.replace("</head>", injected, 1)


def remember_preview_branch(project_id: str, branch: str | None) -> None:
    preview_dir = PREVIEW_ROOT / project_id
    preview_dir.mkdir(parents=True, exist_ok=True)
    marker = preview_dir / "branch.txt"
    if branch:
        marker.write_text(branch, encoding="utf-8")
    elif marker.exists():
        marker.unlink()


def remembered_preview_branch(project_id: str) -> str | None:
    marker = PREVIEW_ROOT / project_id / "branch.txt"
    if not marker.is_file():
        return None
    value = marker.read_text(encoding="utf-8").strip()
    return value or None


def _write_preview_files(project_id: str, web: Path | None = None) -> Path:
    preview_dir = PREVIEW_ROOT / project_id
    preview_dir.mkdir(parents=True, exist_ok=True)
    (preview_dir / "server.js").write_text(_SERVER_JS, encoding="utf-8")
    (preview_dir / "index.html").write_text(preview_index_html(web) if web else _INDEX_HTML, encoding="utf-8")
    return preview_dir


def _start_api_preview(project_id: str, api_root: Path) -> int:
    exe = docker_executable()
    if not exe:
        raise RuntimeError("Docker CLI not installed")
    port = api_preview_port(project_id)
    name = api_preview_name(project_id)
    install = "pip install -r requirements.txt && " if (api_root / "requirements.txt").is_file() else ""
    result = subprocess.run(
        [
            exe,
            "run",
            "-d",
            "--name",
            name,
            "--label",
            f"appforge.project_id={project_id}",
            "--label",
            "appforge.role=preview",
            "-p",
            f"127.0.0.1:{port}:8000",
            "-v",
            f"{api_root}:/workspace",
            "-w",
            "/workspace",
            "python:3.12-slim",
            "sh",
            "-c",
            install + "pip install uvicorn && uvicorn main:app --host 0.0.0.0 --port 8000",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env=docker_env(),
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "API preview failed").strip()
        raise RuntimeError(detail[-800:])
    try:
        _wait_for_preview(name, f"http://127.0.0.1:{port}/sessions", timeout_seconds=90)
    except RuntimeError:
        stop_preview(project_id)
        raise
    return port


def _wait_for_preview(name: str, url: str, timeout_seconds: int = 30) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if _container_exited(name):
            detail = _container_logs(name)
            raise RuntimeError(detail or "Preview container exited")
        if _container_running(name) and _http_ok(url):
            return
        time.sleep(0.5)
    detail = _container_logs(name)
    raise RuntimeError(detail or "Preview did not become ready")


def _http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return 200 <= response.status < 500
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, http.client.HTTPException):
        return False


def _container_exited(name: str) -> bool:
    exe = docker_executable()
    if not exe:
        return False
    result = subprocess.run(
        [exe, "inspect", "-f", "{{.State.Status}}", name],
        capture_output=True,
        text=True,
        timeout=15,
        env=docker_env(),
        check=False,
    )
    return result.returncode == 0 and result.stdout.strip() in {"exited", "dead"}


def _container_logs(name: str) -> str:
    exe = docker_executable()
    if not exe:
        return ""
    result = subprocess.run(
        [exe, "logs", name],
        capture_output=True,
        text=True,
        timeout=15,
        env=docker_env(),
        check=False,
    )
    return ((result.stdout or "") + (result.stderr or "")).strip()[-800:]


def _container_running(name: str) -> bool:
    exe = docker_executable()
    if not exe:
        return False
    result = subprocess.run(
        [exe, "inspect", "-f", "{{.State.Running}}", name],
        capture_output=True,
        text=True,
        timeout=15,
        env=docker_env(),
        check=False,
    )
    return result.returncode == 0 and result.stdout.strip() == "true"
