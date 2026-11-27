@echo off
title MediGuard AI Launcher
chcp 65001 > nul
echo ======================================================
echo           DANG KHOI DONG MEDIGUARD AI
echo ======================================================

echo [0/2] Kiem tra va cap nhat SQLite schema...
pushd "%~dp0backend"
python -m alembic upgrade head
if errorlevel 1 (
    popd
    echo Loi migration SQLite. Backend chua duoc khoi dong; kiem tra CSDL va sao luu truoc khi thu lai.
    pause
    exit /b 1
)
popd

echo [1/2] Dang bat Backend FastAPI (Port 8000)...
start "MediGuard Backend" cmd /k "chcp 65001 > nul && cd /d %~dp0backend && set "PYTHONIOENCODING=utf-8" && set "PYTHONUTF8=1" && python -X utf8 main.py"

timeout /t 2 /nobreak > nul

echo [2/2] Dang bat Frontend React Kiosk (Port 5173)...
start "MediGuard Frontend" cmd /k "chcp 65001 > nul && cd /d %~dp0frontend && npm run dev"

timeout /t 1 /nobreak > nul

echo Mo trinh duyet...
start http://localhost:5173

echo ======================================================
echo     MEDIGUARD AI DA KHOI DONG THANH CONG!
echo ======================================================
pause
