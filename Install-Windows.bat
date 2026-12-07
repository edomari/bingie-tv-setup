@echo off
rem Bingie + StreamingCommunity installer - Windows launcher.
rem Uses Python if it is installed; otherwise downloads a portable copy
rem (python.org, ~11 MB) into "data\python" without installing anything.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYEXE="
where py >nul 2>nul && (py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)" >nul 2>nul && set "PYEXE=py -3")
if not defined PYEXE (
  where python >nul 2>nul && (python -c "import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)" >nul 2>nul && set "PYEXE=python")
)
if not defined PYEXE if exist "data\python\python.exe" set "PYEXE=data\python\python.exe"
if not defined PYEXE (
  echo Preparing a portable Python ^(one time only, about 11 MB^)...
  if not exist data mkdir data
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' -OutFile 'data\python.zip'; Expand-Archive -Force 'data\python.zip' 'data\python'; Remove-Item 'data\python.zip'"
  if not exist "data\python\python.exe" (
    echo.
    echo Could not download Python. Check the Internet connection,
    echo or install Python from https://www.python.org and try again.
    pause
    exit /b 1
  )
  set "PYEXE=data\python\python.exe"
)
rem release package: app\...   git repository: installer\app\...
set "APP=app"
if not exist "%APP%\bingie_tv_installer.py" set "APP=installer\app"
rem the setup wizard needs tkinter (in python.org's Python, not in the portable copy)
%PYEXE% -c "import tkinter" >nul 2>nul && (%PYEXE% -I "%APP%\bingie_tv_gui.py" & goto :eof)
%PYEXE% -I "%APP%\bingie_tv_installer.py"
endlocal
