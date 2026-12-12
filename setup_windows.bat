@echo off
cd /d "%~dp0"
where py >nul 2>nul || (echo Install Python 3.11+ from python.org first. & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo Install FFmpeg and add its bin folder to PATH first. & pause & exit /b 1)
if not exist .venv py -3.11 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist config.toml copy config.example.toml config.toml
if not exist .env copy .env.example .env
echo.
echo Setup done. Now put your free keys in .env, edit config.toml, then run check_setup.bat
pause
