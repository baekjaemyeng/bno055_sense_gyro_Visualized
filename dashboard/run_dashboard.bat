@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo BNO055 dashboard  ^|  http://localhost:2410/
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo [오류] Python 3 가 PATH 에 없습니다.
  pause
  exit /b 1
)
python -c "import serial" >nul 2>nul
if errorlevel 1 (
  echo [안내] pyserial 이 필요합니다. 아래 명령을 먼저 실행하세요.
  echo        python -m pip install pyserial
  pause
  exit /b 1
)
echo - 포트 자동 선택. COM 포트를 직접 지정하려면:  run_dashboard.bat COM3
echo - 센서 없이 화면만 보려면:                    run_dashboard.bat --demo
echo - 종료: Ctrl+C
echo.
python bno055_dashboard.py %*
pause
