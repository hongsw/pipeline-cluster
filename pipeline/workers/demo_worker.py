"""데모팀 독립 워커"""
from __future__ import annotations
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from aiohttp import web
from pipeline.claude_client import build_pipeline_client
from pipeline.teams.demo_agent import DemoAgent
from pipeline.worker_base import WorkerBase


class DemoWorker(WorkerBase):
    def __init__(self):
        super().__init__(team="demo")
        self._agent = DemoAgent(build_pipeline_client())

    def build_routes(self, router):
        router.add_post("/demo", self._handle_demo)

    async def _handle_demo(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400, text='{"error":"Invalid JSON"}',
                                content_type="application/json")

        goal = body.get("goal", "")
        validated_results = body.get("validated_results", [])
        session_id = body.get("session_id", f"sess-{int(time.time())}")
        if not validated_results:
            return web.Response(status=422, text='{"error":"validated_results required"}',
                                content_type="application/json")

        from dataclasses import asdict
        result = await self._agent.demo(goal=goal, validated_results=validated_results, session_id=session_id)
        d = asdict(result)
        d["team"] = "demo"
        d["worker_id"] = self.worker_id
        return web.Response(
            content_type="application/json",
            text=json.dumps(d, ensure_ascii=True),
        )


if __name__ == "__main__":
    asyncio.run(DemoWorker().run())
