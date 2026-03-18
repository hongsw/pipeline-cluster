"""
implementer_agent.py — 구현팀: subtask들을 병렬로 실행
"""
from __future__ import annotations
import asyncio
import json
import time

from pipeline.claude_client import BaseClaude
from pipeline.pipeline_types import ImplResult, SingleImplResult, SubTask

MAX_PARALLEL = 5

SYSTEM = """You are an Implementer Agent (구현팀).
Your role: Execute a research subtask and produce a detailed, accurate response.
Output ONLY valid JSON in this exact format:
{
  "output": "your detailed response here",
  "status": "solved"
}
Rules:
- Be comprehensive and specific
- status must be "solved" or "failed"
- Output JSON only, no markdown fences, no extra text"""

USER_TEMPLATE = "Execute this research subtask:\n\n{description}"


class ImplementerAgent:
    def __init__(self, claude: BaseClaude):
        self._claude = claude
        self._sem = asyncio.Semaphore(MAX_PARALLEL)

    async def implement(self, subtasks: list[SubTask], session_id: str) -> ImplResult:
        t0 = time.monotonic()
        results = await asyncio.gather(*[self._run_one(t) for t in subtasks])
        return ImplResult(
            session_id=session_id,
            results=list(results),
            mode=type(self._claude).__name__.replace("Claude", "").replace("Client", "").lower(),
            duration_seconds=round(time.monotonic() - t0, 3),
        )

    async def _run_one(self, task: SubTask) -> SingleImplResult:
        async with self._sem:
            t0 = time.monotonic()
            raw = await self._claude.complete(
                system=SYSTEM,
                user=USER_TEMPLATE.format(description=task.description),
            )
            output, status = self._parse(raw, task.description)
            return SingleImplResult(
                task_id=task.task_id,
                output=output,
                status=status,
                duration_seconds=round(time.monotonic() - t0, 3),
            )

    def _parse(self, raw: str, fallback_desc: str) -> tuple[str, str]:
        try:
            text = raw.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text)
            return data.get("output", fallback_desc), data.get("status", "solved")
        except (json.JSONDecodeError, KeyError):
            return raw.strip() or fallback_desc, "solved"
