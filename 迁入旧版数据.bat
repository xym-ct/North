@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
python -c "import sys,sqlite3; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto python
py -3 -c "import sys,sqlite3; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 goto missing
set "NORTH_PY=py -3"
goto run
:python
set "NORTH_PY=python"
:run
%NORTH_PY% -B migrate.py "%~1"
if errorlevel 1 goto done
%NORTH_PY% -B north.py
:done
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" pause
exit /b %result%
:missing
echo Install Python 3.9+ with SQLite from https://www.python.org/downloads/windows/
popd
pause
exit /b 1
