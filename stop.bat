@echo off
cd /d "%~dp0"
echo Stopping PDF Searchable Tool...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$procs = Get-Process pythonw,python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\pdf_tool\venv\*' }; if ($procs) { $procs | Stop-Process -Force; Write-Host 'Stopped.' } else { Write-Host 'The tool is not running.' }"
timeout /t 2 >nul
