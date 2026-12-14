@echo off
cd /d "%~dp0"
python chess_gui.py
if errorlevel 1 pause
