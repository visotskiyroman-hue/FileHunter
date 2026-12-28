@echo off
rem Builds dist\FileHunter.exe from FileHunter.spec and packs the portable ZIP.
setlocal
cd /d "%~dp0"
call python -m pip install --upgrade pyinstaller pillow
if errorlevel 1 goto :fail
call python -m PyInstaller --noconfirm --clean FileHunter.spec
if errorlevel 1 goto :fail
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\FileHunter.exe', 'README.md' -DestinationPath 'dist\FileHunter-portable.zip' -Force"
if errorlevel 1 goto :fail
echo.
echo Done. The executable is in dist\FileHunter.exe
echo Portable archive: dist\FileHunter-portable.zip
pause
exit /b 0

:fail
echo.
echo Build failed. Make sure Python is installed and available as "python".
pause
exit /b 1
