"""
planner_agent.py — 기획팀: 사용자 목표를 독립적 subtask들로 분해
"""
from __future__ import annotations
import json
import time
import uuid

from pipeline.claude_client import BaseClaude
from pipeline.pipeline_types import PlanResult, SubTask

SYSTEM = """You are a Planner Agent (기획팀).
Your role: Decompose a user's research goal into 3-5 independent subtasks.
Output ONLY valid JSON in this exact format:
{
  "subtasks": [
    {"task_id": "t-001", "description": "...", "priority": 1},
    {"task_id": "t-002", "description": "...", "priority": 2}
  ]
}
Rules:
- Each subtask must be independently executable
- Descriptions must be concrete and actionable
- priority: 1=high, 2=medium, 3=low
- Output JSON only, no markdown fences, no extra text"""

USER_TEMPLATE = "Research goal: {goal}"


class PlannerAgent:
    def __init__(self, claude: BaseClaude):
        self._claude = claude

    async def plan(self, goal: str, session_id: str) -> PlanResult:
        t0 = time.monotonic()
        raw = await self._claude.complete(
            system=SYSTEM,
            user=USER_TEMPLATE.format(goal=goal),
        )
        subtasks = self._parse_subtasks(raw, goal)
        return PlanResult(
            session_id=session_id,
            goal=goal,
            subtasks=subtasks,
            mode=type(self._claude).__name__.replace("Claude", "").replace("Client", "").lower(),
            duration_seconds=round(time.monotonic() - t0, 3),
        )

    def _parse_subtasks(self, raw: str, goal: str) -> list[SubTask]:
        try:
            # JSON 블록 추출 시도
            text = raw.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text)
            return [
                SubTask(
                    task_id=t.get("task_id", f"t-{i+1:03d}"),
                    description=t.get("description", "Unknown task"),
                    priority=int(t.get("priority", 2)),
                )
                for i, t in enumerate(data.get("subtasks", []))
            ]
        except (json.JSONDecodeError, KeyError, TypeError):
            # 폴백: 단일 태스크
            return [SubTask(task_id="t-001", description=goal, priority=1)]
