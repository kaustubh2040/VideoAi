@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Local Shorts Studio v4.3.1
chcp 65001 >nul
echo =====================================================
echo  LOCAL SHORTS STUDIO v4.3.1 - one-click start
echo =====================================================
echo  First start installs everything it needs (5-10 minutes).
echo  Later starts take a few seconds. Keep this window open.
echo.

call :FIND_PYTHON
if defined PYEXE goto RUN

echo Python 3.12 was not found. Installing it now (one time only)...
where winget.exe >nul 2>nul
if errorlevel 1 goto NO_WINGET
winget install --id Python.Python.3.12 -e --scope user --silent --accept-package-agreements --accept-source-agreements
call :FIND_PYTHON
if defined PYEXE goto RUN
echo.
echo Python was installed. Close this window and double-click START_STUDIO.bat again.
goto FINISH

:NO_WINGET
echo.
echo ERROR: Python 3.11 or 3.12 is required and could not be installed automatically.
echo Opening the download page. Install Python 3.12 and tick "Add python.exe to PATH",
echo then double-click START_STUDIO.bat again.
start "" "https://www.python.org/downloads/release/python-3128/"
goto FINISH

:RUN
%PYEXE% studio_bootstrap.py
if errorlevel 1 echo STARTUP FAILED. Check logs\startup.log and logs\startup_traceback.log.

:FINISH
echo.
echo Studio has stopped. Press any key to close this window.
pause >nul
exit /b

:FIND_PYTHON
set "PYEXE="
where py.exe >nul 2>nul
if errorlevel 1 goto FIND_DIRECT
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 (set "PYEXE=py -3.12" & exit /b)
py -3.11 -c "import sys" >nul 2>nul
if not errorlevel 1 (set "PYEXE=py -3.11" & exit /b)
:FIND_DIRECT
for %%V in (312 311) do (
  if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PYEXE="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe""
  if not defined PYEXE if exist "%ProgramFiles%\Python%%V\python.exe" set "PYEXE="%ProgramFiles%\Python%%V\python.exe""
)
if defined PYEXE exit /b
where python.exe >nul 2>nul
if errorlevel 1 exit /b
python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>nul
if not errorlevel 1 set "PYEXE=python"
exit /b
