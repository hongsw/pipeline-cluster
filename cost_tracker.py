"""
cost_tracker.py — 토큰 사용량 및 비용 추적
asyncio.Lock으로 동시 업데이트 안전 처리
"""
from __future__ import annotations
import asyncio
import logging
from typing import TYPE_CHECKING

import config
from agent_types import TokenUsage

if TYPE_CHECKING:
    import anthropic

logger = logging.getLogger(__name__)


class CostTracker:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._session_total = TokenUsage()
        self._per_agent: dict[str, TokenUsage] = {}

    async def record(
        self,
        agent_id: str,
        usage: "anthropic.types.Usage",
        model: str,
    ) -> TokenUsage:
        """SDK Usage 객체를 받아 내부 집계에 추가 후 이번 호출 TokenUsage 반환"""
        inp  = getattr(usage, "input_tokens", 0) or 0
        out  = getattr(usage, "output_tokens", 0) or 0
        cr   = getattr(usage, "cache_read_input_tokens", 0) or 0
        cc   = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cost = self._compute_cost(inp, out, cr, cc, model)

        call_usage = TokenUsage(
            input_tokens=inp,
            output_tokens=out,
            cache_read_input_tokens=cr,
            cache_creation_input_tokens=cc,
            total_tokens=inp + out,
            estimated_cost_usd=cost,
        )

        async with self._lock:
            prev = self._per_agent.get(agent_id, TokenUsage())
            self._per_agent[agent_id] = prev + call_usage
            self._session_total = self._session_total + call_usage

        logger.debug(
            "[%s] 토큰 inp=%d out=%d cost=$%.4f",
            agent_id, inp, out, cost
        )
        return call_usage

    async def get_session_total(self) -> TokenUsage:
        async with self._lock:
            return self._session_total

    async def get_agent_total(self, agent_id: str) -> TokenUsage:
        async with self._lock:
            return self._per_agent.get(agent_id, TokenUsage())

    async def get_cost_report(self) -> dict:
        async with self._lock:
            return {
                "session_total": {
                    "input_tokens": self._session_total.input_tokens,
                    "output_tokens": self._session_total.output_tokens,
                    "total_tokens": self._session_total.total_tokens,
                    "estimated_cost_usd": round(self._session_total.estimated_cost_usd, 4),
                },
                "per_agent": {
                    aid: {
                        "total_tokens": u.total_tokens,
                        "estimated_cost_usd": round(u.estimated_cost_usd, 4),
                    }
                    for aid, u in self._per_agent.items()
                },
            }

    def format_summary(self) -> str:
        t = self._session_total
        lines = [
            "─" * 45,
            "💰 비용 요약",
            f"  입력 토큰  : {t.input_tokens:,}",
            f"  출력 토큰  : {t.output_tokens:,}",
            f"  전체 토큰  : {t.total_tokens:,}",
            f"  추정 비용  : ${t.estimated_cost_usd:.4f}",
            "─" * 45,
        ]
        return "\n".join(lines)

    def _compute_cost(
        self, inp: int, out: int, cr: int, cc: int, model: str
    ) -> float:
        prices = config.PRICING_TABLE.get(model, config.PRICING_TABLE["claude-sonnet-4-6"])
        cost = (
            (inp / 1_000_000) * prices["input"]
            + (out / 1_000_000) * prices["output"]
            + (cr  / 1_000_000) * prices.get("cache_read", 0)
            + (cc  / 1_000_000) * prices.get("cache_creation", 0)
        )
        return cost
