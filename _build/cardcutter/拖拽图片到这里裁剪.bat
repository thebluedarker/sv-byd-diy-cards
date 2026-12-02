@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   BYD 卡面裁剪器 v2
echo   从 16:9 介绍图裁出干净白底异形卡面
echo   自动识别 类型(随从/法术/护符) x 稀有度(铜/银/金/虹)
echo ============================================
echo.

if "%~1"=="" (
  echo 用法：把「介绍图」或「整个文件夹」拖到本 .bat 图标上即可。
  echo.
  echo 也可以手动运行：
  echo   one   单张：  python card_cutter.py one "图片路径"
  echo   batch 批量：  python card_cutter.py batch "文件夹路径" --out "输出目录"
  echo.
  pause
  exit /b
)

set "INPUT=%~1"
echo 输入: %INPUT%
echo.

rem 判断是文件还是文件夹
if exist "%INPUT%\NUL" (
  echo [批量模式] 裁剪整个文件夹...
  python card_cutter.py batch "%INPUT%" --out "%~dp0输出卡面" --jobs 4
) else (
  echo [单张模式] 裁剪这一张...
  python card_cutter.py one "%INPUT%" --out "%~dp0输出卡面\%~n1.png"
)

echo.
echo ============================================
echo 完成！结果在 "输出卡面" 文件夹里。
echo ============================================
pause
