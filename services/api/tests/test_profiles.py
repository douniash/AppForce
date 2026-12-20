from pathlib import Path

from app.services.profile_catalog import load_profile, profile_for_task
from app.services.sandbox import (
    detect_mobile_profile,
    mobile_tfm,
    prepare_workspace,
    repair_flutter_tests,
    repair_mobile_app,
    repair_mobile_tests,
)


def test_profile_files_declare_the_active_stacks():
    assert load_profile("web-next")["image"] == "node:22"
    assert load_profile("rest-fastapi")["image"] == "python:3.12-slim"
    assert load_profile("mobile-flutter")["image"] == "appforge-mobile-flutter:3.50.3"
    assert load_profile("mobile-flutter")["commands"]["test"] == ["flutter", "test"]
    assert load_profile("mobile-maui")["targets"]["android"] == "net8.0-android"
    assert profile_for_task("web_impl")[0] == "web-next"
    assert profile_for_task("database")[0] == "rest-fastapi"
    assert profile_for_task("qa_mobile")[0] == "mobile-flutter"
    assert profile_for_task("qa_mobile", "mobile-maui")[0] == "mobile-maui"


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


def test_repair_flutter_tests_follows_renamed_package(tmp_path: Path):
    mobile = tmp_path / "apps" / "mobile"
    test = mobile / "test" / "booking_screen_test.dart"
    test.parent.mkdir(parents=True)
    (mobile / "pubspec.yaml").write_text(
        "name: gym_mobile\ndependencies:\n  flutter:\n    sdk: flutter\n",
        encoding="utf-8",
    )
    test.write_text(
        "import 'package:mobile_app/main.dart';\n"
        "void main() { expect(bookingsPath, '/bookings'); }\n",
        encoding="utf-8",
    )
    repair_flutter_tests(tmp_path)
    repaired = test.read_text(encoding="utf-8")
    assert "package:gym_mobile/main.dart" in repaired
    assert "package:mobile_app/main.dart" not in repaired
    assert "http: ^1.2.2" in (mobile / "pubspec.yaml").read_text(encoding="utf-8")


def test_repair_flutter_keeps_existing_http_dependency(tmp_path: Path):
    mobile = tmp_path / "apps" / "mobile"
    mobile.mkdir(parents=True)
    (mobile / "pubspec.yaml").write_text(
        "name: gym_mobile\ndependencies:\n  flutter:\n    sdk: flutter\n  http: ^1.2.0\n",
        encoding="utf-8",
    )
    repair_flutter_tests(tmp_path)
    text = (mobile / "pubspec.yaml").read_text(encoding="utf-8")
    assert text.count("http:") == 1
    assert "http: ^1.2.0" in text


def test_flutter_commands_use_the_android_profile(tmp_path: Path, monkeypatch):
    mobile = tmp_path / "apps" / "mobile"
    mobile.mkdir(parents=True)
    (mobile / "pubspec.yaml").write_text("name: mobile_app\n", encoding="utf-8")
    monkeypatch.setattr(
        "app.services.sandbox.ensure_mobile_image",
        lambda profile_key="mobile-flutter": "appforge-mobile-flutter:3.50.3",
    )
    assert detect_mobile_profile(tmp_path) == "mobile-flutter"
    image, workdir, commands = prepare_workspace(
        "profile-flutter",
        "mobile_impl",
        tmp_path,
        mobile_target="android",
        mobile_profile="mobile-flutter",
    )
    assert image == "appforge-mobile-flutter:3.50.3"
    assert workdir == "/workspace/apps/mobile"
    assert commands == [
        ["flutter", "pub", "get"],
        ["flutter", "test"],
        ["flutter", "build", "apk", "--debug"],
    ]


def test_mobile_commands_use_the_selected_target(tmp_path: Path, monkeypatch):
    app = tmp_path / "apps" / "mobile" / "MobileApp.csproj"
    test = tmp_path / "apps" / "mobile" / "MobileApp.Tests" / "MobileApp.Tests.csproj"
    app.parent.mkdir(parents=True)
    test.parent.mkdir(parents=True)
    app.write_text("<Project />", encoding="utf-8")
    test.write_text("<Project />", encoding="utf-8")
    monkeypatch.setattr(
        "app.services.sandbox.ensure_mobile_image",
        lambda profile_key="mobile-maui": "appforge-mobile-maui:8.0",
    )
    assert mobile_tfm("windows") == "net8.0-windows"
    assert detect_mobile_profile(tmp_path, "mobile-flutter") == "mobile-maui"
    image, workdir, commands = prepare_workspace(
        "profile-mobile",
        "mobile_impl",
        tmp_path,
        mobile_target="android",
        mobile_profile="mobile-maui",
    )
    assert image == "appforge-mobile-maui:8.0"
    assert workdir == "/workspace"
    assert commands == [
        ["dotnet", "restore", "apps/mobile/MobileApp.csproj"],
        ["dotnet", "test", "apps/mobile/MobileApp.Tests/MobileApp.Tests.csproj", "--nologo"],
        ["dotnet", "build", "apps/mobile/MobileApp.csproj", "-f", "net8.0-android", "--no-restore"],
    ]


def test_repair_mobile_tests_adds_xunit_using(tmp_path: Path):
    test_dir = tmp_path / "apps" / "mobile" / "MobileApp.Tests"
    test_dir.mkdir(parents=True)
    (test_dir / "MobileApp.Tests.csproj").write_text(
        "<Project Sdk=\"Microsoft.NET.Sdk\">\n  <PropertyGroup>\n    <TargetFramework>net8.0</TargetFramework>\n  </PropertyGroup>\n</Project>\n",
        encoding="utf-8",
    )
    (test_dir / "UnitTest1.cs").write_text(
        "namespace MobileApp.Tests;\n\npublic class UnitTest1\n{\n    [Fact]\n    public void Test1()\n    {\n    }\n}\n",
        encoding="utf-8",
    )
    repair_mobile_tests(tmp_path)
    csproj = (test_dir / "MobileApp.Tests.csproj").read_text(encoding="utf-8")
    source = (test_dir / "UnitTest1.cs").read_text(encoding="utf-8")
    assert 'Include="xunit"' in csproj
    assert 'Include="Xunit"' in csproj
    assert source.startswith("using Xunit;\n")


def test_repair_mobile_app_copies_android_manifest_beside_csproj(tmp_path: Path):
    mobile = tmp_path / "apps" / "mobile"
    app = mobile / "MobileApp"
    app.mkdir(parents=True)
    (app / "MobileApp.csproj").write_text(
        "<Project Sdk=\"Microsoft.NET.Sdk\">\n  <PropertyGroup>\n    <UseMaui>true</UseMaui>\n  </PropertyGroup>\n</Project>\n",
        encoding="utf-8",
    )
    manifest = mobile / "Platforms" / "Android" / "AndroidManifest.xml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("<manifest />", encoding="utf-8")
    repair_mobile_app(tmp_path)
    copied = app / "Platforms" / "Android" / "AndroidManifest.xml"
    assert copied.is_file()
    assert copied.read_text(encoding="utf-8") == "<manifest />"
    assert "Microsoft.Maui.Controls" in (app / "MobileApp.csproj").read_text(encoding="utf-8")
