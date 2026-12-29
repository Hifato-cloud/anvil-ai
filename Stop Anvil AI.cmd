@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | Where-Object { $_.ExecutablePath -eq '%~dp0backend\.venv\Scripts\python.exe' -or $_.CommandLine -like '*%~dp0backend\.venv*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Anvil AI is closed.
timeout /t 2 >nul
