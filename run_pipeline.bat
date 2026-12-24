@echo off
REM Rebuilds all data from public sources (slow network: 1-3 hours the first time).
REM Every download is logged in data\raw\download_log.csv. A failed step stops the script.
cd /d "%~dp0"
set PY=.venv\Scripts\python
set PYTHONIOENCODING=utf8
%PY% ml\scripts\fetch_features.py dem worldcover osm faults || goto :fail
%PY% ml\scripts\fetch_inventories.py usgs cpec kkh kaghan muzaffarabad nasa_lsm || goto :fail
%PY% ml\scripts\build_features.py murree region || goto :fail
%PY% ml\scripts\prepare_inventories.py || goto :fail
%PY% ml\scripts\build_murree_inventory.py || goto :fail
%PY% ml\scripts\s2_change_candidates.py || goto :fail
%PY% ml\scripts\train_susceptibility.py --variant full || goto :fail
%PY% ml\scripts\train_susceptibility.py --variant terrain --models logistic_regression,xgboost --no-landcover --deploy || goto :fail
%PY% ml\scripts\model_card_tables.py || goto :fail
%PY% ml\scripts\make_segments.py || goto :fail
echo Pipeline finished. Restart the API (start.bat) to load the new data.
exit /b 0
:fail
echo A pipeline step failed - read the message above. Nothing was faked.
exit /b 1
