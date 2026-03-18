#!/usr/bin/env bash
# leave.sh — leave.py 래퍼 (macOS / Linux / Raspberry Pi)
# 크로스플랫폼 메인 스크립트: scripts/leave.py
# Windows:  scripts\windows\leave.bat

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PYTHON=$(command -v python3 || command -v python || echo "")
if [ -z "$PYTHON" ]; then
  echo "❌ Python 을 찾을 수 없습니다."
  exit 1
fi

exec "$PYTHON" "$SCRIPT_DIR/leave.py" "$@"
