"""
sub_agent.py — 개별 연구 워커 에이전트
단일 태스크 실행, 대화 이력 유지, 태그 파싱
"""
from __future__ import annotations
import logging
import re
import time

import anthropic

import config
import prompts
from client_factory import call_with_retry
from cost_tracker import CostTracker
from agent_types import AgentResult, ResearchTask, TaskStatus, TokenUsage

logger = logging.getLogger(__name__)


class SubAgent:
    def __init__(
        self,
        agent_id: str,
        client: anthropic.AsyncAnthropic,
        cost_tracker: CostTracker,
        model: str = config.DEFAULT_MODEL,
    ):
        self.agent_id = agent_id
        self._client = client
        self._cost_tracker = cost_tracker
        self.model = model
        self._history: list[dict] = []  # SDK 메시지 형식

    async def execute(self, task: ResearchTask) -> AgentResult:
        """태스크 실행 → AgentResult 반환"""
        messages = self._build_messages(task.query)
        t0 = time.monotonic()

        msg = await call_with_retry(
            self._client,
            model=self.model,
            system=prompts.SUB_AGENT_SYSTEM,
            messages=messages,
            max_tokens=config.MAX_TOKENS_PER_CALL,
        )

        duration = time.monotonic() - t0
        text = self._extract_text(msg)
        usage = await self._cost_tracker.record(self.agent_id, msg.usage, self.model)
        is_solved, is_blocked, tags = self._parse_tags(text)

        # 대화 이력에 추가 (연속 대화 지원)
        self._history.append({"role": "user", "content": task.query})
        self._history.append({"role": "assistant", "content": text})

        logger.info(
            "[%s] 태스크 완료 | solved=%s blocked=%s | %.1fs",
            self.agent_id, is_solved, is_blocked, duration
        )
        return AgentResult(
            agent_id=self.agent_id,
            task_id=task.task_id,
            raw_response=text,
            usage=usage,
            stop_reason=msg.stop_reason or "unknown",
            is_solved=is_solved,
            is_blocked=is_blocked,
            tags_found=tags,
            duration_seconds=duration,
        )

    async def continue_with_context(self, additional_context: str, task_id: str) -> AgentResult:
        """기존 대화에 추가 컨텍스트를 주입하여 계속 진행"""
        messages = list(self._history) + [
            {"role": "user", "content": additional_context}
        ]
        t0 = time.monotonic()

        msg = await call_with_retry(
            self._client,
            model=self.model,
            system=prompts.SUB_AGENT_SYSTEM,
            messages=messages,
            max_tokens=config.MAX_TOKENS_PER_CALL,
        )

        duration = time.monotonic() - t0
        text = self._extract_text(msg)
        usage = await self._cost_tracker.record(self.agent_id, msg.usage, self.model)
        is_solved, is_blocked, tags = self._parse_tags(text)

        self._history.append({"role": "user", "content": additional_context})
        self._history.append({"role": "assistant", "content": text})

        return AgentResult(
            agent_id=self.agent_id,
            task_id=task_id,
            raw_response=text,
            usage=usage,
            stop_reason=msg.stop_reason or "unknown",
            is_solved=is_solved,
            is_blocked=is_blocked,
            tags_found=tags,
            duration_seconds=duration,
        )

    def reset_history(self) -> None:
        """새 전략 시도 시 대화 이력 초기화"""
        self._history.clear()

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────────
    def _build_messages(self, query: str) -> list[dict]:
        return list(self._history) + [{"role": "user", "content": query}]

    def _parse_tags(self, text: str) -> tuple[bool, bool, list[str]]:
        tags = []
        is_solved  = bool(re.search(re.escape(config.SOLVED_TAG),  text))
        is_blocked = bool(re.search(re.escape(config.BLOCKED_TAG), text))
        is_partial = bool(re.search(re.escape(config.PARTIAL_TAG), text))
        if is_solved:  tags.append(config.SOLVED_TAG)
        if is_blocked: tags.append(config.BLOCKED_TAG)
        if is_partial: tags.append(config.PARTIAL_TAG)
        # [SOLVED]가 있으면 blocked 무시
        if is_solved:
            is_blocked = False
        return is_solved, is_blocked, tags

    def _extract_text(self, msg: anthropic.types.Message) -> str:
        for block in msg.content:
            if hasattr(block, "text"):
                return block.text
        return ""
