#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "=========================================================="
echo "  상판연구소 공용 GitHub 릴스 스킬팩 설치·동기화 (V5.3)"
echo "=========================================================="

echo ""
echo "[1/3] AI 스킬 설치 (내 개인 설정 voice.md · my_settings.json 보존)..."
for TARGET in "$HOME/.gemini/skills" "$HOME/.claude/skills" "$HOME/.agents/skills"; do
  mkdir -p "$TARGET"
  TMP_VOICE=""
  TMP_SETTINGS=""
  if [ -f "$TARGET/countertop-reels/voice.md" ]; then
    TMP_VOICE="$(mktemp)"
    cp "$TARGET/countertop-reels/voice.md" "$TMP_VOICE"
  fi
  if [ -f "$TARGET/countertop-reels/my_settings.json" ]; then
    TMP_SETTINGS="$(mktemp)"
    cp "$TARGET/countertop-reels/my_settings.json" "$TMP_SETTINGS"
  fi

  for SKILL_DIR in "$BASE_DIR/skills/"*; do
    [ -d "$SKILL_DIR" ] || continue
    NAME="$(basename "$SKILL_DIR")"
    rm -rf "$TARGET/$NAME"
    cp -R "$SKILL_DIR" "$TARGET/$NAME"
  done

  if [ -n "$TMP_VOICE" ] && [ -f "$TMP_VOICE" ]; then
    cp "$TMP_VOICE" "$TARGET/countertop-reels/voice.md"
    rm -f "$TMP_VOICE"
  fi
  if [ -n "$TMP_SETTINGS" ] && [ -f "$TMP_SETTINGS" ]; then
    cp "$TMP_SETTINGS" "$TARGET/countertop-reels/my_settings.json"
    rm -f "$TMP_SETTINGS"
  fi
  echo "  - 설치 완료 (개인 설정 보존): $TARGET"
done

if [ -d "$BASE_DIR/fonts" ]; then
  mkdir -p "$HOME/.local/share/fonts"
  cp -f "$BASE_DIR/fonts/"*.otf "$HOME/.local/share/fonts/" 2>/dev/null || true
fi

mkdir -p "$HOME/.claude/instagram"
if [ ! -f "$HOME/.claude/instagram/voice.md" ]; then
  cp "$HOME/.gemini/skills/countertop-reels/voice.md" "$HOME/.claude/instagram/voice.md"
  echo "  - 말투 프로필 초기화: $HOME/.claude/instagram/voice.md"
fi

echo ""
echo "[2/3] Python 필수 패키지 설치..."
PY_BIN="python3"
command -v "$PY_BIN" >/dev/null 2>&1 || PY_BIN="python"
if command -v "$PY_BIN" >/dev/null 2>&1; then
  "$PY_BIN" -m pip install -q -r "$BASE_DIR/requirements.txt" \
    || "$PY_BIN" -m pip install -q --break-system-packages -r "$BASE_DIR/requirements.txt"
  echo "  - Python 패키지 설치 완료"
else
  echo "  ! 경고: Python 3가 설치되어 있지 않습니다 (https://www.python.org/downloads/)"
fi

echo ""
echo "[3/3] 영상·검증 도구 확인 (ffmpeg, node)..."
if command -v ffmpeg >/dev/null 2>&1; then
  echo "  - ffmpeg 확인됨: $(command -v ffmpeg)"
else
  echo "  ! 경고: ffmpeg가 필요합니다 (macOS: brew install ffmpeg / Ubuntu: sudo apt-get install -y ffmpeg)"
fi
if command -v node >/dev/null 2>&1; then
  echo "  - node 확인됨: $(command -v node)"
fi

echo ""
echo "설치 및 동기화 완료!"
