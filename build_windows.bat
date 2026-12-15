@echo off
REM Builds dist\CertificateMaker\CertificateMaker.exe  (run from this folder)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --windowed --name CertificateMaker --collect-all qtawesome main.py
echo.
echo Done. Copy your template PDFs and fonts into the app's data folder
echo (File ^> Open data folder) or just drag them onto the running app.
pause
