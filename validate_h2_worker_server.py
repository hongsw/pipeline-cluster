"""
H2 검증: aiohttp 워커 HTTP 서버 + mock 에이전트
실행: python validate_h2_worker_server.py
테스트: curl -X POST http://localhost:4001/run-task \
          -H "Content-Type: application/json" \
          -d '{"task_id":"t1","query":"test","session_id":"s1","assigned_agent_id":"a1"}'
성공 기준: {"is_solved": true} 포함된 200 응답
"""
import asyncio
import json
from dataclasses import asdict
from aiohttp import web
from agent_types import ResearchTask, TaskStatus

PORT = 4001


def serialize_task(task: ResearchTask) -> dict:
    d = asdict(task)
    d["status"] = task.status.value
    return d


def deserialize_task(d: dict) -> ResearchTask:
    d = dict(d)
    d["status"] = TaskStatus(d.get("status", "pending"))
    d.setdefault("depth", 0)
    d.setdefault("parent_task_id", None)
    d.setdefault("result", None)
    d.setdefault("reflection_notes", "")
    d.setdefault("iterations", 0)
    d.setdefault("created_at", "")
    d.setdefault("updated_at", "")
    return ResearchTask(**d)


async def mock_agent_run(task: ResearchTask) -> dict:
    """실제 API 없이 즉시 성공 응답을 반환하는 mock 에이전트."""
    await asyncio.sleep(0.05)  # 네트워크 지연 시뮬레이션
    return {
        "agent_id": task.assigned_agent_id,
        "task_id": task.task_id,
        "raw_response": f"Mock answer for: {task.query}",
        "is_solved": True,
        "is_blocked": False,
        "stop_reason": "end_turn",
        "duration_seconds": 0.05,
    }


async def handle_run_task(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception as e:
        return web.Response(status=400, text=f"Invalid JSON: {e}")

    try:
        task = deserialize_task(body)
    except Exception as e:
        return web.Response(status=422, text=f"Task deserialization failed: {e}")

    print(f"[H2] Received task: {task.task_id} — {task.query!r}")
    result = await mock_agent_run(task)
    print(f"[H2] Result: {result}")

    return web.Response(
        status=200,
        content_type="application/json",
        text=json.dumps(result),
    )


async def handle_ping(request: web.Request) -> web.Response:
    return web.Response(
        content_type="application/json",
        text=json.dumps({"pong": True}),
    )


async def main():
    app = web.Application()
    app.router.add_post("/run-task", handle_run_task)
    app.router.add_get("/ping", handle_ping)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "localhost", PORT)
    await site.start()

    print(f"[H2] Worker server running on http://localhost:{PORT}")
    print(f"[H2] Test with:")
    print(f'  curl -X POST http://localhost:{PORT}/run-task \\')
    print(f'    -H "Content-Type: application/json" \\')
    print(f"    -d '{{\"task_id\":\"t1\",\"query\":\"test\",\"session_id\":\"s1\",\"assigned_agent_id\":\"a1\"}}'")
    print(f"[H2] Ctrl+C to stop\n")

    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\n[H2] Shutting down.")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
