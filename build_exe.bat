@echo off
rem Optional: make a single abox.exe you can copy to other PCs (they still need the Zadig driver step).
cd /d "%~dp0"
py -m pip install --upgrade pyinstaller pyusb libusb-package
py -m PyInstaller --onefile --windowed --name AmazingBox --collect-all libusb_package abox_gui.py
echo The program is dist\AmazingBox.exe
pause
