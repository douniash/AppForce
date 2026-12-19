from pathlib import Path

from app.services.profile_catalog import load_profile, profile_for_task
from app.services.sandbox import mobile_tfm, prepare_workspace


def test_profile_files_declare_the_active_stacks():
    assert load_profile("web-next")["image"] == "node:22"
    assert load_profile("rest-fastapi")["image"] == "python:3.12-slim"
    assert load_profile("mobile-maui")["targets"]["android"] == "net8.0-android"
    assert profile_for_task("web_impl")[0] == "web-next"
    assert profile_for_task("database")[0] == "rest-fastapi"
    assert profile_for_task("qa_mobile")[0] == "mobile-maui"


def test_api_workspace_uses_rest_fastapi_profile(tmp_path: Path):
    image, workdir, commands = prepare_workspace("profile-api", "api_impl", tmp_path)
    assert image == "python:3.12-slim"
    assert workdir == "/workspace/apps/api"
    assert commands == [["pip", "install", "-r", "requirements.txt"], ["pytest"]]
    assert (tmp_path / "apps" / "api" / "requirements.txt").read_text(encoding="utf-8") == "pytest==8.3.4\n"
    assert "test_health_placeholder" in (tmp_path / "apps" / "api" / "tests" / "test_health.py").read_text(
        encoding="utf-8"
    )


def test_database_workspace_uses_db_commands(tmp_path: Path):
    image, workdir, commands = prepare_workspace("profile-db", "database", tmp_path)
    assert image == "python:3.12-slim"
    assert workdir == "/workspace/db"
    assert commands == [["pip", "install", "-r", "requirements.txt"], ["pytest"]]
    assert (tmp_path / "db" / "test_schema.py").is_file()


def test_web_workspace_keeps_the_previous_scaffold_and_commands(tmp_path: Path):
    image, workdir, commands = prepare_workspace("profile-web", "web_impl", tmp_path)
    assert image == "node:22"
    assert workdir == "/workspace/apps/web"
    assert commands == [["npm", "test"], ["npm", "run", "build"]]
    package = (tmp_path / "apps" / "web" / "package.json").read_text(encoding="utf-8")
    assert package == (
        '{\n  "name": "web",\n  "private": true,\n'
        '  "scripts": { "test": "node -e \\"console.log(\'web sandbox ok\')\\"", '
        '"build": "node -e \\"console.log(\'web build ok\')\\"" }\n}\n'
    )


def test_web_workspace_installs_when_dependencies_exist(tmp_path: Path):
    package = tmp_path / "apps" / "web" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text('{"dependencies": {"next": "15.0.0"}, "scripts": {"test": "node --test"}}', encoding="utf-8")
    _image, _workdir, commands = prepare_workspace("profile-web-deps", "qa_web", tmp_path)
    assert commands[0] == ["npm", "install"]
    assert ["npm", "test"] in commands


def test_mobile_commands_use_the_selected_target(tmp_path: Path):
    app = tmp_path / "apps" / "mobile" / "MobileApp.csproj"
    test = tmp_path / "apps" / "mobile" / "MobileApp.Tests" / "MobileApp.Tests.csproj"
    app.parent.mkdir(parents=True)
    test.parent.mkdir(parents=True)
    app.write_text("<Project />", encoding="utf-8")
    test.write_text("<Project />", encoding="utf-8")
    assert mobile_tfm("windows") == "net8.0-windows"
    image, workdir, commands = prepare_workspace(
        "profile-mobile",
        "mobile_impl",
        tmp_path,
        mobile_target="android",
    )
    assert image == "appforge-mobile-maui:8.0"
    assert workdir == "/workspace"
    assert commands == [
        ["dotnet", "restore", "apps/mobile/MobileApp.csproj"],
        ["dotnet", "test", "apps/mobile/MobileApp.Tests/MobileApp.Tests.csproj", "--nologo"],
        ["dotnet", "build", "apps/mobile/MobileApp.csproj", "-f", "net8.0-android", "--no-restore"],
    ]
