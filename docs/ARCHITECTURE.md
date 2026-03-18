# 시스템 아키텍처 상세 설계

## 1. 전체 구성도

### 단일 서버 모드

```
┌─────────────────────────────────────────────────────────────┐
│  Elixir 오케스트레이터                                      │
│  PipelineRunner → TaskRouter (폴백) → PythonClient          │
└──────────────────────────┬──────────────────────────────────┘
                 HTTP (localhost:4002)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Python Pipeline Server (pipeline_server.py)                │
│  aiohttp + 5개 팀 에이전트                                   │
│  POST /plan /implement /validate /demo /analyze             │
└─────────────────────────────────────────────────────────────┘
```

### 분산 워커 모드

```
┌─────────────────────────────────────────────────────────────┐
│  Elixir 오케스트레이터                                      │
│                                                             │
│  WorkerRegistry (GenServer)  ◄──────────────────────────┐  │
│    workers: %{team => [worker_map, ...]}                 │  │
│    round_robin: %{team => index}                         │  │
│                                                          │  │
│  RegistrationServer (:gen_tcp :4001)                     │  │
│    /register ─────────────────────────────────────────►  │  │
│    /heartbeat ─────────────────────────────────────────► │  │
│    /workers ───────────────────────────────────────────► │  │
│                                                             │
│  TaskRouter                                                 │
│    route(team, path, payload)                               │
│      → WorkerRegistry.get_worker(team)  [round-robin]       │
│      → PythonClient.post_to(url, path, payload)             │
│      → fallback: PythonClient.post(path, payload)           │
│                                                             │
│  PipelineRunner                                             │
│    run(goal)                                                │
│      → check_server() [워커 또는 단일서버 확인]              │
│      → stage_plan()                                         │
│      → stage_implement_with_retry()                         │
│      → stage_validate()                                     │
│      → stage_demo()                                         │
│      → stage_analyze()                                      │
└───────┬───────┬──────────┬────────┬────────────────────────┘
        │       │          │        │
   HTTP │  HTTP │     HTTP │   HTTP │  (per team)
        ▼       ▼          ▼        ▼
  ┌──────┐ ┌────────┐ ┌──────┐ ┌──────┐
  │Planner│ │Implem. │ │Valid.│ │ Demo │  ...
  │:5001 │ │ :5002  │ │:5003 │ │:5004 │
  └──────┘ └────────┘ └──────┘ └──────┘
  각 워커 = Python aiohttp + Agent + WorkerBase
```

## 2. 컴포넌트 상세

### WorkerRegistry (GenServer)

**상태 구조:**
```elixir
%{
  workers: %{
    "planner" => [
      %{
        worker_id: "worker-planner-a1b2c3",
        url: "http://192.168.1.10:5001",
        device_name: "MacBook-Martin",
        healthy: true,
        last_seen: ~U[2026-01-01 00:00:00Z]
      }
    ],
    ...
  },
  round_robin: %{"planner" => 3, "implementer" => 1, ...}
}
```

**라운드로빈 알고리즘:**
```
healthy_workers = workers[team].filter(healthy)
index = round_robin[team] % length(healthy_workers)
worker = healthy_workers[index]
round_robin[team] += 1
```

**헬스체크 TTL:**
- 주기: 30초 (`Process.send_after`)
- TTL: 90초 (`@worker_ttl_seconds`)
- 만료 시: `worker.healthy = false`

### WorkerBase (Python)

**등록 프로세스:**
```python
# 시작 시 1회 실행 (동기, 재시도)
for attempt in range(1, 6):
    POST /register {worker_id, team, host, port, device_name}
    if success: break
    sleep(3)

# 이후 30초마다
POST /heartbeat {worker_id}
```

**호스트 자동 감지:**
```python
# WORKER_HOST 환경변수 없을 때
with socket.socket(AF_INET, SOCK_DGRAM) as s:
    s.connect(("8.8.8.8", 80))
    return s.getsockname()[0]  # 실제 아웃바운드 IP
```

### MockClaudeClient

Mock 응답은 system 프롬프트의 팀 키워드로 판별:

| system 프롬프트 포함 | 반환 메서드 |
|---------------------|-----------|
| `"planner agent"` or `"기획팀"` | `_mock_plan()` |
| `"implementer agent"` or `"구현팀"` | `_mock_implement()` |
| `"validator agent"` or `"검증팀"` | `_mock_validate()` |
| `"demo agent"` or `"데모팀"` | `_mock_demo()` |
| 나머지 | `{"result": "Mock response"}` |

### RegistrationServer (:gen_tcp)

**최소 HTTP 파서:**
```
raw_data
  │ String.split("\r\n")
  ├─ 첫 줄: "METHOD /path HTTP/1.1"
  └─ 빈 줄 이후: body (JSON)
```

