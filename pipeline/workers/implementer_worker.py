"""구현팀 독립 워커 - subtasks 병렬 실행"""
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
from pipeline.teams.implementer_agent import ImplementerAgent
from pipeline.worker_base import WorkerBase


class ImplementerWorker(WorkerBase):
    def __init__(self):
        super().__init__(team="implementer")
        self._agent = ImplementerAgent(build_pipeline_client())

    def build_routes(self, router):
        router.add_post("/implement", self._handle_implement)

    async def _handle_implement(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400, text='{"error":"Invalid JSON"}',
                                content_type="application/json")

        raw_tasks = body.get("subtasks", [])
        session_id = body.get("session_id", f"sess-{int(time.time())}")
        if not raw_tasks:
            return web.Response(status=422, text='{"error":"subtasks required"}',
                                content_type="application/json")

        subtasks = [
            SubTask(
                task_id=t.get("task_id", f"t-{i+1:03d}"),
                description=t.get("description", ""),
                priority=int(t.get("priority", 2)),
            )
            for i, t in enumerate(raw_tasks)
        ]

        from dataclasses import asdict
        result = await self._agent.implement(subtasks=subtasks, session_id=session_id)
        d = asdict(result)
        d["team"] = "implementer"
        d["worker_id"] = self.worker_id
        return web.Response(
            content_type="application/json",
            text=json.dumps(d, ensure_ascii=True),
        )


if __name__ == "__main__":
    asyncio.run(ImplementerWorker().run())
