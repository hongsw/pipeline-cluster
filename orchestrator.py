"""
orchestrator.py — 중앙 조율자
목표 분해 → 병렬 에이전트 실행 → 결과 통합
"""
from __future__ import annotations
import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timezone

import anthropic

import config
import prompts
from client_factory import call_with_retry
from cost_tracker import CostTracker
from memory import MemoryStore
from reflection import ReflectionEngine
from sub_agent import SubAgent
from agent_types import (
    AgentResult, ResearchTask, SessionState, TaskStatus,
)
from unstuck import UnstuckHandler

logger = logging.getLogger(__name__)


class Orchestrator:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        memory: MemoryStore,
        cost_tracker: CostTracker,
        reflection: ReflectionEngine,
        unstuck: UnstuckHandler,
        max_parallel: int = config.MAX_PARALLEL_AGENTS,
    ):
        self._client = client
        self._memory = memory
        self._cost = cost_tracker
        self._reflection = reflection
        self._unstuck = unstuck
        self._semaphore = asyncio.Semaphore(max_parallel)

    async def run(self, research_goal: str, session_id: str) -> SessionState:
        """전체 연구 파이프라인 실행"""
        now = datetime.now(timezone.utc).isoformat()

        # 세션 초기화
        state = SessionState(
            session_id=session_id,
            research_goal=research_goal,
            started_at=now,
        )
        await self._memory.save_session(state)

        print(f"\n🔬 연구 목표: {research_goal}")
        print("─" * 50)

        # 1단계: 목표 분해
        print("📋 목표 분해 중...")
        tasks = await self._decompose_goal(research_goal, session_id)
        state.tasks = tasks
        await self._memory.save_session(state)
        print(f"   → {len(tasks)}개 하위 과제 생성")

        # 2단계: 병렬 에이전트 실행
        print(f"\n🚀 {len(tasks)}개 에이전트 병렬 실행 중...")
        await self._run_parallel_agents(tasks, session_id)

        # 3단계: 결과 통합
        print("\n📊 결과 통합 중...")
        findings = await self._memory.get_all_findings()
        synthesis = await self._synthesize(research_goal, findings)

        # 세션 마무리
        final_state = await self._memory.load_session()
        if final_state:
            total = await self._cost.get_session_total()
            final_state.final_synthesis = synthesis
            final_state.total_cost_usd = total.estimated_cost_usd
            final_state.total_tokens = total.total_tokens
            final_state.completed_at = datetime.now(timezone.utc).isoformat()
            await self._memory.save_session(final_state)
            return final_state

        return state

    # ── 목표 분해 ─────────────────────────────────────────────────────────────
    async def _decompose_goal(self, goal: str, session_id: str) -> list[ResearchTask]:
        msg = await call_with_retry(
            self._client,
            model=config.ORCHESTRATOR_MODEL,
            system=prompts.ORCHESTRATOR_SYSTEM,
            messages=[{"role": "user", "content": f"연구 목표: {goal}"}],
            max_tokens=1024,
        )
        await self._cost.record("orchestrator", msg.usage, config.ORCHESTRATOR_MODEL)

        text = self._extract_text(msg)
        queries = self._parse_task_list(text)

        tasks = []
        for q in queries:
            tid = str(uuid.uuid4())
            tasks.append(ResearchTask(
                task_id=tid,
                query=q,
                session_id=session_id,
                assigned_agent_id=f"agent-{tid[:6]}",
                created_at=datetime.now(timezone.utc).isoformat(),
                updated_at=datetime.now(timezone.utc).isoformat(),
            ))
        return tasks

    # ── 병렬 실행 ─────────────────────────────────────────────────────────────
    async def _run_parallel_agents(
        self, tasks: list[ResearchTask], session_id: str
    ) -> None:
        async def run_with_sem(task: ResearchTask) -> None:
            async with self._semaphore:
                await self._run_single_agent(task)

        await asyncio.gather(*[run_with_sem(t) for t in tasks])

    async def _run_single_agent(self, task: ResearchTask) -> None:
        print(f"  ▶ [{task.assigned_agent_id}] {task.query[:60]}...")
        task.status = TaskStatus.RUNNING
        await self._memory.update_task(task)

        agent = SubAgent(
            agent_id=task.assigned_agent_id,
            client=self._client,
            cost_tracker=self._cost,
        )

        # 반성 루프 실행
        result, is_solved = await self._reflection.reflection_loop(
            task, agent, self._memory
        )

        if is_solved:
            print(f"  ✅ [{task.assigned_agent_id}] 해결 완료")
            await self._memory.append_finding(result.raw_response)
        else:
            # 막힘 → 탈출 시도
            print(f"  ⚠️  [{task.assigned_agent_id}] 막힘 감지 → 탈출 전략 시도")
            result, strategy, success = await self._unstuck.attempt_unstuck(task, agent)
            if success:
                print(f"  ✅ [{task.assigned_agent_id}] 전략 '{strategy.value}'으로 탈출 성공")
                await self._memory.append_finding(result.raw_response)
            else:
                print(f"  ❌ [{task.assigned_agent_id}] 모든 전략 실패")

    # ── 결과 통합 ─────────────────────────────────────────────────────────────
    async def _synthesize(self, goal: str, findings: list[str]) -> str:
        if not findings:
            return "연구 결과가 없습니다. 모든 에이전트가 막힘 상태에 빠졌습니다."

        msg = await call_with_retry(
            self._client,
            model=config.ORCHESTRATOR_MODEL,
            system=prompts.SYNTHESIS_SYSTEM,
            messages=[{"role": "user", "content": prompts.format_synthesis_prompt(
                goal, findings
            )}],
            max_tokens=config.MAX_TOKENS_PER_CALL,
        )
        await self._cost.record("synthesizer", msg.usage, config.ORCHESTRATOR_MODEL)
        return self._extract_text(msg)

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────────
    def _parse_task_list(self, text: str) -> list[str]:
        try:
            json_match = re.search(r'\{[^{}]*"tasks"[^{}]*\}', text, re.DOTALL)
            if not json_match:
                json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                tasks = data.get("tasks", [])
                return [t.get("query", t) if isinstance(t, dict) else t for t in tasks]
        except (json.JSONDecodeError, ValueError):
            pass
        # 파싱 실패 → 원래 목표 단일 태스크
        logger.warning("태스크 목록 파싱 실패. 단일 태스크로 실행.")
        return [text.strip()[:500]]

    def _extract_text(self, msg: anthropic.types.Message) -> str:
        for block in msg.content:
            if hasattr(block, "text"):
                return block.text
        return ""