외부 라이브러리 없이 OTP `:gen_tcp`만 사용. `/register`, `/heartbeat`, `/workers` 3개 엔드포인트만 처리.

## 3. 파이프라인 실행 흐름

```
PipelineRunner.run("목표")
│
├─ [0] check_server()
│       TaskRouter.all_teams_ready?()
│       ├─ 분산 모드: 5개 팀 워커 존재 확인 → :ok
│       └─ 폴백: PythonClient.health_check() → /health @ 4002
│
├─ [1] stage_plan(goal, session_id)
│       TaskRouter.route("planner", "/plan", %{session_id, goal})
│       ↓ (성공)
│       PlanResult {subtasks: [{task_id, description, priority}...]}
│
├─ [2] stage_implement_with_retry(subtasks, session_id, attempt=0)
│       TaskRouter.route("implementer", "/implement", %{session_id, subtasks})
│       ↓ (성공)
│       ImplResult {results: [{task_id, output, status}...]}
│       ↓ (실패, attempt < max_retries)
│       재귀 호출 (attempt + 1)
│
├─ [3] stage_validate(goal, subtasks, results, session_id)
│       desc_map = subtasks를 task_id 기준으로 매핑
│       enriched_results = results + description 주입
│       TaskRouter.route("validator", "/validate", ...)
│       ↓
│       ValidResult {validations, overall_quality_score, retry_tasks}
│
├─ [4] stage_demo(goal, validated_results, session_id)
│       validated_results = impl.results ∪ valid.validations (task_id 기준 병합)
│       TaskRouter.route("demo", "/demo", ...)
│       ↓
│       DemoResult {summary, highlights, demo_output}
│
├─ [5] stage_analyze(trace, session_id)
│       trace = {goal, plan: {count, duration}, impl: {count, solved, duration}, ...}
│       TaskRouter.route("analyzer", "/analyze", {pipeline_trace: trace})
│       ↓
│       AnalysisResult {metrics, team_performance, bottlenecks, recommendations}
│
└─ ResultPrinter.print_final_banner(session_id)
   → {:ok, %{session_id, plan, implement, validate, demo, analysis}}
```

## 4. 분산 배포 토폴로지

### 최소 분산 (2대)

```
디바이스 A (오케스트레이터)
  Elixir: WorkerRegistry + RegistrationServer + PipelineRunner

디바이스 B (워커 서버)
  Python: planner + implementer + validator + demo + analyzer (5001~5005)
```

### 권장 분산 (3~6대)

```
디바이스 A: Elixir 오케스트레이터
디바이스 B: planner + implementer (기획 + 실행)
디바이스 C: validator + demo (검증 + 보고서)
디바이스 D: analyzer (분석, GPU 가속 가능)
```

### 고가용성 (같은 팀 워커 복수)

```
디바이스 B-1: implementer (5002)
디바이스 B-2: implementer (5002)  ← 라운드로빈으로 부하분산
디바이스 B-3: implementer (5002)
```

`WorkerRegistry` 라운드로빈이 자동으로 부하를 분산한다.

## 5. 폴백 전략

```
정상 흐름:
  TaskRouter.route(team, ...)
    → WorkerRegistry.get_worker(team) → {:ok, worker}
    → PythonClient.post_to(worker.url, ...)

워커 없음:
  WorkerRegistry.get_worker(team) → {:error, :no_workers}
    → PythonClient.post(path, ...) [단일 서버 localhost:4002]

단일 서버도 없음:
  {:error, "no_workers_available"} 반환
  사용자에게 시작 방법 안내
```

## 6. 의존성 정책

### Elixir (최소 의존성)

| 패키지 | 용도 | 이유 |
|--------|------|------|
| `jason` | JSON 인코딩/디코딩 | 유일한 외부 의존성 |
| `:inets` | HTTP 클라이언트 | OTP 내장 |
| `:ssl` | HTTPS 지원 | OTP 내장 |
| `:gen_tcp` | 등록 서버 | OTP 내장 |

### Python

| 패키지 | 용도 |
|--------|------|
| `aiohttp` | 비동기 HTTP 서버 |
| `anthropic` | Claude API (선택) |

## 7. 테스트 전략

### 단위 테스트 (Elixir)

```bash
cd elixir_pipeline && mix test
```

- `WorkerRegistry` 라운드로빈 로직
- `build_validated_results` 병합 로직

### 가설 검증 (Python)

```bash
python validate_h1_serialization.py   # JSON 직렬화
python validate_h2_worker_server.py   # HTTP 서버 (포트 4001에서 실행)
elixir validate_h3_elixir_http.exs   # Elixir HTTP (서버 실행 중 필요)
```

### 통합 테스트

```bash
cd elixir_pipeline
mix pipeline.demo "통합 테스트 목표"
```
