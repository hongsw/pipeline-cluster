"""
main.py — 진입점 및 CLI
사용법:
  python main.py --goal "멀티 에이전트 AI의 최신 연구 동향"
  python main.py --goal "..." --session-id abc123  # 세션 재개
"""
from __future__ import annotations
import argparse
import asyncio
import logging
import sys
import uuid

import config
from client_factory import build_async_client
from cost_tracker import CostTracker
from memory import MemoryStore
from orchestrator import Orchestrator
from reflection import ReflectionEngine
from unstuck import UnstuckHandler


def setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # anthropic SDK 로그 억제
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="멀티 분산 에이전트 연구 시스템",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  python main.py --goal "2026년 멀티 에이전트 AI 기술 트렌드"
  python main.py --goal "양자 컴퓨팅의 현재 한계와 해결 방향" --max-parallel 3
  python main.py --goal "..." --session-id abc123 --verbose
        """,
    )
    parser.add_argument("--goal", required=True, help="연구 목표 (필수)")
    parser.add_argument("--session-id", default=None, help="기존 세션 ID (재개 시 사용)")
    parser.add_argument("--max-parallel", type=int, default=config.MAX_PARALLEL_AGENTS,
                        help=f"최대 병렬 에이전트 수 (기본: {config.MAX_PARALLEL_AGENTS})")
    parser.add_argument("--model", default=None, help="서브에이전트 모델 오버라이드")
    parser.add_argument("--verbose", "-v", action="store_true", help="상세 로그 출력")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    setup_logging(args.verbose)

    if not config.ANTHROPIC_API_KEY:
        print("❌ 오류: ANTHROPIC_API_KEY가 설정되지 않았습니다.")
        print("   .env 파일 또는 환경 변수를 설정하세요.")
        sys.exit(1)

    if args.model:
        config.DEFAULT_MODEL = args.model

    session_id = args.session_id or str(uuid.uuid4())[:8]
    print(f"\n{'='*50}")
    print(f"🤖 멀티 분산 에이전트 연구 시스템")
    print(f"{'='*50}")
    print(f"세션 ID    : {session_id}")
    print(f"병렬 에이전트: {args.max_parallel}개")
    print(f"모델       : {config.DEFAULT_MODEL}")

    # 의존성 구성
    client      = build_async_client()
    memory      = MemoryStore(session_id)
    cost        = CostTracker()
    reflection  = ReflectionEngine(client, cost)
    unstuck     = UnstuckHandler(client, cost, memory, reflection)
    orchestrator = Orchestrator(
        client, memory, cost, reflection, unstuck,
        max_parallel=args.max_parallel,
    )

    # 기존 세션 재개 확인
    existing = await memory.load_session()
    if existing:
        print(f"\n🔄 기존 세션 재개: {len(existing.tasks)}개 태스크, "
              f"{len(existing.global_findings)}개 발견물")

    # 실행
    try:
        final_state = await orchestrator.run(args.goal, session_id)
    except KeyboardInterrupt:
        print("\n\n⛔ 사용자 중단. 세션 상태가 저장되었습니다.")
        print(f"   재개: python main.py --goal '{args.goal}' --session-id {session_id}")
        sys.exit(0)
    except Exception as e:
        logging.exception("실행 오류")
        print(f"\n❌ 오류 발생: {e}")
        sys.exit(1)

    # 결과 출력
    print("\n" + "=" * 50)
    print("📋 최종 연구 보고서")
    print("=" * 50)
    print(final_state.final_synthesis)

    # 요약 통계
    solved = sum(1 for t in final_state.tasks if t.status.value == "solved")
    total  = len(final_state.tasks)
    print(f"\n{'─'*50}")
    print(f"✅ 해결: {solved}/{total}개 태스크")
    print(f"⚠️  막힘: {final_state.stuck_count}회")
    print(cost.format_summary())
    print(f"\n💾 세션 저장: memory/session_{session_id}.json")


if __name__ == "__main__":
    asyncio.run(main())
