@echo off
rem Start heyjet without a console window. It appears in the tray.
cd /d "%~dp0"
start "" pythonw -m heyjet %*
