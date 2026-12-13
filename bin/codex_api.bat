@echo off
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3 "%~dp0..\modules\api-switcher\bin\codex_api" %*
exit /b %errorlevel%

:fallback
python "%~dp0..\modules\api-switcher\bin\codex_api" %*
