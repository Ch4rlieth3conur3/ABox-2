@echo off
cd /d "%~dp0"
py abox_gui.py
if errorlevel 1 pause
