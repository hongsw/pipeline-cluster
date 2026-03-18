"""
demo_agent.py — 데모팀: 검증된 결과를 인간 친화적 보고서로 변환
"""
from __future__ import annotations
import json
import time

from pipeline.claude_client import BaseClaude
from pipeline.pipeline_types import DemoResult

SYSTEM = """You are a Demo Agent (데모팀).
Your role: Transform research results into a clear, human-friendly summary.
Output ONLY valid JSON in this exact format:
{
  "summary": "one paragraph summary",
  "highlights": ["key insight 1", "key insight 2", "key insight 3"],
  "demo_output": "full formatted report text"
}
Rules:
- highlights: 3-5 bullet-style strings
- demo_output: well-formatted multi-line text report
- Output JSON only, no markdown fences, no extra text"""

USER_TEMPLATE = """Create a demo summary for this research.

Goal: {goal}

Results:
{results_text}"""


class DemoAgent:
    def __init__(self, claude: BaseClaude):
        self._claude = claude

    async def demo(
        self,
        goal: str,
        validated_results: list[dict],  # [{task_id, output, score}]
        session_id: str,
    ) -> DemoResult:
        t0 = time.monotonic()
        results_text = "\n\n".join(
            f"[{r['task_id']}] (score: {r.get('score', 'N/A')})\n{r['output']}"
            for r in validated_results
        )
        raw = await self._claude.complete(
            system=SYSTEM,
            user=USER_TEMPLATE.format(goal=goal, results_text=results_text),
        )
        summary, highlights, demo_output = self._parse(raw)
        return DemoResult(
            session_id=session_id,
            summary=summary,
            highlights=highlights,
            demo_output=demo_output,
            mode=type(self._claude).__name__.replace("Claude", "").replace("Client", "").lower(),
            duration_seconds=round(time.monotonic() - t0, 3),
        )

    def _parse(self, raw: str) -> tuple[str, list[str], str]:
        try:
            text = raw.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text)
            return (
                data.get("summary", "Research completed."),
                data.get("highlights", ["Results available"]),
                data.get("demo_output", raw),
            )
        except (json.JSONDecodeError, KeyError):
            return "Research completed.", ["Results available"], raw
