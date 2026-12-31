@echo off
rem AvC - install for the current user. No administrator rights needed.
chcp 65001 >/dev/null
setlocal
call :findpy
if not defined PYC (
  echo Python 3 was not found on this machine.
  pause
  exit /b 1
)
"%PYC%" "%~dp0tools\setup\install.py" %*
echo.
pause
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
