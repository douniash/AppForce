"""Run an allowlisted command in a one-shot project container. One mount: the project worktree at /workspace."""

from __future__ import annotations

import re
import shlex
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import subprocess

from app.services.docker_status import docker_env, docker_executable
from app.services.profile_catalog import load_profile, profile_for_task, scaffold_text

_REPO_ROOT = Path(__file__).resolve().parents[4]  # services/api/app/services -> repo root
WORKSPACES_ROOT = _REPO_ROOT / "data" / "workspaces"


def _mobile_profile(profile_key: str = "mobile-flutter") -> dict:
    return load_profile(profile_key)


def _mobile_image_paths(profile_key: str) -> tuple[Path, str]:
    profile = _mobile_profile(profile_key)
    return _REPO_ROOT / profile["dockerfile"], profile["image"]

# Below the spec ceiling (4 CPU / 8 GB) so a first pull does not starve the host.
_CPUS = "2"
_MEMORY = "4g"
_PIDS = "256"
_OUTPUT_LIMIT = 200_000


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    command: list[str]
    image: str


def workspace_dir(project_id: str) -> Path:
    path = WORKSPACES_ROOT / project_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_if_missing(path: Path, content: str) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def ensure_mobile_image(profile_key: str = "mobile-flutter") -> str:
    """Build the pinned mobile sandbox image when it is missing."""
    from app.services.docker_status import docker_executable

    dockerfile, image = _mobile_image_paths(profile_key)
    exe = docker_executable()
    if not exe:
        raise RuntimeError("sandbox_unavailable: Docker CLI not installed")
    inspect = subprocess.run(
        [exe, "image", "inspect", image],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspect.returncode == 0:
        return image
    built = subprocess.run(
        [exe, "build", "-t", image, "-f", str(dockerfile), str(dockerfile.parent)],
        capture_output=True,
        text=True,
        check=False,
    )
    if built.returncode != 0:
        detail = (built.stderr or built.stdout or "mobile image build failed").strip()
        raise RuntimeError(detail[-1500:])
    return image


def detect_mobile_profile(root: Path, requested: str | None = None) -> str:
    mobile_root = root / "apps" / "mobile"
    if mobile_root.is_dir() and (mobile_root / "pubspec.yaml").is_file():
        return "mobile-flutter"
    if mobile_root.is_dir() and any(mobile_root.rglob("*.csproj")):
        return "mobile-maui"
    if requested in ("mobile-flutter", "mobile-maui"):
        return requested
    return "mobile-flutter"


def scaffold_flutter_project(root: Path) -> None:
    """Create a Flutter Android app and the booking screen test when pubspec.yaml is absent."""
    mobile_root = root / "apps" / "mobile"
    created = not (mobile_root / "pubspec.yaml").is_file()
    if created:
        image = ensure_mobile_image("mobile-flutter")
        mobile_root.mkdir(parents=True, exist_ok=True)
        script = _mobile_profile("mobile-flutter")["scaffold_command"]
        result = run_command(
            project_id="mobile-scaffold",
            image=image,
            workdir="/workspace/apps/mobile",
            command=["sh", "-c", script],
            timeout_seconds=300,
            host_root=root,
        )
        if result.exit_code != 0:
            detail = (result.stderr or result.stdout or "flutter scaffold failed").strip()
            raise RuntimeError(detail[-1500:])
    _write_flutter_scaffold_files(mobile_root, overwrite=created)


def _write_flutter_scaffold_files(mobile_root: Path, *, overwrite: bool) -> None:
    for relative in ("lib/main.dart", "test/booking_screen_test.dart"):
        path = mobile_root / relative
        if overwrite or not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(scaffold_text("mobile-flutter", relative), encoding="utf-8")
    widget_test = mobile_root / "test" / "widget_test.dart"
    if widget_test.exists():
        widget_test.unlink()
    repair_flutter_tests(mobile_root.parent.parent)


_PUBSPEC_NAME = re.compile(r"^name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$", re.MULTILINE)
_MAIN_PACKAGE_IMPORT = re.compile(r"package:([A-Za-z_][A-Za-z0-9_]*)/main\.dart")


def flutter_package_name(mobile_root: Path) -> str | None:
    pubspec = mobile_root / "pubspec.yaml"
    if not pubspec.is_file():
        return None
    match = _PUBSPEC_NAME.search(pubspec.read_text(encoding="utf-8"))
    return match.group(1) if match else None


def repair_flutter_tests(root: Path) -> None:
    """Point leftover package: imports at the current pubspec name after a rename."""
    mobile_root = root / "apps" / "mobile"
    ensure_flutter_http_dependency(mobile_root)
    name = flutter_package_name(mobile_root)
    test_dir = mobile_root / "test"
    if not name or not test_dir.is_dir():
        return
    for path in test_dir.glob("*.dart"):
        text = path.read_text(encoding="utf-8")
        updated = _MAIN_PACKAGE_IMPORT.sub(f"package:{name}/main.dart", text)
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def ensure_flutter_http_dependency(mobile_root: Path) -> None:
    """Keep the http package in pubspec.yaml so Flutter API calls can compile."""
    pubspec = mobile_root / "pubspec.yaml"
    if not pubspec.is_file():
        return
    text = pubspec.read_text(encoding="utf-8")
    if re.search(r"(?m)^\s+http\s*:", text):
        return
    if "dependencies:" not in text:
        return
    updated = text.replace("dependencies:\n", "dependencies:\n  http: ^1.2.2\n", 1)
    if updated != text:
        pubspec.write_text(updated, encoding="utf-8")


def scaffold_mobile_project(root: Path, target: str | None, profile_key: str | None = None) -> None:
    """Create the mobile app for the project profile when the worktree has no mobile sources."""
    chosen = detect_mobile_profile(root, profile_key)
    if chosen == "mobile-flutter":
        scaffold_flutter_project(root)
        return
    mobile_root = root / "apps" / "mobile"
    if mobile_root.is_dir() and any(mobile_root.rglob("*.csproj")):
        repair_mobile_tests(root)
        return
    image = ensure_mobile_image("mobile-maui")
    mobile_root.mkdir(parents=True, exist_ok=True)
    tfm = mobile_tfm(target)
    script = _mobile_profile("mobile-maui")["scaffold_command"]
    result = run_command(
        project_id="mobile-scaffold",
        image=image,
        workdir="/workspace",
        command=["sh", "-c", script],
        timeout_seconds=300,
        host_root=root,
    )
    if result.exit_code != 0:
        detail = (result.stderr or result.stdout or "maui scaffold failed").strip()
        raise RuntimeError(detail[-1500:])
    csproj = next(mobile_root.glob("*.csproj"), None)
    if csproj is not None:
        text = csproj.read_text(encoding="utf-8")
        text = re.sub(
            r"<TargetFrameworks>.*?</TargetFrameworks>",
            f"<TargetFrameworks>{tfm}</TargetFrameworks>",
            text,
            count=1,
            flags=re.DOTALL,
        )
        if "MobileApp.Tests" not in text:
            text = text.replace(
                "</Project>",
                "  <PropertyGroup>\n"
                "    <DefaultItemExcludes>$(DefaultItemExcludes);MobileApp.Tests/**</DefaultItemExcludes>\n"
                "  </PropertyGroup>\n"
                "</Project>",
            )
        csproj.write_text(text, encoding="utf-8")
    repair_mobile_tests(root)


def repair_mobile_tests(root: Path) -> None:
    """Make the MAUI test project compile: xunit package, global using, and using Xunit in test files."""
    mobile_root = root / "apps" / "mobile"
    if not mobile_root.is_dir():
        return
    test_projects = [path for path in mobile_root.rglob("*.csproj") if "test" in path.name.lower()]
    for csproj in test_projects:
        text = csproj.read_text(encoding="utf-8")
        changed = False
        if "xunit" not in text.lower():
            text = text.replace(
                "</Project>",
                "  <ItemGroup>\n"
                '    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.8.0" />\n'
                '    <PackageReference Include="xunit" Version="2.5.3" />\n'
                '    <PackageReference Include="xunit.runner.visualstudio" Version="2.5.3" />\n'
                "  </ItemGroup>\n"
                "</Project>",
            )
            changed = True
        if 'Include="Xunit"' not in text:
            text = text.replace(
                "</Project>",
                '  <ItemGroup>\n    <Using Include="Xunit" />\n  </ItemGroup>\n</Project>',
            )
            changed = True
        if changed:
            csproj.write_text(text, encoding="utf-8")
        for source in csproj.parent.glob("*.cs"):
            body = source.read_text(encoding="utf-8")
            needs_xunit = "[Fact]" in body or "[Theory]" in body or "Assert." in body
            has_using = "using Xunit;" in body or "global using Xunit;" in body
            if needs_xunit and not has_using:
                source.write_text("using Xunit;\n" + body, encoding="utf-8")
    repair_mobile_app(root)


def repair_mobile_app(root: Path) -> None:
    """Keep MAUI platform files next to the app project so Android builds can find the manifest."""
    mobile_root = root / "apps" / "mobile"
    if not mobile_root.is_dir():
        return
    app_projects = [
        path
        for path in mobile_root.rglob("*.csproj")
        if "test" not in path.name.lower()
    ]
    if not app_projects:
        return
    app_csproj = sorted(app_projects, key=lambda path: len(path.parts))[-1]
    app_dir = app_csproj.parent
    for folder in ("Platforms", "Resources"):
        source = mobile_root / folder
        target = app_dir / folder
        if source.is_dir() and source.resolve() != target.resolve() and not target.exists():
            shutil.copytree(source, target)
    manifest = app_dir / "Platforms" / "Android" / "AndroidManifest.xml"
    if not manifest.is_file():
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <application android:allowBackup="true" android:supportsRtl="true"></application>
  <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
  <uses-permission android:name="android.permission.INTERNET" />
</manifest>
""",
            encoding="utf-8",
        )
    text = app_csproj.read_text(encoding="utf-8")
    if "Microsoft.Maui.Controls" not in text:
        text = text.replace(
            "</Project>",
            "  <ItemGroup>\n"
            '    <PackageReference Include="Microsoft.Maui.Controls" Version="8.0.100" />\n'
            "  </ItemGroup>\n"
            "</Project>",
        )
        app_csproj.write_text(text, encoding="utf-8")


def mobile_tfm(target: str | None) -> str:
    key = (target or "android").strip().lower()
    targets = _mobile_profile("mobile-maui")["targets"]
    if key not in targets:
        raise RuntimeError(f"Unsupported mobile target: {target}")
    return targets[key]


def existing_test_targets(
    root: Path,
    *,
    mobile_target: str | None = None,
    mobile_profile: str | None = None,
) -> list[tuple[str, str, list[list[str]]]]:
    """Return sandbox test targets already present in an existing repository. Does not scaffold."""
    targets: list[tuple[str, str, list[list[str]]]] = []
    api_root = root / "apps" / "api"
    if (api_root / "requirements.txt").is_file() or (api_root / "main.py").is_file():
        profile = load_profile("rest-fastapi")
        spec = profile["tasks"]["api"]
        targets.append((profile["image"], spec["workdir"], [list(command) for command in spec["commands"]]))
    elif (root / "db" / "schema.sql").is_file():
        profile = load_profile("rest-fastapi")
        spec = profile["tasks"]["database"]
        targets.append((profile["image"], spec["workdir"], [list(command) for command in spec["commands"]]))

    web_package = root / "apps" / "web" / "package.json"
    if web_package.is_file():
        profile = load_profile("web-next")
        text = web_package.read_text(encoding="utf-8")
        commands: list[list[str]] = []
        rules = profile["commands"]
        if '"dependencies"' in text or (root / "apps" / "web" / "package-lock.json").is_file():
            commands.append(list(rules["install_if_dependencies_or_lock"]))
        commands.append(list(rules["test"]))
        if '"build"' in text:
            commands.append(list(rules["build_if_script"]))
        targets.append((profile["image"], profile["workdir"], commands))

    mobile_root = root / "apps" / "mobile"
    if (mobile_root / "pubspec.yaml").is_file():
        profile_key = detect_mobile_profile(root, mobile_profile or "mobile-flutter")
        if profile_key == "mobile-flutter":
            profile = load_profile("mobile-flutter")
            commands = [list(command) for command in profile["commands"].values()]
            targets.append((ensure_mobile_image("mobile-flutter"), profile["workdir"], commands))
    elif mobile_root.is_dir() and any(mobile_root.rglob("*.csproj")):
        profile = load_profile("mobile-maui")
        targets.append((profile["image"], profile.get("workdir") or "/workspace/apps/mobile", [["dotnet", "test"]]))

    if not targets and ((root / "tests").is_dir() or any(root.glob("test_*.py"))):
        targets.append(("python:3.12-slim", "/workspace", [["pytest"]]))
    return targets


def prepare_workspace(
    project_id: str,
    task_key: str,
    root: Path | None = None,
    *,
    mobile_target: str | None = None,
    mobile_profile: str | None = None,
) -> tuple[str, str, list[list[str]]]:
    """Return image, container workdir, and argv list. Scaffold only files that are absent."""
    root = root or workspace_dir(project_id)
    profile_key, task_spec = profile_for_task(task_key, mobile_profile)
    if profile_key == "existing-change":
        targets = existing_test_targets(root, mobile_target=mobile_target, mobile_profile=mobile_profile)
        if not targets:
            raise RuntimeError("No existing tests found in the connected repository")
        image, workdir, commands = targets[0]
        return image, workdir, commands
    if task_key in ("mobile_impl", "qa_mobile"):
        profile_key = detect_mobile_profile(root, mobile_profile or profile_key)
    profile = load_profile(profile_key)

    if profile_key == "web-next":
        for relative in profile["scaffold_files"]:
            _write_if_missing(root / relative, scaffold_text(profile_key, relative))
        commands: list[list[str]] = []
        package = root / profile["package_path"]
        text = package.read_text(encoding="utf-8") if package.is_file() else ""
        rules = profile["commands"]
        if '"dependencies"' in text or (root / "apps" / "web" / "package-lock.json").is_file():
            commands.append(list(rules["install_if_dependencies_or_lock"]))
        commands.append(list(rules["test"]))
        if '"build"' in text:
            commands.append(list(rules["build_if_script"]))
        return profile["image"], profile["workdir"], commands

    if profile_key == "mobile-flutter":
        mobile_root = root / "apps" / "mobile"
        if not (mobile_root / "pubspec.yaml").is_file():
            raise RuntimeError("apps/mobile has no Flutter project")
        repair_flutter_tests(root)
        commands = [list(command) for command in profile["commands"].values()]
        return ensure_mobile_image("mobile-flutter"), profile["workdir"], commands

    if profile_key == "mobile-maui":
        repair_mobile_tests(root)
        tfm = mobile_tfm(mobile_target)
        mobile_root = root / "apps" / "mobile"
        projects = sorted(mobile_root.rglob("*.csproj")) if mobile_root.is_dir() else []
        if not projects:
            raise RuntimeError("apps/mobile has no MAUI project")
        app_project = next(
            (path for path in projects if "test" not in path.name.lower()),
            projects[0],
        )
        test_project = next((path for path in projects if "test" in path.name.lower()), None)
        app_file = app_project.relative_to(root).as_posix()
        templates = profile["commands"]
        commands = [_fill_command(templates["restore"], app=app_file, tfm=tfm)]
        if test_project is not None:
            commands.append(
                _fill_command(
                    templates["test"],
                    app=app_file,
                    test=test_project.relative_to(root).as_posix(),
                    tfm=tfm,
                )
            )
        commands.append(_fill_command(templates["build"], app=app_file, tfm=tfm))
        return ensure_mobile_image("mobile-maui"), profile["workdir"], commands

    assert task_spec is not None
    for relative in task_spec["scaffold_files"]:
        _write_if_missing(root / relative, scaffold_text(profile_key, relative))
    return profile["image"], task_spec["workdir"], [list(command) for command in task_spec["commands"]]


def _fill_command(template: list[str], **values: str) -> list[str]:
    return [part.format(**values) for part in template]


def run_commands(
    *,
    project_id: str,
    image: str,
    workdir: str,
    commands: list[list[str]],
    timeout_seconds: int = 900,
    host_root: Path | None = None,
) -> SandboxResult:
    """Run the sequence in one container so installs survive into the test command."""
    script = " && ".join(shlex.join(command) for command in commands)
    return run_command(
        project_id=project_id,
        image=image,
        workdir=workdir,
        command=["sh", "-c", script],
        timeout_seconds=timeout_seconds,
        host_root=host_root,
    )


def run_command(
    *,
    project_id: str,
    image: str,
    workdir: str,
    command: list[str],
    timeout_seconds: int = 900,
    host_root: Path | None = None,
) -> SandboxResult:
    exe = docker_executable()
    if not exe:
        raise RuntimeError("sandbox_unavailable: Docker CLI not installed")
    host_workspace = host_root or workspace_dir(project_id)
    argv = [
        exe,
        "run",
        "--rm",
        "--label",
        f"appforge.project_id={project_id}",
        f"--cpus={_CPUS}",
        f"--memory={_MEMORY}",
        f"--pids-limit={_PIDS}",
        "-e",
        "CI=true",
        "-e",
        "NEXT_TELEMETRY_DISABLED=1",
        "-v",
        f"{host_workspace}:/workspace",
        "-w",
        workdir,
        image,
        *command,
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=docker_env(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        duration = time.perf_counter() - started
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return SandboxResult(
            exit_code=124,
            stdout=stdout[-_OUTPUT_LIMIT:],
            stderr=(stderr + "\ncommand timed out")[-_OUTPUT_LIMIT:],
            duration_seconds=duration,
            command=command,
            image=image,
        )
    except OSError as exc:
        raise RuntimeError(f"sandbox_unavailable: {exc}") from exc

    duration = time.perf_counter() - started
    return SandboxResult(
        exit_code=completed.returncode,
        stdout=(completed.stdout or "")[-_OUTPUT_LIMIT:],
        stderr=(completed.stderr or "")[-_OUTPUT_LIMIT:],
        duration_seconds=duration,
        command=command,
        image=image,
    )

