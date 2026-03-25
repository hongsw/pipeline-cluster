"""
unstuck.py — 4단계 막힘 탈출 핸들러
전략1: 질문 재표현 → 전략2: 문제 분해 → 전략3: 컨텍스트 주입 → 전략4: 에스컬레이션
"""
from __future__ import annotations
import asyncio
import json
import logging
import re
import uuid

import anthropic

import config
import prompts
from client_factory import call_with_retry
from cost_tracker import CostTracker
from memory import MemoryStore
from reflection import ReflectionEngine
from sub_agent import SubAgent
from agent_types import (
    AgentResult, ResearchTask, TaskStatus,
    TokenUsage, UnstuckAttempt, UnstuckStrategy,
)

logger = logging.getLogger(__name__)
_UNSTUCK_AGENT_ID = "unstuck-handler"


class UnstuckHandler:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        cost_tracker: CostTracker,
        memory: MemoryStore,
        reflection: ReflectionEngine,
    ):
        self._client = client
        self._cost_tracker = cost_tracker
        self._memory = memory
        self._reflection = reflection

    async def attempt_unstuck(
        self,
        task: ResearchTask,
        agent: SubAgent,
    ) -> tuple[AgentResult, UnstuckStrategy, bool]:
        """
        4가지 전략을 순서대로 시도.
        반환: (결과, 사용된 전략, 성공 여부)
        """
        blocked_reason = self._extract_blocked_reason(task.reflection_notes)
        strategies = [
            (UnstuckStrategy.REPHRASE,       self._strategy_rephrase),
            (UnstuckStrategy.DECOMPOSE,       self._strategy_decompose),
            (UnstuckStrategy.CONTEXT_INJECT,  self._strategy_context_inject),
            (UnstuckStrategy.ESCALATE,        self._strategy_escalate),
        ]

        last_result: AgentResult | None = None
        for attempt_num, (strategy, fn) in enumerate(strategies, 1):
            logger.info(
                "[막힘탈출] 전략 %d/4: %s | 태스크 %s",
                attempt_num, strategy.value, task.task_id[:8]
            )
            if strategy in (UnstuckStrategy.REPHRASE, UnstuckStrategy.DECOMPOSE):
                result, success = await fn(task, agent, blocked_reason, attempt_num)
            elif strategy == UnstuckStrategy.CONTEXT_INJECT:
                result, success = await fn(task, agent, blocked_reason, attempt_num)
            else:  # ESCALATE
                result, success = await fn(task, blocked_reason, attempt_num)

            last_result = result
            if success:
                logger.info("[막힘탈출] 전략 %s 성공!", strategy.value)
                return result, strategy, True

        logger.error("[막힘탈출] 모든 전략 실패. 태스크 %s", task.task_id[:8])
        await self._memory.increment_stuck()
        return last_result, UnstuckStrategy.ESCALATE, False  # type: ignore

    # ── 전략 1: 질문 재표현 ──────────────────────────────────────────────────
    async def _strategy_rephrase(
        self, task: ResearchTask, agent: SubAgent,
        blocked_reason: str, attempt: int
    ) -> tuple[AgentResult, bool]:
        msg = await call_with_retry(
            self._client,
            model=config.DEFAULT_MODEL,
            system=prompts.UNSTUCK_REPHRASE_SYSTEM,
            messages=[{"role": "user", "content": prompts.format_rephrase_prompt(
                task.query, blocked_reason
            )}],
            max_tokens=512,
        )
        await self._cost_tracker.record(_UNSTUCK_AGENT_ID, msg.usage, config.DEFAULT_MODEL)
        text = self._extract_text(msg)

        new_query = self._parse_json_field(text, "rephrased_query", task.query)
        logger.debug("재표현된 질문: %s", new_query[:80])

        modified_task = ResearchTask(
            task_id=task.task_id,
            query=new_query,
            session_id=task.session_id,
            assigned_agent_id=agent.agent_id,
            depth=task.depth,
            parent_task_id=task.parent_task_id,
        )
        agent.reset_history()
        result, solved = await self._reflection.reflection_loop(modified_task, agent, self._memory)
        # 원래 task에 결과 반영
        if solved:
            task.result = result.raw_response
            task.status = TaskStatus.SOLVED
            await self._memory.update_task(task)
        return result, solved

    # ── 전략 2: 문제 분해 ────────────────────────────────────────────────────
    async def _strategy_decompose(
        self, task: ResearchTask, agent: SubAgent,
        blocked_reason: str, attempt: int
    ) -> tuple[AgentResult, bool]:
        msg = await call_with_retry(
            self._client,
            model=config.DEFAULT_MODEL,
            system=prompts.UNSTUCK_DECOMPOSE_SYSTEM,
            messages=[{"role": "user", "content": prompts.format_decompose_prompt(
                task.query, blocked_reason
            )}],
            max_tokens=512,
        )
        await self._cost_tracker.record(_UNSTUCK_AGENT_ID, msg.usage, config.DEFAULT_MODEL)
        text = self._extract_text(msg)
        sub_queries = self._parse_json_field(text, "sub_queries", [])

        if not sub_queries:
            return await self._make_dummy_result(task.task_id, agent.agent_id), False

        # 하위 질문들 병렬 실행
        async def run_sub(q: str) -> tuple[AgentResult, bool]:
            sub_id = str(uuid.uuid4())
            sub_task = ResearchTask(
                task_id=sub_id,
                query=q,
                session_id=task.session_id,
                assigned_agent_id=agent.agent_id,
                parent_task_id=task.task_id,
                depth=task.depth + 1,
            )
            sub_agent = SubAgent(
                agent_id=f"decompose-{sub_id[:6]}",
                client=self._client,
                cost_tracker=self._cost_tracker,
            )
            return await self._reflection.reflection_loop(sub_task, sub_agent, self._memory)

        results = await asyncio.gather(*[run_sub(q) for q in sub_queries])
        solved_results = [r for r, ok in results if ok]

        if solved_results:
            combined = "\n\n".join(r.raw_response for r in solved_results)
            task.result = combined
            task.status = TaskStatus.SOLVED
            await self._memory.update_task(task)
            return solved_results[0], True

        return results[0][0], False

    # ── 전략 3: 컨텍스트 주입 ────────────────────────────────────────────────
    async def _strategy_context_inject(
        self, task: ResearchTask, agent: SubAgent,
        blocked_reason: str, attempt: int
    ) -> tuple[AgentResult, bool]:
        findings = await self._memory.get_all_findings()
        if not findings:
            logger.debug("발견물 없음. 컨텍스트 주입 건너뜀.")
            return await self._make_dummy_result(task.task_id, agent.agent_id), False

        context_prompt = prompts.format_context_inject_prompt(task.query, findings)
        result = await agent.continue_with_context(context_prompt, task.task_id)

        if result.is_solved:
            task.result = result.raw_response
            task.status = TaskStatus.SOLVED
            await self._memory.update_task(task)
            return result, True
        return result, False

    # ── 전략 4: 에스컬레이션 (상위 모델) ─────────────────────────────────────
    async def _strategy_escalate(
        self, task: ResearchTask,
        blocked_reason: str, attempt: int
    ) -> tuple[AgentResult, bool]:
        if task.depth >= config.MAX_ESCALATION_DEPTH:
            logger.warning("[에스컬레이션] 최대 깊이 도달. 태스크 FAILED 처리.")
            task.status = TaskStatus.FAILED
            await self._memory.update_task(task)
            return await self._make_dummy_result(task.task_id, "escalation"), False

        findings = await self._memory.get_all_findings()
        history = [task.reflection_notes] if task.reflection_notes else []
        esc_prompt = prompts.format_escalation_prompt(task.query, history, findings)

        escalation_agent = SubAgent(
            agent_id=f"escalation-{task.task_id[:6]}",
            client=self._client,
            cost_tracker=self._cost_tracker,
            model=config.ORCHESTRATOR_MODEL,  # 더 강력한 모델
        )
        esc_task = ResearchTask(
            task_id=task.task_id,
            query=esc_prompt,
            session_id=task.session_id,
            assigned_agent_id=escalation_agent.agent_id,
            depth=task.depth + 1,
            parent_task_id=task.task_id,
        )

        result = await escalation_agent.execute(esc_task)
        task.status = TaskStatus.ESCALATED

        if result.is_solved:
            task.result = result.raw_response
            task.status = TaskStatus.SOLVED
            await self._memory.update_task(task)
            return result, True

        await self._memory.update_task(task)
        return result, False

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────────
    def _extract_blocked_reason(self, notes: str) -> str:
        match = re.search(r'\[BLOCKED:\s*([^\]]+)\]', notes)
        return match.group(1) if match else "이전 시도에서 막힘 발생"

    def _parse_json_field(self, text: str, field: str, default):
        try:
            json_match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group()).get(field, default)
        except (json.JSONDecodeError, ValueError):
            pass
        return default

    def _extract_text(self, msg: anthropic.types.Message) -> str:
        for block in msg.content:
            if hasattr(block, "text"):
                return block.text
        return ""

    async def _make_dummy_result(self, task_id: str, agent_id: str) -> AgentResult:
        return AgentResult(
            agent_id=agent_id,
            task_id=task_id,
            raw_response="[전략 실패: 응답 없음]",
            usage=TokenUsage(),
            stop_reason="failed",
            is_solved=False,
            is_blocked=True,
        )
