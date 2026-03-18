#!/usr/bin/env bash
# join.sh — join.py 래퍼 (macOS / Linux / Raspberry Pi)
# 크로스플랫폼 메인 스크립트: scripts/join.py
# Windows:  scripts\windows\join.bat  또는  scripts\windows\join.ps1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# python3 또는 python 사용
PYTHON=$(command -v python3 || command -v python || echo "")
if [ -z "$PYTHON" ]; then
  echo "❌ Python 을 찾을 수 없습니다. Python 3.9 이상을 설치하세요."
  exit 1
fi

exec "$PYTHON" "$SCRIPT_DIR/join.py" "$@"
