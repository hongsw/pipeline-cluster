"""검증팀 독립 워커"""
from __future__ import annotations
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from aiohttp import web
from pipeline.claude_client import build_pipeline_client
from pipeline.teams.validator_agent import ValidatorAgent
from pipeline.worker_base import WorkerBase


class ValidatorWorker(WorkerBase):
    def __init__(self):
        super().__init__(team="validator")
        self._agent = ValidatorAgent(build_pipeline_client())

    def build_routes(self, router):
        router.add_post("/validate", self._handle_validate)

    async def _handle_validate(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400, text='{"error":"Invalid JSON"}',
                                content_type="application/json")

        goal = body.get("goal", "")
        results = body.get("results", [])
        session_id = body.get("session_id", f"sess-{int(time.time())}")
        if not results:
            return web.Response(status=422, text='{"error":"results required"}',
                                content_type="application/json")

        from dataclasses import asdict
        result = await self._agent.validate(goal=goal, results=results, session_id=session_id)
        d = asdict(result)
        d["team"] = "validator"
        d["worker_id"] = self.worker_id
        return web.Response(
            content_type="application/json",
            text=json.dumps(d, ensure_ascii=True),
        )


if __name__ == "__main__":
    asyncio.run(ValidatorWorker().run())
