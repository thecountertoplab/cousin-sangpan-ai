#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
AUTO_SCRIPT="$BASE_DIR/skills/countertop-reels/scripts/auto_reel.py"
PY_BIN="python3"
command -v "$PY_BIN" >/dev/null 2>&1 || PY_BIN="python"

if [ $# -ge 1 ]; then
  exec "$PY_BIN" "$AUTO_SCRIPT" "$@"
fi

echo "=== 상판연구소 30초 비포/애프터 릴스 간편 제작 ==="
read -r -p "1) 시공 사진 폴더 경로를 입력하세요: " PHOTO_DIR
PHOTO_DIR="${PHOTO_DIR%\"}"
PHOTO_DIR="${PHOTO_DIR#\"}"
PHOTO_DIR="${PHOTO_DIR%\'}"
PHOTO_DIR="${PHOTO_DIR#\'}"

echo "2) 협업으로 함께 바꾼 항목이 있나요?"
echo "   [엔터] 없음 (상판·싱크볼·수전만 시공)"
echo "   [1] 벽 타일 협업"
echo "   [2] 싱크대 도어 협업"
echo "   [3] 벽 타일 + 도어 모두 협업"
read -r -p "번호 선택 (기본 엔터): " CHOICE

COLLAB="none"
case "$CHOICE" in
  1) COLLAB="tile" ;;
  2) COLLAB="door" ;;
  3) COLLAB="tile,door" ;;
esac

read -r -p "3) 시공 기간 메모 (예: 반나절, 하루 / 모르면 그냥 엔터): " MEMO

exec "$PY_BIN" "$AUTO_SCRIPT" "$PHOTO_DIR" --collab "$COLLAB" --memo "$MEMO"
