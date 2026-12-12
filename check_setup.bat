@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python -m studio.pipeline check
pause
