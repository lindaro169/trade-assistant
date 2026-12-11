@echo off
chcp 65001 >nul
echo ============================================
echo   外贸助手（trade-assistant）Windows 一键安装
echo ============================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    where py >nul 2>nul
    if %errorlevel% neq 0 (
        echo [提示] 电脑上还没安装 Python 3.8+。
        echo 请先打开 https://www.python.org/downloads/ 下载安装 Python，
        echo 安装界面最下方请务必勾选 "Add Python to PATH"，装完再双击本文件。
        echo.
        pause
        exit /b 1
    )
    py -3 "%~dp0install.py" %*
) else (
    python "%~dp0install.py" %*
)

echo.
pause
