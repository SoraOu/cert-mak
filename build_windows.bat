@echo off
REM Builds dist\EventToolkit\EventToolkit.exe  (run from this folder)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --windowed --name EventToolkit --collect-all qtawesome ^
    --icon assets\app.ico --add-data "assets;assets" ^
    --add-data "fonts;fonts" --add-data "watermark_profiles;watermark_profiles" main.py
echo.
echo Done. Copy your certificate template PDFs and fonts into the app's data folder
echo (Home ^> Open data folder) or just drag them onto the Certificates screen.
pause
