# API Reference

Complete HTTP API reference for the distributed multi-agent pipeline system.

---

## Overview

The system exposes two layers of HTTP API:

| Layer | Host | Purpose |
|-------|------|---------|
| **Elixir Registration Server** | `REGISTRATION_PORT` (default: 4001) | Worker registration and health monitoring |
| **Python Worker Servers** | Per-worker port (5001–5005) | Agent team task execution |
| **Python Single Server** | Port 4002 | All-in-one mode (non-distributed) |

---

## Elixir Registration Server

Base URL: `http://<orchestrator-ip>:4001`

The registration server is implemented using raw `:gen_tcp` (no external HTTP library). It handles plain HTTP/1.1 requests.

---

### POST /register

Register a new worker with the orchestrator.

**Request**

```
POST /register HTTP/1.1
Content-Type: application/json

{
  "team":    "planner",
  "host":    "192.168.1.10",
  "port":    5001,
  "device":  "macbook-pro"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `team` | string | ✅ | One of: `planner`, `implementer`, `validator`, `demo`, `analyzer` |
| `host` | string | ✅ | IP address or hostname of the worker |
| `port` | integer | ✅ | Port the worker's HTTP server is listening on |
| `device` | string | ❌ | Human-readable device name for display |

**Response 200 OK**

```json
{
  "status": "registered",
  "worker_id": "planner-192.168.1.10-5001"
}
```

**Response 400 Bad Request**

```json
{
  "error": "missing fields"
}
```

**Notes**
- Workers call this endpoint on startup with 5 retries (3-second interval)
- `worker_id` format: `"{team}-{host}-{port}"`
- Registered worker has TTL of 90 seconds (refreshed by heartbeats)

---

### POST /heartbeat

Refresh the TTL of a registered worker.

**Request**

```
POST /heartbeat HTTP/1.1
Content-Type: application/json

