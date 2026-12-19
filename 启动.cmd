@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 青梧云枢 · 本地预览

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没有找到 Python 3。
  echo 本项目的本地服务只用 Python 标准库，安装 Python 3 后重试；
  echo 或者用任意静态服务器把这个目录跑起来。
  echo.
  pause
  exit /b 1
)

echo 正在同步数据包...
python tools\build_data.py
if errorlevel 1 (
  echo 数据包生成失败，请检查 data 目录。
  pause
  exit /b 1
)

echo.
python serve.py %*
pause
