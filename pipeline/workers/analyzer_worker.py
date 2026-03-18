"""효과팀 독립 워커"""
from __future__ import annotations
import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from aiohttp import web
from pipeline.pipeline_types import PipelineTrace
from pipeline.teams.analyzer_agent import AnalyzerAgent
from pipeline.worker_base import WorkerBase


class AnalyzerWorker(WorkerBase):
    def __init__(self):
        super().__init__(team="analyzer")
        self._agent = AnalyzerAgent()

    def build_routes(self, router):
        router.add_post("/analyze", self._handle_analyze)

    async def _handle_analyze(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400, text='{"error":"Invalid JSON"}',
                                content_type="application/json")

        session_id = body.get("session_id", f"sess-{int(time.time())}")
        pt_raw = body.get("pipeline_trace", {})
        trace = PipelineTrace(
            session_id=session_id,
            goal=pt_raw.get("goal", ""),
            plan=pt_raw.get("plan"),
            implement=pt_raw.get("implement"),
            validate=pt_raw.get("validate"),
            demo=pt_raw.get("demo"),
        )

        from dataclasses import asdict
        result = await self._agent.analyze(trace=trace, session_id=session_id)
        d = asdict(result)
        d["team"] = "analyzer"
        d["worker_id"] = self.worker_id
        return web.Response(
            content_type="application/json",
            text=json.dumps(d, ensure_ascii=True),
        )


if __name__ == "__main__":
    asyncio.run(AnalyzerWorker().run())
