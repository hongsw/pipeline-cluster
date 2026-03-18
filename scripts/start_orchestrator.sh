#!/usr/bin/env bash
# Elixir 오케스트레이터 + 대화형 CLI 실행
set -e

REGISTRATION_PORT=${REGISTRATION_PORT:-4001}
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ELIXIR_DIR="$(dirname "$SCRIPT_DIR")/elixir_pipeline"

echo "======================================"
echo "🚀 Elixir 오케스트레이터 시작"
echo "   등록 포트: ${REGISTRATION_PORT}"
echo "   디렉토리: ${ELIXIR_DIR}"
echo "======================================"

cd "$ELIXIR_DIR"
mix deps.get --quiet

export REGISTRATION_PORT
mix pipeline.cli
