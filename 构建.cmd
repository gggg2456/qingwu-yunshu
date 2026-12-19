@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 青梧云枢 · 构建单机包

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没有找到 Python 3。构建脚本只用标准库，安装 Python 3 后重试。
  echo.
  pause
  exit /b 1
)

echo 正在同步数据包并构建 dist/ ...
python tools\build_data.py
if errorlevel 1 (
  echo 数据包生成失败，请检查 data 目录。
  pause
  exit /b 1
)

python tools\build.py
if errorlevel 1 (
  echo 构建失败。
  pause
  exit /b 1
)

echo.
echo 单机包已生成：
echo   %cd%\dist\index.html
echo 直接双击即可离线游玩（无需服务器、无需联网）。
echo.
pause