{
  "worker_id": "planner-192.168.1.10-5001"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `worker_id` | string | ✅ | The worker ID returned from `/register` |

**Response 200 OK**

```json
{
  "status": "ok"
}
```

**Response 404 Not Found**

```json
{
  "error": "worker not found"
}
```

**Notes**
- Workers send heartbeats every 30 seconds automatically
- Workers not seen for 90 seconds are marked unhealthy

---

### GET /workers

List all registered workers and their health status.

**Request**

```
GET /workers HTTP/1.1
```

**Response 200 OK**

```json
{
  "planner": [
    {
      "worker_id": "planner-192.168.1.10-5001",
      "team": "planner",
      "host": "192.168.1.10",
      "port": 5001,
      "device": "macbook-pro",
      "healthy": true,
      "registered_at": 1710000000,
      "last_seen": 1710000030
    }
  ],
  "implementer": [...],
  "validator": [...],
  "demo": [...],
  "analyzer": [...]
}
```

**Notes**
- `healthy: true` means last heartbeat was within 90 seconds
- `registered_at` and `last_seen` are Unix timestamps (seconds)

---

## Python Worker Servers

Each worker team runs an aiohttp HTTP server. The default port assignments are:

| Team | Default Port | Environment Variable |
|------|-------------|---------------------|
| planner | 5001 | `WORKER_PORT` |
| implementer | 5002 | `WORKER_PORT` |
| validator | 5003 | `WORKER_PORT` |
| demo | 5004 | `WORKER_PORT` |
| analyzer | 5005 | `WORKER_PORT` |

Base URL: `http://<worker-ip>:<port>`

---

### GET /health

Check if the worker is running.

**Request**

```
GET /health HTTP/1.1
```

**Response 200 OK**

```json
{
  "status": "ok",
  "team": "planner",
  "device": "macbook-pro",
  "worker_id": "planner-192.168.1.10-5001"
}
```

---

### POST /plan

**Planner worker only (port 5001)**

Break down a goal into structured subtasks.

**Request**

```
POST /plan HTTP/1.1
Content-Type: application/json

{
  "session_id": "sess-1710000000",
  "goal": "분산 에이전트 협업 시스템 아키텍처"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `session_id` | string | ❌ | Session identifier; auto-generated if omitted |
| `goal` | string | ✅ | The high-level goal to plan |

**Response 200 OK**

```json
{
  "team": "planner",
  "session_id": "sess-1710000000",
  "subtasks": [
    {
      "task_id": "t-001",
      "description": "핵심 개념 정의 및 배경 조사",
      "priority": 1
    },
    {
      "task_id": "t-002",
      "description": "주요 구성 요소 분석",
      "priority": 2
    },
    {
      "task_id": "t-003",
      "description": "실제 적용 사례 및 결론 도출",
      "priority": 3
    }
  ],
  "duration_seconds": 2.3
}
```

**Response 422 Unprocessable Entity**

```json
{
  "error": "'goal' is required"
}
```

---

### POST /implement

**Implementer worker only (port 5002)**

Execute subtasks in parallel and return results.

**Request**

```
POST /implement HTTP/1.1
Content-Type: application/json

{
  "session_id": "sess-1710000000",
  "subtasks": [
    {
      "task_id": "t-001",
      "description": "핵심 개념 정의 및 배경 조사",
      "priority": 1
    }
  ]
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `session_id` | string | ❌ | Session identifier |
| `subtasks` | array | ✅ | Array of subtask objects (non-empty) |
| `subtasks[].task_id` | string | ✅ | Unique task identifier |
| `subtasks[].description` | string | ✅ | Task description for the agent |
| `subtasks[].priority` | integer | ❌ | Execution priority (1=high, default: 2) |

**Response 200 OK**

```json
{
  "team": "implementer",
  "session_id": "sess-1710000000",
  "results": [
    {
      "task_id": "t-001",
      "output": "## 분석 결과\n\n...",
      "status": "solved"
    }
  ],
  "duration_seconds": 5.1
}
```

| Field | Values | Description |
|-------|--------|-------------|
| `status` | `"solved"`, `"failed"` | Whether the task was completed |
| `output` | string | Markdown-formatted result |

**Notes**
- Tasks are executed concurrently with `asyncio.Semaphore(5)`
- Each task is a separate Claude API call (or mock response)

---

### POST /validate

**Validator worker only (port 5003)**

Evaluate the quality of implementation results.

**Request**

```
POST /validate HTTP/1.1
Content-Type: application/json

{
  "session_id": "sess-1710000000",
  "goal": "분산 에이전트 협업 시스템 아키텍처",
  "results": [
    {
      "task_id": "t-001",
      "output": "## 분석 결과\n\n...",
      "status": "solved",
      "description": "핵심 개념 정의 및 배경 조사"
    }
  ]
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `session_id` | string | ❌ | Session identifier |
| `goal` | string | ❌ | Original goal for context |
| `results` | array | ✅ | Implementation results (non-empty) |
| `results[].task_id` | string | ✅ | Task identifier to validate |
| `results[].output` | string | ✅ | Implementation output to evaluate |
| `results[].status` | string | ❌ | Implementation status |
| `results[].description` | string | ❌ | Original task description |

**Response 200 OK**

```json
{
  "team": "validator",
  "session_id": "sess-1710000000",
  "validations": [
    {
      "task_id": "t-001",
      "score": 0.88,
      "passed": true,
      "feedback": "핵심 개념을 정확히 다루었으며, 구체적인 예시가 포함되어 있습니다."
    }
  ],
  "overall_quality_score": 0.88,
  "retry_tasks": [],
  "duration_seconds": 1.8
}
```

| Field | Type | Description |
|-------|------|-------------|
| `score` | float 0.0–1.0 | Quality score per task |
| `passed` | boolean | `true` if `score >= 0.6` |
| `overall_quality_score` | float | Average score across all tasks |
| `retry_tasks` | array | Task IDs that failed validation (score < 0.6) |

---

### POST /demo

**Demo worker only (port 5004)**

Generate a human-friendly report from validated results.

**Request**

```
POST /demo HTTP/1.1
Content-Type: application/json

{
  "session_id": "sess-1710000000",
  "goal": "분산 에이전트 협업 시스템 아키텍처",
  "validated_results": [
    {
      "task_id": "t-001",
      "output": "## 분석 결과\n\n...",
      "status": "solved",
      "score": 0.88,
      "feedback": "..."
    }
  ]
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `session_id` | string | ❌ | Session identifier |
| `goal` | string | ❌ | Original goal for context |
| `validated_results` | array | ✅ | Results with validation scores (non-empty) |
| `validated_results[].score` | float | ❌ | Validation score (included for LLM context) |
| `validated_results[].feedback` | string | ❌ | Validation feedback |

**Response 200 OK**

```json
{
  "team": "demo",
  "session_id": "sess-1710000000",
  "summary": "파이프라인이 목표를 성공적으로 달성했습니다.",
  "highlights": [
    "핵심 개념의 명확한 정의와 배경 제공",
    "구성 요소별 체계적 분석 완료",
    "실제 적용 가능한 인사이트 도출"
  ],
  "demo_output": "=== 최종 파이프라인 결과 보고서 ===\n\n...",
  "duration_seconds": 2.0
}
```

---

### POST /analyze

**Analyzer worker only (port 5005)**

Analyze the pipeline execution trace and produce performance metrics.

**Request**

```
POST /analyze HTTP/1.1
Content-Type: application/json

{
  "session_id": "sess-1710000000",
  "pipeline_trace": {
    "session_id": "sess-1710000000",
    "goal": "분산 에이전트 협업 시스템 아키텍처",
    "plan": {
      "duration_seconds": 2.3,
      "subtasks_count": 3
    },
    "implement": {
      "duration_seconds": 5.1,
      "results_count": 3,
      "solved_count": 3
    },
    "validate": {
      "duration_seconds": 1.8,
      "overall_quality_score": 0.88
    },
    "demo": {
      "duration_seconds": 2.0
    }
  }
}
```

**pipeline_trace fields**

| Field | Type | Description |
|-------|------|-------------|
| `plan.duration_seconds` | float | Time taken by planner |
| `plan.subtasks_count` | integer | Number of subtasks generated |
| `implement.duration_seconds` | float | Time taken by implementer |
| `implement.results_count` | integer | Total tasks processed |
| `implement.solved_count` | integer | Tasks with `status == "solved"` |
| `validate.duration_seconds` | float | Time taken by validator |
| `validate.overall_quality_score` | float | Average validation score |
| `demo.duration_seconds` | float | Time taken by demo agent |

**Response 200 OK**

```json
{
  "team": "analyzer",
  "session_id": "sess-1710000000",
  "metrics": {
    "total_duration_seconds": 11.2,
    "success_rate": 1.0,
    "average_quality_score": 0.88,
    "stage_breakdown": {
      "plan": {"duration": 2.3, "percentage": 20.5},
      "implement": {"duration": 5.1, "percentage": 45.5},
      "validate": {"duration": 1.8, "percentage": 16.1},
      "demo": {"duration": 2.0, "percentage": 17.9}
    }
  },
  "bottleneck": "implement",
  "recommendations": [
    "구현 단계가 전체의 45.5%를 차지합니다. 병렬화 수준을 높이거나 더 많은 구현 워커를 추가하세요.",
    "전체 성공률 100.0%로 양호합니다."
  ],
  "duration_seconds": 0.01
}
```

**Notes**
- Analyzer performs **pure computation** — no LLM call is made
- `bottleneck` is the stage that took more than 40% of total time (or `null`)

---

## Python Single Server (port 4002)

The single server (`pipeline/pipeline_server.py`) exposes the same endpoints as the worker servers, but all teams are served from one process.

Base URL: `http://localhost:4002`

| Endpoint | Team |
|----------|------|
| `GET /health` | — |
| `POST /plan` | planner |
| `POST /implement` | implementer |
| `POST /validate` | validator |
| `POST /demo` | demo |
| `POST /analyze` | analyzer |

Request/response schemas are identical to the worker server endpoints above.

**Additional health response fields:**

```json
{
  "status": "ok",
  "mode": "RealClaudeClient",
  "port": 4002,
  "teams": ["planner", "implementer", "validator", "demo", "analyzer"]
}
```

| `mode` | Description |
|--------|-------------|
| `"MockClaudeClient"` | No API key, returns canned responses |
| `"RealClaudeClient"` | Using real Anthropic API |

---

## Error Responses

All endpoints return JSON error responses with HTTP status codes:

| Status | Meaning |
|--------|---------|
| 200 | Success |
| 400 | Bad request (malformed JSON, missing required fields in registration) |
| 404 | Not found (worker not found for heartbeat) |
| 422 | Unprocessable entity (missing required fields in agent endpoints) |
| 500 | Internal server error |

Error response body:

```json
{
  "error": "description of the problem"
}
```

---

## Elixir TaskRouter Routing Logic

The Elixir orchestrator uses `TaskRouter` to route requests. The routing priority is:

1. **Distributed worker** — `WorkerRegistry.get_worker(team)` returns a healthy worker → `PythonClient.post_to(worker_url, path, payload)`
2. **Single server fallback** — No distributed workers available → `PythonClient.post(path, payload)` (hits `localhost:4002`)

This means the Elixir side is transparent to the caller — `PipelineRunner` always calls `TaskRouter.route(team, path, payload)` without knowing which mode is active.

---

## cURL Examples

### Check orchestrator worker list
```bash
curl http://localhost:4001/workers | python3 -m json.tool
```

### Register a worker manually
```bash
curl -X POST http://localhost:4001/register \
  -H "Content-Type: application/json" \
  -d '{"team":"planner","host":"127.0.0.1","port":5001,"device":"test"}'
```

### Run planner
```bash
curl -X POST http://localhost:5001/plan \
  -H "Content-Type: application/json" \
  -d '{"goal":"마이크로서비스 아키텍처 설계"}'
```

### Run full pipeline via single server
```bash
# 1. Plan
curl -X POST http://localhost:4002/plan \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test-001","goal":"마이크로서비스 아키텍처 설계"}' | tee plan.json

# 2. Implement (use subtasks from plan.json)
curl -X POST http://localhost:4002/implement \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test-001","subtasks":[{"task_id":"t-001","description":"핵심 개념 정의","priority":1}]}'
```
