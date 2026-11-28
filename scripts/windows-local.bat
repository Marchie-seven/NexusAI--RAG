@echo off
setlocal
set "NEXUS_ROOT=%~dp0.."
if not defined NEXUS_PYTHON set "NEXUS_PYTHON=%NEXUS_ROOT%\.venv\Scripts\python.exe"
if not exist "%NEXUS_PYTHON%" (
  echo [NexusAI] Python environment missing. See docs\WINDOWS.md.
  if not defined NEXUS_NO_PAUSE pause
  exit /b 1
)
"%NEXUS_PYTHON%" "%~dp0windows_local.py" %NEXUS_ACTION% %*
set "NEXUS_EXIT=%errorlevel%"
if not "%NEXUS_EXIT%"=="0" if not defined NEXUS_NO_PAUSE pause
exit /b %NEXUS_EXIT%
