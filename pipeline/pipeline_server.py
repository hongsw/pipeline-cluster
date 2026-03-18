"""
pipeline_server.py — 멀티에이전트 파이프라인 HTTP 서버 (port 4002)

엔드포인트:
  GET  /health       — 서버 상태 확인
  POST /plan         — 기획팀: 목표 → subtasks
  POST /implement    — 구현팀: subtasks → 병렬 실행 결과
  POST /validate     — 검증팀: 결과 품질 평가
  POST /demo         — 데모팀: 결과 → 인간 친화적 보고서
  POST /analyze      — 효과팀: 파이프라인 성과 분석
"""
from __future__ import annotations
import asyncio
import json
import time
from dataclasses import asdict

from aiohttp import web

from pipeline.claude_client import build_pipeline_client
from pipeline.pipeline_types import PipelineTrace, SubTask
from pipeline.teams.planner_agent import PlannerAgent
from pipeline.teams.implementer_agent import ImplementerAgent
from pipeline.teams.validator_agent import ValidatorAgent
from pipeline.teams.demo_agent import DemoAgent
from pipeline.teams.analyzer_agent import AnalyzerAgent

PORT = 4002


def _json_response(data: dict, status: int = 200) -> web.Response:
    return web.Response(
        status=status,
        content_type="application/json",
        text=json.dumps(data, ensure_ascii=True, default=str),
    )


def _err(msg: str, status: int = 422) -> web.Response:
    return _json_response({"error": msg}, status)


async def handle_health(request: web.Request) -> web.Response:
    claude = request.app["claude"]
    return _json_response({
        "status": "ok",
        "mode": type(claude).__name__,
        "port": PORT,
        "teams": ["planner", "implementer", "validator", "demo", "analyzer"],
    })


async def handle_plan(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _err("Invalid JSON body")
    goal = body.get("goal", "").strip()
    session_id = body.get("session_id", f"sess-{int(time.time())}")
    if not goal:
        return _err("'goal' is required")

    agent = PlannerAgent(request.app["claude"])
    result = await agent.plan(goal=goal, session_id=session_id)

    d = asdict(result)
    d["team"] = "planner"
    return _json_response(d)


async def handle_implement(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _err("Invalid JSON body")
    raw_tasks = body.get("subtasks", [])
    session_id = body.get("session_id", f"sess-{int(time.time())}")
    if not raw_tasks:
        return _err("'subtasks' is required and must be non-empty")

    subtasks = [
        SubTask(
            task_id=t.get("task_id", f"t-{i+1:03d}"),
            description=t.get("description", ""),
            priority=int(t.get("priority", 2)),
        )
        for i, t in enumerate(raw_tasks)
    ]
    agent = ImplementerAgent(request.app["claude"])
    result = await agent.implement(subtasks=subtasks, session_id=session_id)

    d = asdict(result)
    d["team"] = "implementer"
    return _json_response(d)


async def handle_validate(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _err("Invalid JSON body")
    goal = body.get("goal", "")
    results = body.get("results", [])
    session_id = body.get("session_id", f"sess-{int(time.time())}")
    if not results:
        return _err("'results' is required and must be non-empty")

    agent = ValidatorAgent(request.app["claude"])
    result = await agent.validate(goal=goal, results=results, session_id=session_id)

    d = asdict(result)
    d["team"] = "validator"
    return _json_response(d)


async def handle_demo(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _err("Invalid JSON body")
    goal = body.get("goal", "")
    validated_results = body.get("validated_results", [])
    session_id = body.get("session_id", f"sess-{int(time.time())}")
    if not validated_results:
        return _err("'validated_results' is required and must be non-empty")

    agent = DemoAgent(request.app["claude"])
    result = await agent.demo(goal=goal, validated_results=validated_results, session_id=session_id)

    d = asdict(result)
    d["team"] = "demo"
    return _json_response(d)


async def handle_analyze(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _err("Invalid JSON body")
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
    agent = AnalyzerAgent()
    result = await agent.analyze(trace=trace, session_id=session_id)

    d = asdict(result)
    d["team"] = "analyzer"
    return _json_response(d)


async def main():
    claude = build_pipeline_client()
    mode = type(claude).__name__

    app = web.Application()
    app["claude"] = claude
    app.router.add_get("/health", handle_health)
    app.router.add_post("/plan", handle_plan)
    app.router.add_post("/implement", handle_implement)
    app.router.add_post("/validate", handle_validate)
    app.router.add_post("/demo", handle_demo)
    app.router.add_post("/analyze", handle_analyze)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "localhost", PORT)
    await site.start()

    print(f"🚀 Pipeline Server ({mode}) running on http://localhost:{PORT}")
    print(f"   Teams: planner | implementer | validator | demo | analyzer")
    print(f"   Ctrl+C to stop\n")

    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\n[pipeline_server] Shutting down.")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
