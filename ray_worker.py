"""
ray_worker.py — Ray 분산 에이전트 워커
기존 SubAgent/ReflectionEngine 코드를 그대로 사용하며,
Ray Actor로 감싸서 다른 머신에서 실행 가능하게 만든다.
"""
from __future__ import annotations
import logging

import ray

import config

logger = logging.getLogger(__name__)


@ray.remote
class AgentWorker:
    """
    각 머신에서 실행되는 Ray 원격 Actor.
    하나의 ResearchTask를 담당하며 reflection_loop + unstuck 전략을 수행.

    Ray는 이 Actor를 클러스터 내 임의 노드에 배치한다.
    """

    def __init__(self, memory_dir: str = config.MEMORY_DIR):
        # 원격 프로세스에서 의존성을 새로 초기화
        from client_factory import build_async_client
        from cost_tracker import CostTracker
        from memory import MemoryStore
        from reflection import ReflectionEngine
        from unstuck import UnstuckHandler

        self._client = build_async_client()
        self._cost = CostTracker()
        self._memory = MemoryStore(memory_dir)
        self._reflection = ReflectionEngine(self._client, self._cost)
        self._unstuck = UnstuckHandler(
            self._client, self._cost, self._memory, self._reflection
        )
        logger.info("[AgentWorker] 초기화 완료 — node: %s", self._node_id())

    async def run_task(self, task) -> tuple:
        """
        태스크 실행 — reflection_loop → (막힘 시) unstuck 전략 순서로 진행.
        반환: (AgentResult, is_solved)
        """
        from sub_agent import SubAgent

        agent = SubAgent(
            agent_id=task.assigned_agent_id,
            client=self._client,
            cost_tracker=self._cost,
        )

        result, is_solved = await self._reflection.reflection_loop(
            task, agent, self._memory
        )

        if not is_solved:
            logger.info("[AgentWorker] 막힘 감지 → 탈출 전략 시도")
            result, strategy, is_solved = await self._unstuck.attempt_unstuck(
                task, agent
            )
            if is_solved:
                logger.info("[AgentWorker] 전략 '%s' 성공", strategy.value)

        return result, is_solved

    async def get_cost_summary(self) -> dict:
        """비용 요약 반환 (집계용)"""
        total = await self._cost.get_session_total()
        return {
            "total_tokens": total.total_tokens,
            "cost_usd": total.estimated_cost_usd,
        }

    def _node_id(self) -> str:
        try:
            return ray.get_runtime_context().get_node_id()
        except Exception:
            return "unknown"
