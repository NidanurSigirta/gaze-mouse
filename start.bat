@echo off
rem Gaze Mouse - start. The first time it runs the setup (2 calibrations + training).
rem Usage: double-click, or "start.bat PROFILE" for another person (each person has their own model).
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\gaze-mouse.exe" (
    echo  Once install.bat calistirin. / Run install.bat first.
    pause
    exit /b 1
)

set "PROFILE=%~1"
if "%PROFILE%"=="" set "PROFILE=default"
set "MODEL=data\gaze_model.joblib"
if not "%PROFILE%"=="default" set "MODEL=data\profiles\%PROFILE%\gaze_model.joblib"

if not exist "%MODEL%" (
    echo.
    echo  Ilk kullanim: ekrandaki noktalara bakin (2 kez, ~2'ser dakika).
    echo  First use: look at the dots on the screen (twice, ~2 minutes each).
    echo.
    ".venv\Scripts\gaze-mouse.exe" setup --profile "%PROFILE%" || (pause & exit /b 1)
)

echo  F8: duraklat / pause    F9: kapat / quit
".venv\Scripts\gaze-mouse.exe" run --profile "%PROFILE%"
endlocal
