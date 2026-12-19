"""Run EV-MOBILE-01: MAUI build for the declared target against the booking OpenAPI."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_ROOT = ROOT / "services" / "api"
sys.path.insert(0, str(API_ROOT))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models.tables import EvalRun  # noqa: E402
from app.services.sandbox import prepare_workspace, run_commands, scaffold_mobile_project  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixture"
OPENAPI = """{
  "openapi": "3.0.3",
  "info": {"title": "EV-API-01 Booking", "version": "0.1.0"},
  "paths": {
    "/bookings": {
      "get": {"responses": {"200": {"description": "list"}}},
      "post": {"responses": {"200": {"description": "create"}}}
    }
  }
}
"""


def _write_fixture(root: Path) -> None:
    contracts = root / "contracts"
    contracts.mkdir(parents=True, exist_ok=True)
    (contracts / "openapi.json").write_text(OPENAPI, encoding="utf-8")
    scaffold_mobile_project(root, "android")
    page = root / "apps" / "mobile" / "MainPage.xaml.cs"
    if page.is_file():
        text = page.read_text(encoding="utf-8")
        if "/bookings" not in text:
            page.write_text(text + "\n// consumes GET /bookings from EV-API-01\n", encoding="utf-8")
    test = root / "apps" / "mobile" / "MobileApp.Tests" / "BookingClientTests.cs"
    test.write_text(
        "using Xunit;\n"
        "using System.IO;\n"
        "public class BookingClientTests\n"
        "{\n"
        "    [Fact]\n"
        "    public void Screen_uses_bookings_path()\n"
        "    {\n"
        "        var dir = new DirectoryInfo(AppContext.BaseDirectory);\n"
        "        while (dir != null && !File.Exists(Path.Combine(dir.FullName, \"MainPage.xaml.cs\")))\n"
        "            dir = dir.Parent;\n"
        "        var source = File.ReadAllText(Path.Combine(dir!.FullName, \"MainPage.xaml.cs\"));\n"
        "        Assert.Contains(\"/bookings\", source);\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    unit = test.parent / "UnitTest1.cs"
    if unit.exists():
        unit.unlink()


def _run(root: Path) -> tuple[int, str]:
    image, workdir, commands = prepare_workspace(
        "ev-mobile-01", "mobile_impl", root, mobile_target="android"
    )
    result = run_commands(
        project_id="ev-mobile-01",
        image=image,
        workdir=workdir,
        commands=commands,
        host_root=root,
        timeout_seconds=900,
    )
    detail = (result.stdout or "") + "\n" + (result.stderr or "")
    return result.exit_code, detail[-2000:]


def main() -> int:
    Base.metadata.create_all(bind=engine)
    started = datetime.now(timezone.utc)
    failures: list[str] = []
    root = FIXTURE
    if root.exists():
        import shutil

        shutil.rmtree(root)
    root.mkdir(parents=True)
    try:
        _write_fixture(root)
        code, detail = _run(root)
        if code != 0:
            failures.append(f"Android MAUI build failed: {detail}")
        broken = root / "apps" / "mobile" / "MobileApp.csproj"
        if broken.is_file():
            broken.write_text("<Project></Project>\n", encoding="utf-8")
            fail_code, _ = _run(root)
            if fail_code == 0:
                failures.append("Intentional mobile build failure returned exit code 0")
    except Exception as exc:  # pragma: no cover - eval guard
        failures.append(str(exc))

    status = "passed" if not failures else "failed"
    detail = "EV-MOBILE-01 passed" if not failures else "\n".join(failures)
    db = SessionLocal()
    try:
        db.add(
            EvalRun(
                case_key="EV-MOBILE-01",
                status=status,
                detail=detail[:4000],
                started_at=started,
                finished_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()
    print(detail)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
