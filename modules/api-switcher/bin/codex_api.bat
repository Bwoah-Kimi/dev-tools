@echo off
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3 "%~dp0codex_api" %*
exit /b %errorlevel%

:fallback
python "%~dp0codex_api" %*
