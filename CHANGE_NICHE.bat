@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul
title Local Shorts Studio - choose channel niche
set "PYEXE="
where py.exe >nul 2>nul && (py -3.12 -c "1" >nul 2>nul && set "PYEXE=py -3.12")
if not defined PYEXE where py.exe >nul 2>nul && (py -3.11 -c "1" >nul 2>nul && set "PYEXE=py -3.11")
if not defined PYEXE set "PYEXE=python"
echo =====================================================
echo  Choose your channel niche (config.toml is backed up)
echo =====================================================
echo  1 = rahasya   : India's mysteries and hidden history (recommended)
echo  2 = history   : untold Indian history (what you had)
echo  3 = trend_explainer : the real story behind what India is searching
echo  4 = 40-second videos only (keep niche)
echo.
set /p CH=Type 1, 2, 3 or 4 and press Enter: 
%PYEXE% -c "import studio_bootstrap as b; b.restore_settings()"
if "%CH%"=="1" %PYEXE% configure.py --upgrade --preset rahasya
if "%CH%"=="2" %PYEXE% configure.py --upgrade --preset history
if "%CH%"=="3" %PYEXE% configure.py --upgrade --preset trend_explainer
if "%CH%"=="4" %PYEXE% configure.py --upgrade
echo.
echo Done. Now double-click START_STUDIO.bat.
pause
