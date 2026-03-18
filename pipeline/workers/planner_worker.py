"""기획팀 독립 워커 - 목표를 서브태스크로 분해"""
from __future__ import annotations
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from aiohttp import web
from pipeline.claude_client import build_pipeline_client
from pipeline.pipeline_types import SubTask
from pipeline.teams.planner_agent import PlannerAgent
from pipeline.worker_base import WorkerBase


class PlannerWorker(WorkerBase):
    def __init__(self):
        super().__init__(team="planner")
        self._agent = PlannerAgent(build_pipeline_client())

    def build_routes(self, router):
        router.add_post("/plan", self._handle_plan)

    async def _handle_plan(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400, text='{"error":"Invalid JSON"}',
                                content_type="application/json")

        goal = body.get("goal", "").strip()
        session_id = body.get("session_id", f"sess-{int(time.time())}")
        if not goal:
            return web.Response(status=422, text='{"error":"goal required"}',
                                content_type="application/json")

        from dataclasses import asdict
        result = await self._agent.plan(goal=goal, session_id=session_id)
        d = asdict(result)
        d["team"] = "planner"
        d["worker_id"] = self.worker_id
        return web.Response(
            content_type="application/json",
            text=json.dumps(d, ensure_ascii=True),
        )


if __name__ == "__main__":
    asyncio.run(PlannerWorker().run())
