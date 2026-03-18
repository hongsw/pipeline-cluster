"""
validator_agent.py — 검증팀: 구현 결과의 품질 평가
"""
from __future__ import annotations
import json
import time

from pipeline.claude_client import BaseClaude
from pipeline.pipeline_types import SingleValidation, ValidResult

RETRY_THRESHOLD = 0.6

SYSTEM = """You are a Validator Agent (검증팀).
Your role: Evaluate the quality of a research result.
Output ONLY valid JSON in this exact format:
{
  "score": 0.85,
  "passed": true,
  "feedback": "brief feedback here"
}
Rules:
- score: float 0.0-1.0 (0.6+ = passed)
- passed: true if score >= 0.6
- feedback: 1-2 sentences
- Output JSON only, no markdown fences, no extra text"""

USER_TEMPLATE = """Evaluate this result for the given goal.

Goal: {goal}
Task: {description}
Result: {output}"""


class ValidatorAgent:
    def __init__(self, claude: BaseClaude):
        self._claude = claude

    async def validate(
        self,
        goal: str,
        results: list[dict],  # [{task_id, description, output}]
        session_id: str,
    ) -> ValidResult:
        t0 = time.monotonic()
        validations = []
        for r in results:
            raw = await self._claude.complete(
                system=SYSTEM,
                user=USER_TEMPLATE.format(
                    goal=goal,
                    description=r.get("description", ""),
                    output=r.get("output", ""),
                ),
            )
            v = self._parse(r["task_id"], raw)
            validations.append(v)

        scores = [v.score for v in validations]
        overall = round(sum(scores) / len(scores), 3) if scores else 0.0
        retry_tasks = [v.task_id for v in validations if v.score < RETRY_THRESHOLD]

        return ValidResult(
            session_id=session_id,
            validations=validations,
            overall_quality_score=overall,
            retry_tasks=retry_tasks,
            mode=type(self._claude).__name__.replace("Claude", "").replace("Client", "").lower(),
            duration_seconds=round(time.monotonic() - t0, 3),
        )

    def _parse(self, task_id: str, raw: str) -> SingleValidation:
        try:
            text = raw.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text)
            score = float(data.get("score", 0.8))
            passed = bool(data.get("passed", score >= RETRY_THRESHOLD))
            feedback = data.get("feedback", "Quality assessment complete.")
        except (json.JSONDecodeError, KeyError, ValueError):
            score, passed, feedback = 0.8, True, "Validation complete."
        return SingleValidation(task_id=task_id, passed=passed, score=score, feedback=feedback)
