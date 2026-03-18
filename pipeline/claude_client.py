"""
claude_client.py — Mock / Real Claude 클라이언트 추상화
ANTHROPIC_API_KEY 없으면 Mock, 있으면 Real 자동 전환
"""
from __future__ import annotations
import asyncio
import json
import os
import time
from abc import ABC, abstractmethod


class BaseClaude(ABC):
    @abstractmethod
    async def complete(self, system: str, user: str) -> str:
        ...


class MockClaudeClient(BaseClaude):
    """
    API 키 없이 동작하는 Mock 클라이언트.
    system 프롬프트의 키워드로 팀을 판별하여 적절한 JSON을 반환.
    """

    async def complete(self, system: str, user: str) -> str:
        await asyncio.sleep(0.05)  # 실제 API 지연 시뮬레이션
        system_lower = system.lower()

        if "planner agent" in system_lower or "기획팀" in system_lower:
            return self._mock_plan(user)
        elif "implementer agent" in system_lower or "구현팀" in system_lower:
            return self._mock_implement(user)
        elif "validator agent" in system_lower or "검증팀" in system_lower:
            return self._mock_validate(user)
        elif "demo agent" in system_lower or "데모팀" in system_lower:
            return self._mock_demo(user)
        else:
            return json.dumps({"result": f"Mock response for: {user[:50]}"})

    def _mock_plan(self, user: str) -> str:
        goal = user[:80] if len(user) > 80 else user
        return json.dumps({
            "subtasks": [
                {"task_id": "t-001", "description": f"[{goal}] 핵심 개념 정의 및 배경 조사", "priority": 1},
                {"task_id": "t-002", "description": f"[{goal}] 주요 구성 요소 분석", "priority": 2},
                {"task_id": "t-003", "description": f"[{goal}] 실제 적용 사례 및 결론 도출", "priority": 3},
            ]
        })

    def _mock_implement(self, user: str) -> str:
        desc = user[:60] if len(user) > 60 else user
        return json.dumps({
            "output": (
                f"## 분석 결과\n\n"
                f"**주제**: {desc}\n\n"
                f"이 주제에 대한 상세 분석입니다.\n"
                f"- 핵심 포인트 1: 기본 원리와 동작 방식\n"
                f"- 핵심 포인트 2: 실용적 응용 방법\n"
                f"- 핵심 포인트 3: 주의사항 및 모범 사례\n\n"
                f"결론: 이 주제는 실무에서 중요한 역할을 합니다."
            ),
            "status": "solved"
        })

    def _mock_validate(self, user: str) -> str:
        return json.dumps({
            "score": 0.88,
            "passed": True,
            "feedback": "핵심 개념을 정확히 다루었으며, 구체적인 예시가 포함되어 있습니다."
        })

    def _mock_demo(self, user: str) -> str:
        return json.dumps({
            "summary": "파이프라인이 목표를 성공적으로 달성했습니다.",
            "highlights": [
                "핵심 개념의 명확한 정의와 배경 제공",
                "구성 요소별 체계적 분석 완료",
                "실제 적용 가능한 인사이트 도출"
            ],
            "demo_output": (
                "=== 최종 파이프라인 결과 보고서 ===\n\n"
                "이번 분석을 통해 목표한 내용을 체계적으로 정리했습니다.\n"
                "각 에이전트팀이 협력하여 고품질의 결과를 생성했습니다.\n\n"
                "✅ 기획팀: 목표를 3개의 명확한 서브태스크로 분해\n"
                "✅ 구현팀: 병렬 실행으로 효율적인 분석 완료\n"
                "✅ 검증팀: 품질 점수 0.88/1.0 달성\n"
                "✅ 데모팀: 핵심 인사이트 3가지 추출\n"
            )
        })


class RealClaudeClient(BaseClaude):
    """실제 Claude API를 호출하는 클라이언트."""

    def __init__(self):
        try:
            import anthropic
            self._client = anthropic.AsyncAnthropic(
                api_key=os.environ["ANTHROPIC_API_KEY"]
            )
        except ImportError:
            raise RuntimeError("anthropic 패키지가 필요합니다: pip install anthropic")

    async def complete(self, system: str, user: str) -> str:
        response = await self._client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return response.content[0].text


def build_pipeline_client() -> BaseClaude:
    """환경변수 기반으로 적절한 클라이언트 자동 선택."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return RealClaudeClient()
    return MockClaudeClient()
