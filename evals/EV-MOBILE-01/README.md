# EV-MOBILE-01

Mobile golden path for P4. The fixture is a .NET MAUI screen that consumes the booking OpenAPI from EV-API-01.

The harness builds the `appforge-mobile-maui:8.0` image from `sandboxes/mobile-maui/Dockerfile`, scaffolds the MAUI project, then runs `dotnet restore`, `dotnet test`, and `dotnet build -f net8.0-android`.

This Docker engine is Linux, so the Android target is the one that can pass here. The Windows target stays selectable on the project, and its sandbox command is `dotnet build -f net8.0-windows`.

```bat
services\api\.venv\Scripts\python.exe evals\EV-MOBILE-01\run_eval.py
```
