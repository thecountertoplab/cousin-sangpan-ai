#!/usr/bin/env bash
# Antigravity Remote (Ubuntu VM) 새 대화용 1줄 자동 환경 준비 + 공용 GitHub 동기화 스크립트
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[bootstrap] ffmpeg 설치 중..."
  sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg >/dev/null
fi

if ! python3 -c "import supertonic, PIL, numpy, cv2, huggingface_hub, cryptography" >/dev/null 2>&1; then
  echo "[bootstrap] Python 필수 패키지 설치 중..."
  python3 -m pip install -q --break-system-packages -r "$BASE_DIR/requirements.txt" \
    || python3 -m pip install -q -r "$BASE_DIR/requirements.txt"
fi

if [ -d "$BASE_DIR/fonts" ]; then
  mkdir -p "$HOME/.local/share/fonts"
  cp -f "$BASE_DIR/fonts/"*.otf "$HOME/.local/share/fonts/" 2>/dev/null || true
fi

if [ -f "$BASE_DIR/AGENTS.md" ]; then
  cp -f "$BASE_DIR/AGENTS.md" "$HOME/AGENTS.md"
  cp -f "$BASE_DIR/AGENTS.md" "$HOME/GEMINI.md"
fi

SYNC_SCRIPT="$BASE_DIR/skills/countertop-reels/scripts/sync_github_skills.py"
if [ -f "$SYNC_SCRIPT" ]; then
  echo "[bootstrap] 공용 GitHub 최신 Push 확인 및 우선순위 병합 실행 중..."
  python3 "$SYNC_SCRIPT" --repo-dir "$BASE_DIR" || true
fi

echo "[bootstrap] 준비 완료!"
echo "  AUTO_REEL=$BASE_DIR/skills/countertop-reels/scripts/auto_reel.py"
echo "  PUBLISH=$BASE_DIR/skills/countertop-reels/scripts/publish_reel.py"
echo "  SYNC=$SYNC_SCRIPT"
