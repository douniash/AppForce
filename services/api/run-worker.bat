@echo off
cd /d "%~dp0\..\.."
set "PYTHONPATH=%CD%\services\api;%CD%\workers"
call services\api\.venv\Scripts\python.exe -m runner
