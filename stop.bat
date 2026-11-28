@echo off
setlocal
set "NEXUS_ACTION=stop"
call "%~dp0scripts\windows-local.bat" %*
exit /b %errorlevel%
