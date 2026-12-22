@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

:menu
echo.
echo ============================================================
echo   SideStore (iOS 27) + iCTRL Windows USB Helper
echo ============================================================
echo   [1] Check Windows USB driver, Downloads junction ^& iPhone
echo   [2] Fix 'pairing file format is ambiguous' over USB (in-memory)
echo   [3] Push SideStore.conf / .ipa files to SideStore over USB
echo   [4] Install / upgrade pymobiledevice3
echo   [0] Exit
echo ============================================================
set /p choice=Select an option [0-4]: 

if "%choice%"=="1" (
    python helper.py check
    pause
    goto menu
)
if "%choice%"=="2" (
    python helper.py split-pairing
    pause
    goto menu
)
if "%choice%"=="3" (
    echo Drag and drop file^(s^) here or paste full path^(s^) separated by space:
    set /p files=Files: 
    if not "%files%"=="" python helper.py push %files%
    pause
    goto menu
)
if "%choice%"=="4" (
    python -m pip install -U pymobiledevice3
    pause
    goto menu
)
if "%choice%"=="0" exit /b 0

echo Invalid option.
goto menu
