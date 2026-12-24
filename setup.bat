@echo off
REM One-time setup on Windows (needs Python 3.12 and Node.js 22+ installed).
cd /d "%~dp0"
if not exist .venv (
  py -3.12 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\python -m pip install --upgrade pip
call .venv\Scripts\python -m pip install -r api\requirements.txt
call .venv\Scripts\python -m pip install -r requirements-ml.txt
if not exist .env copy .env.example .env
pushd web
call npm install
popd
echo.
echo Setup done. Edit .env (admin email/password), then run start.bat
