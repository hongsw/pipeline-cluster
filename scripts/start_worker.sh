#!/usr/bin/env bash
# 원격 디바이스에서 특정 팀 워커 실행 스크립트
# 사용법:
#   TEAM=planner ORCHESTRATOR_URL=http://192.168.1.100:4001 ./scripts/start_worker.sh
#   TEAM=implementer ORCHESTRATOR_URL=http://192.168.1.100:4001 ANTHROPIC_API_KEY=sk-xxx ./scripts/start_worker.sh

set -e

TEAM=${TEAM:?"❌ TEAM 환경변수 필요. 예: TEAM=planner"}
ORCHESTRATOR_URL=${ORCHESTRATOR_URL:-"http://localhost:4001"}
WORKER_PORT=${WORKER_PORT:-5001}
DEVICE_NAME=${DEVICE_NAME:-$(hostname)}

VALID_TEAMS="planner implementer validator demo analyzer"
if ! echo "$VALID_TEAMS" | grep -qw "$TEAM"; then
  echo "❌ 잘못된 TEAM: $TEAM"
  echo "   유효한 팀: $VALID_TEAMS"
  exit 1
fi

# 프로젝트 루트 기준 경로 설정
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "======================================"
echo "🤖 ${TEAM} 워커 시작"
echo "   오케스트레이터: ${ORCHESTRATOR_URL}"
echo "   포트: ${WORKER_PORT}"
echo "   디바이스: ${DEVICE_NAME}"
echo "======================================"

cd "$PROJECT_ROOT"

# 의존성 설치 (없는 경우)
if ! python -c "import aiohttp" 2>/dev/null; then
  echo "📦 의존성 설치 중..."
  pip install -r requirements.txt
fi

export ORCHESTRATOR_URL
export WORKER_PORT
export DEVICE_NAME

python -m "pipeline.workers.${TEAM}_worker"
