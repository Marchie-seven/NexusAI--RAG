@echo off
setlocal
set "NEXUS_ACTION=start"
call "%~dp0scripts\windows-local.bat" %*
exit /b %errorlevel%
