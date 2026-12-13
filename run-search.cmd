@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
wsl.exe -d Ubuntu -- bash run-search.sh %*
set "search_exit=%ERRORLEVEL%"
popd
echo.
echo Press any key to close this window.
pause >nul
exit /b %search_exit%
