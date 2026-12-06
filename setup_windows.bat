@echo off
rem One-time setup: Python packages for talking to the Amazing Box.
where py >nul 2>nul || (echo Python is not installed. Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and run this again. & pause & exit /b 1)
py -m pip install --upgrade pyusb libusb-package
echo.
echo Packages installed. Now do the Zadig step in README_WINDOWS.txt, then double-click run_abox.bat
pause
