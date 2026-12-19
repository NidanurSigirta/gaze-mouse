@echo off
rem Gaze Mouse - one-time installation (Windows 10/11).
rem Creates a private Python environment in .venv and installs the program into it.
rem Usage: double-click, or "install.bat /noshortcut" to skip the desktop shortcut question.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo  Gaze Mouse kurulumu / installation
echo  ----------------------------------

set "PY="
for %%V in (3.12 3.11 3.10) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 12) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo.
    echo  Python 3.10, 3.11 veya 3.12 bulunamadi. / Python 3.10-3.12 not found.
    echo  https://www.python.org/downloads/ adresinden Python 3.12 kurun,
    echo  kurulumda "Add python.exe to PATH" kutusunu isaretleyin, sonra bunu tekrar calistirin.
    pause
    exit /b 1
)
echo  Python: %PY%

if not exist ".venv\Scripts\python.exe" (
    echo  Ortam olusturuluyor / creating the environment...
    %PY% -m venv .venv || (echo  venv olusturulamadi / could not create venv & pause & exit /b 1)
)

echo  Paketler kuruluyor (birkac dakika surebilir) / installing packages...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -e . || (echo  Kurulum basarisiz / installation failed & pause & exit /b 1)
".venv\Scripts\gaze-mouse.exe" --version

if /i not "%~1"=="/noshortcut" (
    choice /c EH /m " Masaustune 'Gaze Mouse' kisayolu olusturulsun mu? (E=evet, H=hayir)"
    if not errorlevel 2 (
        powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Gaze Mouse.lnk'); $s.TargetPath='%~dp0start.bat'; $s.WorkingDirectory='%~dp0'; $s.Save()"
        echo  Kisayol olusturuldu / shortcut created.
    )
)

echo.
echo  Kurulum tamam. Baslatmak icin start.bat dosyasini calistirin.
echo  Installation done. Run start.bat to begin.
if /i not "%~1"=="/noshortcut" pause
endlocal
