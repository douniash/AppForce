# EV-MOBILE-01

Mobile golden path for P4. The fixture is a Flutter Android screen that consumes the booking OpenAPI from EV-API-01.

The harness builds the `appforge-mobile-flutter:3.50.3` image from `sandboxes/mobile-flutter/Dockerfile`, scaffolds the Flutter project, then runs `flutter pub get`, `flutter test`, and `flutter build apk --debug`.

This Docker engine is Linux, so the Android target is the one that can pass here. Windows desktop and iOS stay out of the mobile MVP.

```bat
services\api\.venv\Scripts\python.exe evals\EV-MOBILE-01\run_eval.py
```
