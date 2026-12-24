@echo off
REM Starts the API (port 8020) and the web app (port 3000) in two windows.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup.bat first.
  exit /b 1
)
if not exist data\murree\road_segments.geojson (
  echo data\murree\road_segments.geojson is missing: run the pipeline first, see README "Build the data".
  exit /b 1
)
start "LandslideGuard API" cmd /k ".venv\Scripts\python -m uvicorn api.app.main:app --port 8020"
pushd web
if not exist .next\BUILD_ID call npm run build
start "LandslideGuard Web" cmd /k "npm start"
popd
timeout /t 8 >nul
start http://localhost:3000
