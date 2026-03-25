"""
reflection.py — 반성 루프 + 막힘 감지
에이전트 응답을 평가하고, 해결/부분/막힘을 판정한다.
"""
from __future__ import annotations
import json
import logging
import re

import anthropic

import config
import prompts
from client_factory import call_with_retry
from cost_tracker import CostTracker
from memory import MemoryStore
from agent_types import AgentResult, ReflectionVerdict, ResearchTask, TaskStatus

logger = logging.getLogger(__name__)

_REFLECTION_AGENT_ID = "reflection-engine"


class ReflectionEngine:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        cost_tracker: CostTracker,
        max_iterations: int = config.MAX_REFLECTION_ITERATIONS,
    ):
        self._client = client
        self._cost_tracker = cost_tracker
        self.max_iterations = max_iterations

    async def evaluate(self, task: ResearchTask, result: AgentResult) -> ReflectionVerdict:
        """에이전트 응답의 품질을 독립적으로 평가"""
        # 태그가 명확하면 빠른 경로
        if result.is_solved:
            return ReflectionVerdict.SOLVED
        if result.is_blocked and task.iterations == 0:
            return ReflectionVerdict.BLOCKED

        msg = await call_with_retry(
            self._client,
            model=config.DEFAULT_MODEL,
            system=prompts.REFLECTION_SYSTEM,
            messages=[{
                "role": "user",
                "content": prompts.format_reflection_prompt(
                    task.query, result.raw_response
                ),
            }],
            max_tokens=512,
        )
        await self._cost_tracker.record(_REFLECTION_AGENT_ID, msg.usage, config.DEFAULT_MODEL)

        text = self._extract_text(msg)
        return self._parse_verdict(text)

    async def reflection_loop(
        self,
        task: ResearchTask,
        agent,  # SubAgent (순환 임포트 방지를 위해 타입 힌트 생략)
        memory: MemoryStore,
    ) -> tuple[AgentResult, bool]:
        """
        반성 루프 실행
        반환: (최종 AgentResult, 해결 여부)
        """
        last_result: AgentResult | None = None

        while task.iterations < self.max_iterations:
            task.iterations += 1
            logger.info(
                "[태스크 %s] 반성 루프 %d/%d 시작",
                task.task_id[:8], task.iterations, self.max_iterations
            )

            result = await agent.execute(task)
            last_result = result
            verdict = await self.evaluate(task, result)

            logger.info(
                "[태스크 %s] 판정: %s",
                task.task_id[:8], verdict.value
            )

            if verdict == ReflectionVerdict.SOLVED:
                task.status = TaskStatus.SOLVED
                task.result = result.raw_response
                await memory.update_task(task)
                return result, True

            if verdict == ReflectionVerdict.BLOCKED:
                task.status = TaskStatus.BLOCKED
                task.reflection_notes += f"\n[반복{task.iterations}] {verdict.value}"
                await memory.update_task(task)
                return result, False

            # PARTIAL → 계속
            task.reflection_notes += f"\n[반복{task.iterations}] partial, 계속 탐색"
            await memory.update_task(task)

        # 최대 반복 소진 → 막힘으로 처리
        logger.warning("[태스크 %s] 최대 반복 소진 → 막힘 처리", task.task_id[:8])
        task.status = TaskStatus.BLOCKED
        await memory.update_task(task)
        return last_result, False  # type: ignore[return-value]

    def is_stuck(self, task: ResearchTask) -> bool:
        return (
            task.iterations >= self.max_iterations
            or task.status == TaskStatus.BLOCKED
        )

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────────
    def _parse_verdict(self, text: str) -> ReflectionVerdict:
        try:
            json_match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                v = data.get("verdict", "partial").lower()
                return ReflectionVerdict(v)
        except (json.JSONDecodeError, ValueError):
            pass
        # 파싱 실패 → 보수적으로 PARTIAL
        logger.debug("반성 판정 파싱 실패, PARTIAL로 처리: %s", text[:100])
        return ReflectionVerdict.PARTIAL

    def _extract_text(self, msg: anthropic.types.Message) -> str:
        for block in msg.content:
            if hasattr(block, "text"):
                return block.text
        return ""
