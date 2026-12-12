@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Local Shorts Studio v3.7
chcp 65001 >nul
echo =====================================================
echo  LOCAL SHORTS STUDIO - HISTORY
 echo =====================================================
echo.
set "PYEXE="
where py.exe >nul 2>nul
if not errorlevel 1 (
  py -3.11 -c "import sys;print(sys.version)" >nul 2>nul
  if not errorlevel 1 set "PYEXE=py -3.11"
  if not defined PYEXE (
    py -3.12 -c "import sys;print(sys.version)" >nul 2>nul
    if not errorlevel 1 set "PYEXE=py -3.12"
  )
)
if not defined PYEXE (
  where python.exe >nul 2>nul
  if not errorlevel 1 set "PYEXE=python"
)
if not defined PYEXE (
  echo ERROR: Python 3.11 or 3.12 not found.
  echo Install Python from https://www.python.org/downloads/windows/
  goto FINISH
)
%PYEXE% studio_bootstrap.py
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" echo STARTUP FAILED. Check logs\startup.log and logs\startup_traceback.log.
:FINISH
echo.
echo Studio has stopped. Press any key to close this window.
pause >nul
