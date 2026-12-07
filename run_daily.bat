@echo off
chcp 936 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
title 火影日常自动脚本

set "PY="
if exist "runtime\python.exe" set "PY=runtime\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if not defined PY if exist "..\..\.venv\Scripts\python.exe" set "PY=..\..\.venv\Scripts\python.exe"
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if defined PY (
    "%PY%" -c "import cv2, yaml, numpy" >nul 2>nul
    if errorlevel 1 set "PY="
)
if not defined PY (
    echo.
    echo [错误] 未找到可用的 Python 运行环境，或环境缺少 cv2 / numpy / PyYAML。
    echo.
    echo   任选一种方式修复：
    echo   1. 把本文件夹放回工程目录内，程序会自动向上查找 .venv
    echo   2. 在本目录执行：python -m venv .venv
    echo      然后执行：.venv\Scripts\python.exe -m pip install -r requirements.txt
    echo   3. 改用自带运行时的便携版
    echo.
    pause
    exit /b 1
)

:menu
cls
echo ============================================
echo            火影忍者日常 · 控制台
echo ============================================
echo.
echo   [1] 跑全部 12 项（分享 ... 活跃宝箱）
echo   [2] 只跑活动（外卖 + 签到）
echo   [3] 只跑任务集会所
echo   [4] 只跑丰饶之间
echo   [5] 自选项目（输入名称，逗号分隔）
echo   [6] 看最近一次运行结果
echo   [7] 截图当前画面（不操作游戏）
echo   [8] 查看集会所识别（只识别不接取）
echo   [0] 退出
echo.
set /p CH=请输入编号后回车: 

if "%CH%"=="1" goto all
if "%CH%"=="2" goto act
if "%CH%"=="3" goto hall
if "%CH%"=="4" goto plenty
if "%CH%"=="5" goto pick
if "%CH%"=="6" goto last
if "%CH%"=="7" goto shot
if "%CH%"=="8" goto halldry
if "%CH%"=="0" exit /b
goto menu

:all
%PY% -u tools\daily_runner.py
echo.
pause
goto menu

:act
%PY% -u tools\daily_runner.py --only "活动(体力+签到)"
echo.
pause
goto menu

:hall
%PY% -u tools\task_hall.py
echo.
pause
goto menu

:plenty
%PY% -u tools\daily_runner.py --only "丰饶之间"
echo.
pause
goto menu

:pick
set /p ONLY=请输入任务名（逗号分隔）: 
%PY% -u tools\daily_runner.py --only "%ONLY%"
echo.
pause
goto menu

:last
if exist "data\run_last.log" (type "data\run_last.log") else (echo 暂无日志)
echo.
pause
goto menu

:shot
%PY% -c "import sys;sys.path.insert(0,'.');import cv2;from src.device import AdbDevice;d=AdbDevice.from_settings();cv2.imwrite('data/raw/_live/shot.png',d.grab().image);print('已保存 data/raw/_live/shot.png')"
echo.
pause
goto menu

:halldry
%PY% tools\task_hall.py --dry
echo.
pause
goto menu
