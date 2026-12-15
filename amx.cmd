@echo off
setlocal
set "AMX_ROOT=%~dp0"
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 "%AMX_ROOT%amx" %*
    exit /b %ERRORLEVEL%
)
python "%AMX_ROOT%amx" %*
exit /b %ERRORLEVEL%
