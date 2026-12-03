@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
set "BASE_DIR=%~dp0"
if "%BASE_DIR:~-1%"=="\" set "BASE_DIR=%BASE_DIR:~0,-1%"
set "AUTO_SCRIPT=%BASE_DIR%\skills\countertop-reels\scripts\auto_reel.py"

set "PY_CMD=python"
where py >nul 2>&1 && set "PY_CMD=py -3"

if not "%~2"=="" (
  %PY_CMD% "%AUTO_SCRIPT%" %*
  pause
  exit /b %errorlevel%
)

set "PHOTO_DIR=%~1"
if "%PHOTO_DIR%"=="" (
  echo === 상판연구소 30초 비포/애프터 릴스 간편 제작 ===
  set /p "PHOTO_DIR=1) 시공 사진 폴더 경로를 붙여넣고 엔터: "
)
set "PHOTO_DIR=%PHOTO_DIR:"=%"

echo.
echo 2) 협업으로 함께 바꾼 항목이 있나요?
echo    [엔터] 없음 (상판·싱크볼·수전만 시공)
echo    [1] 벽 타일 협업
echo    [2] 싱크대 도어 협업
echo    [3] 벽 타일 + 도어 모두 협업
set "CHOICE="
set /p "CHOICE=번호 선택 (기본 엔터): "

set "COLLAB=none"
if "%CHOICE%"=="1" set "COLLAB=tile"
if "%CHOICE%"=="2" set "COLLAB=door"
if "%CHOICE%"=="3" set "COLLAB=tile,door"

set "MEMO="
set /p "MEMO=3) 시공 기간 메모 (예: 반나절, 하루 / 모르면 그냥 엔터): "

echo.
%PY_CMD% "%AUTO_SCRIPT%" "%PHOTO_DIR%" --collab "%COLLAB%" --memo "%MEMO%"
echo.
pause
