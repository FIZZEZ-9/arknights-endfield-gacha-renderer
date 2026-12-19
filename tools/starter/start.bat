@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto render
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 start.py
) else (
    py -3 -V >nul 2>&1
    if not errorlevel 1 (
        py -3 start.py
    ) else (
        python start.py
    )
)
goto finish

:render
".venv\Scripts\python.exe" start.py

:finish
if errorlevel 1 (
    echo.
    echo 生成失败。请检查上方提示、Python 版本、网络连接和 cards.json。
    pause
    exit /b 1
)
echo.
echo 十连图已保存为 result.png
pause
