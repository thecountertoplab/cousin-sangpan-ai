@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
set "BASE_DIR=%~dp0"
if "%BASE_DIR:~-1%"=="\" set "BASE_DIR=%BASE_DIR:~0,-1%"

echo ==========================================================
echo   상판연구소 공용 GitHub 릴스 스킬팩 설치·동기화 (V5.3)
echo ==========================================================
echo.

echo [1/3] AI 스킬 설치 중 (내 설정 voice.md · my_settings.json 보존)...
for %%T in ("%USERPROFILE%\.gemini\skills" "%USERPROFILE%\.claude\skills" "%USERPROFILE%\.agents\skills") do (
  if not exist %%T mkdir %%T
  set "SAVED_VOICE="
  set "SAVED_SETTINGS="
  if exist "%%~T\countertop-reels\voice.md" (
    copy /Y "%%~T\countertop-reels\voice.md" "%TEMP%\ct_voice_bak.md" >nul
    set "SAVED_VOICE=1"
  )
  if exist "%%~T\countertop-reels\my_settings.json" (
    copy /Y "%%~T\countertop-reels\my_settings.json" "%TEMP%\ct_settings_bak.json" >nul
    set "SAVED_SETTINGS=1"
  )
  xcopy "%BASE_DIR%\skills\*" "%%~T\" /E /I /Y /Q >nul
  if "!SAVED_VOICE!"=="1" (
    copy /Y "%TEMP%\ct_voice_bak.md" "%%~T\countertop-reels\voice.md" >nul
    del /Q "%TEMP%\ct_voice_bak.md" >nul 2>&1
  )
  if "!SAVED_SETTINGS!"=="1" (
    copy /Y "%TEMP%\ct_settings_bak.json" "%%~T\countertop-reels\my_settings.json" >nul
    del /Q "%TEMP%\ct_settings_bak.json" >nul 2>&1
  )
  echo   - 설치 완료 (개인 설정 보존): %%~T
)

if not exist "%USERPROFILE%\.claude\instagram" mkdir "%USERPROFILE%\.claude\instagram"
if not exist "%USERPROFILE%\.claude\instagram\voice.md" (
  copy /Y "%BASE_DIR%\skills\countertop-reels\voice.md" "%USERPROFILE%\.claude\instagram\voice.md" >nul
)

echo.
echo [2/3] Python 필수 패키지 설치 중...
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 -m pip install -r "%BASE_DIR%\requirements.txt"
) else (
  where python >nul 2>&1
  if %errorlevel%==0 (
    python -m pip install -r "%BASE_DIR%\requirements.txt"
  ) else (
    echo   ! 경고: Python 3가 설치되어 있지 않습니다.
  )
)

echo.
echo [3/3] 필수 도구 확인 (ffmpeg, node)...
where ffmpeg >nul 2>&1 && echo   - ffmpeg 확인됨 || echo   ! 경고: winget install Gyan.FFmpeg 를 실행해 주세요.
where node >nul 2>&1 && echo   - node 확인됨

echo.
echo 설치 완료!
pause
