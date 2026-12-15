@echo off
REM Builds dist\EventToolkit\EventToolkit.exe  (run from this folder)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --windowed --name EventToolkit --collect-all qtawesome ^
    --icon assets\app.ico --add-data "assets;assets" ^
    --add-data "fonts;fonts" --add-data "watermark_profiles;watermark_profiles" main.py

REM Installer (optional): needs Inno Setup 6 -  winget install JRSoftware.InnoSetup
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
for /f %%v in ('python -c "import eventkit;print(eventkit.__version__)"') do set "APPVER=%%v"
if exist "%ISCC%" (
    "%ISCC%" /Q "/DAppVersion=%APPVER%" installer\EventToolkit.iss
    echo Installer: dist\EventToolkit-Setup-%APPVER%.exe
) else (
    echo Inno Setup not found, so no installer was made. The app is in dist\EventToolkit.
)
echo.
echo Done. Copy your certificate template PDFs and fonts into the app's data folder
echo (Data, at the bottom of the left rail) or just drag them onto the Certificates screen.
pause
