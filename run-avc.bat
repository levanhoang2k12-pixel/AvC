@echo off
rem AvC - start the floating card and open the Control Center. Double-click only.
chcp 65001 >/dev/null
setlocal
call :findpy
if not defined PYW (
  echo Python 3 was not found on this machine.
  echo Install Python 3.13 or newer from python.org, then run this file again.
  pause
  exit /b 1
)
start "" "%PYW%" "%~dp0app\avc_background\main.py"
timeout /t 2 /nobreak >/dev/null
start "" "%PYW%" "%~dp0app\avc_control_center\main.py"
echo AvC is running. The small card should be on your screen.
exit /b 0

:findpy
set "PYW="
set "PYC="
for /f "delims=" %%I in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%I"
for /f "delims=" %%I in ('where python 2^>nul') do if not defined PYC set "PYC=%%I"
if defined PYC (
  for %%J in ("%PYC%") do set "PDIR=%%~dpJ"
  if exist "%PDIR%pythonw.exe" set "PYW=%PDIR%pythonw.exe"
  if not defined PYW set "PYW=%PYC%"
)
if not defined PYC set "PYC=%PYW%"
exit /b 0
