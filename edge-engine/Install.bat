@echo off
setlocal
cd /d "%~dp0"
echo === Edge Engine installer ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found. Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo.
  echo Python installed. CLOSE this window and double-click Install.bat again.
  pause & exit /b
)
if not exist venv python -m venv venv
call venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt || (echo Install failed & pause & exit /b 1)
> "Edge Engine.bat" echo @echo off ^& cd /d "%~dp0" ^& call venv\Scripts\activate.bat ^& python app.py
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Edge Engine.lnk');$s.TargetPath='%~dp0Edge Engine.bat';$s.WorkingDirectory='%~dp0';$s.Save()"
echo.
echo Done. Use the "Edge Engine" icon on your Desktop from now on. Starting it now...
call "Edge Engine.bat"
