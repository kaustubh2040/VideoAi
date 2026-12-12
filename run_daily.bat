@echo off
rem Run by Windows Task Scheduler. Makes videos_per_day Shorts and logs to logs\.
cd /d "%~dp0"
if not exist logs mkdir logs
call .venv\Scripts\activate
python -m studio.pipeline daily >> "logs\daily.log" 2>&1
