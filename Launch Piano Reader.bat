@echo off
rem Double-click launcher (Windows): starts the piano-reader server and opens it
rem in your browser. Closing this window will stop the app.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Launch Piano Reader.ps1"
pause
