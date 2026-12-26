@echo off
setlocal
set "PYTHONPATH=%~dp0.python-deps"
if defined TSC_PYTHON313 goto check
set "TSC_PYTHON313=py"
set "TSC_PY_FLAG=-3.13"
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 goto check
set "TSC_PYTHON313=%ProgramFiles%\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe"
set "TSC_PY_FLAG="
if exist "%TSC_PYTHON313%" goto check
echo Python 3.13 is needed for the offline tools. Install it, or set TSC_PYTHON313 to your Blender bundled Python 3.13 executable.
exit /b 1
:check
"%TSC_PYTHON313%" %TSC_PY_FLAG% -S -c "import sys,cv2,mediapipe,numpy,scipy; assert sys.version_info[:2]==(3,13)" >nul 2>nul
if not errorlevel 1 goto run
echo Installing package dependencies into this project...
python -m pip install --target "%~dp0.python-deps" --python-version 3.13 --only-binary=:all: -r "%~dp0requirements.txt"
if errorlevel 1 exit /b 1
:run
"%TSC_PYTHON313%" %TSC_PY_FLAG% -S "%~dp0process.py" %*
exit /b %errorlevel%
