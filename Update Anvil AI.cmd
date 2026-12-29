@echo off
title Anvil AI update
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0ui\update.ps1" & pause & exit /b
