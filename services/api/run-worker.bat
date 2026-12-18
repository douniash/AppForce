@echo off
cd /d "%~dp0"
call .venv\Scripts\python.exe -m app.worker_loop