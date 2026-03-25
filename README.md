# 분산 멀티에이전트 파이프라인 시스템
## Distributed Multi-Agent Pipeline System (Python + Elixir)

Claude API를 활용한 5개 에이전트팀의 협업 파이프라인.
Elixir 오케스트레이터가 Python 워커들을 분산 환경에서 조율한다.

---

## 목차
1. [개요](#개요)
2. [아키텍처](#아키텍처)
3. [빠른 시작](#빠른-시작)
4. [실행 모드](#실행-모드)
5. [에이전트팀 구성](#에이전트팀-구성)
6. [분산 배포](#분산-배포)
7. [API 레퍼런스](#api-레퍼런스)
8. [환경변수](#환경변수)
9. [디렉토리 구조](#디렉토리-구조)
10. [가설 검증 기록](#가설-검증-기록)

---

## 개요

이 프로젝트는 **Claude AI API**를 기반으로 한 분산 멀티에이전트 파이프라인이다.

사용자가 목표(goal)를 입력하면:

1. **기획팀 (Planner)** — 목표를 독립적인 서브태스크로 분해
2. **구현팀 (Implementer)** — 서브태스크를 병렬로 실행
3. **검증팀 (Validator)** — 결과 품질을 평가 (0.0~1.0 점수)
4. **데모팀 (Demo)** — 결과를 인간 친화적 보고서로 변환
5. **효과팀 (Analyzer)** — 파이프라인 성과를 수치로 분석

**특징:**
- `ANTHROPIC_API_KEY` 없어도 Mock 모드로 즉시 실행 가능
- 단일 서버 모드 / 분산 워커 모드 자동 전환
- Elixir `WorkerRegistry`가 Python 워커의 자동 등록 및 헬스체크 관리
- Docker Compose로 로컬 분산 시뮬레이션 가능

---

## 아키텍처

```
사용자 입력 (goal)
     │
     ▼
┌─────────────────────────────────────────────────────────┐
│              Elixir 오케스트레이터                      │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │WorkerRegistry│  │TaskRouter    │  │PipelineRunner │  │
│  │  (GenServer) │  │(round-robin) │  │(5-stage flow) │  │
│  └─────────────┘  └──────────────┘  └───────────────┘  │
│  ┌─────────────────────────────────────────────────┐    │
│  │RegistrationServer (:gen_tcp, port 4001)          │    │
│  │  POST /register  POST /heartbeat  GET /workers  │    │
│  └─────────────────────────────────────────────────┘    │
└────────────────────────┬────────────────────────────────┘
                HTTP (TaskRouter)
       ┌────────┬─────────┼─────────┬────────┐
       ▼        ▼         ▼         ▼        ▼
  [Planner] [Implementer] [Validator] [Demo] [Analyzer]
  port:5001   port:5002   port:5003  port:5004 port:5005
  Python aiohttp 워커 — 각 디바이스에 독립 배포 가능
```

### 단일 서버 모드 (개발/테스트)

```
Elixir PipelineRunner
     │ HTTP (port 4002)
     ▼
Python Pipeline Server (pipeline_server.py)
  └─ 5개 팀 에이전트 모두 단일 프로세스에서 처리
```

---

## 빠른 시작

### 요구사항

- Python 3.11+
- Elixir 1.15+ (OTP 26+)
- pip packages: `aiohttp`, `anthropic` (선택)

### 설치

```bash
git clone <repo>
cd study_claude_sdk
pip install -r requirements.txt
cd elixir_pipeline && mix deps.get && cd ..
```

### 1분 실행 (단일 서버 모드)

```bash
# 터미널 1: Python 서버 시작
cd study_claude_sdk
python -m pipeline.pipeline_server

# 터미널 2: Elixir 파이프라인 실행
cd elixir_pipeline
mix run -e 'ElixirPipeline.run("Python asyncio 핵심 개념 정리")'
```

### 분산 데모 (자동)

```bash
cd elixir_pipeline
mix pipeline.demo "분산 에이전트 협업 시스템 아키텍처"
```

> `mix pipeline.demo`는 Elixir 내부에서 Python 워커 5개를 자동으로 시작하고 종료한다.

---

## 실행 모드

### 모드 1: Mock 모드 (API 키 불필요)

```bash
# 환경변수 없이 실행하면 자동으로 MockClaudeClient 사용
mix pipeline.demo "목표 입력"
```

### 모드 2: Real 모드 (Claude API 사용)

```bash
ANTHROPIC_API_KEY=sk-ant-xxx mix pipeline.demo "목표 입력"
```

### 모드 3: 대화형 CLI

```bash
cd elixir_pipeline
mix pipeline.cli
```

```
╔══════════════════════════════════════╗
║   분산 멀티에이전트 파이프라인 CLI   ║
╚══════════════════════════════════════╝

▶ workers            # 연결된 워커 현황 확인
▶ run Python 정리    # 파이프라인 실행
▶ help               # 도움말
▶ quit               # 종료
```

### 모드 4: Docker Compose (분산 시뮬레이션)

```bash
docker-compose up --build
# 또는 API 키 포함:
ANTHROPIC_API_KEY=sk-xxx docker-compose up --build
```

---

## 에이전트팀 구성

| 팀 | 역할 | 입력 | 출력 | 포트 |
|----|------|------|------|------|
| **기획팀 (Planner)** | 목표 → 서브태스크 분해 | `{goal}` | `{subtasks[]}` | 5001 |
| **구현팀 (Implementer)** | 서브태스크 병렬 실행 | `{subtasks[]}` | `{results[]}` | 5002 |
| **검증팀 (Validator)** | 결과 품질 평가 | `{goal, results[]}` | `{validations[], score}` | 5003 |
| **데모팀 (Demo)** | 최종 보고서 생성 | `{validated_results[]}` | `{summary, highlights[]}` | 5004 |
| **효과팀 (Analyzer)** | 파이프라인 성과 분석 | `{pipeline_trace}` | `{metrics, bottlenecks}` | 5005 |

### 데이터 흐름

```
goal (string)
  ↓ [Planner]
subtasks: [{task_id, description, priority}, ...]
  ↓ [Implementer — asyncio.gather 병렬]
results: [{task_id, output, status, duration_s}, ...]
  ↓ [Validator]
validations: [{task_id, passed, score, feedback}, ...]
overall_quality_score: 0.0~1.0
  ↓ [Demo]
summary: string
highlights: [string, ...]
demo_output: string (최종 보고서)
  ↓ [Analyzer]
pipeline_metrics: {total_duration, total_tasks, success_rate, avg_quality}
bottlenecks: [string, ...]
recommendations: [string, ...]
```

---

## 분산 배포

### 원격 디바이스에 워커 추가

```bash
# 디바이스 B (예: 192.168.1.101)
cd study_claude_sdk
TEAM=planner \
ORCHESTRATOR_URL=http://192.168.1.100:4001 \
./scripts/start_worker.sh
```

### 오케스트레이터 시작 (디바이스 A)

```bash
cd elixir_pipeline
REGISTRATION_PORT=4001 ./scripts/start_orchestrator.sh
```

### 워커 현황 확인

```bash
curl http://localhost:4001/workers
# 또는 CLI에서: workers
```

```json
{
  "planner":     {"total": 2, "healthy": 2},
  "implementer": {"total": 1, "healthy": 1},
  "validator":   {"total": 1, "healthy": 1},
  "demo":        {"total": 1, "healthy": 1},
  "analyzer":    {"total": 1, "healthy": 1}
}
```

### 워커 자동 등록 흐름

```
Python 워커 시작
  → POST http://orchestrator:4001/register
     {worker_id, team, host, port, device_name}
  → WorkerRegistry에 등록
  → 30초마다 POST /heartbeat
  → TTL 90초 초과 시 자동 제거
```

---

## API 레퍼런스

### Python 워커 엔드포인트

#### `POST /plan` (기획팀, port 5001)

```json
// 요청
{"session_id": "sess-001", "goal": "Python asyncio 정리"}

// 응답
{
  "team": "planner",
  "session_id": "sess-001",
  "subtasks": [
    {"task_id": "t-001", "description": "...", "priority": 1}
  ],
  "mode": "mock|real",
  "duration_seconds": 0.05
}
```

#### `POST /implement` (구현팀, port 5002)

```json
// 요청
{"session_id": "sess-001", "subtasks": [{"task_id": "t-001", "description": "..."}]}

// 응답
{
  "team": "implementer",
  "results": [{"task_id": "t-001", "output": "...", "status": "solved"}],
  "duration_seconds": 0.05
}
```

#### `POST /validate` (검증팀, port 5003)

```json
// 요청
{"session_id": "sess-001", "goal": "...", "results": [...]}

// 응답
{
  "team": "validator",
  "validations": [{"task_id": "t-001", "passed": true, "score": 0.88, "feedback": "..."}],
  "overall_quality_score": 0.88,
  "retry_tasks": []
}
```

#### `POST /demo` (데모팀, port 5004)

```json
// 요청
{"session_id": "...", "goal": "...", "validated_results": [...]}

// 응답
{
  "team": "demo",
  "summary": "...",
  "highlights": ["인사이트 1", "인사이트 2"],
  "demo_output": "=== 최종 보고서 ==="
}
```

#### `POST /analyze` (효과팀, port 5005)

```json
// 요청
{"session_id": "...", "pipeline_trace": {"goal": "...", "plan": {...}, "implement": {...}}}

// 응답
{
  "team": "analyzer",
  "pipeline_metrics": {"total_duration_seconds": 0.3, "success_rate": 1.0, "average_quality_score": 0.88},
  "bottlenecks": ["validator 팀이 전체의 50% 소요"],
  "recommendations": ["현재 설정 유지 권장"]
}
```

### Elixir 등록 서버 엔드포인트 (port 4001)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `POST` | `/register` | 워커 등록 |
| `POST` | `/heartbeat` | 워커 생존 신호 |
| `GET`  | `/workers` | 워커 현황 조회 |

---

## 환경변수

### Python 워커

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `ANTHROPIC_API_KEY` | (없음) | Claude API 키. 없으면 Mock 모드 |
| `ORCHESTRATOR_URL` | `http://localhost:4001` | Elixir 오케스트레이터 주소 |
| `WORKER_PORT` | 팀별 기본 포트 | 워커 HTTP 포트 |
| `WORKER_HOST` | 자동 감지 | 오케스트레이터가 역접속할 IP |
| `DEVICE_NAME` | `hostname` | 모니터링용 디바이스 이름 |

### Elixir 오케스트레이터

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `REGISTRATION_PORT` | `4001` | 워커 등록 수신 포트 |
| `PYTHON_SERVER_URL` | `http://localhost:4002` | 단일 서버 모드 URL |
| `MIX_ENV` | `dev` | Elixir 빌드 환경 |

---

## 디렉토리 구조

```
study_claude_sdk/
├── pipeline/                   # Python 에이전트 패키지
│   ├── pipeline_server.py      # 단일 서버 모드 (port 4002)
│   ├── pipeline_types.py       # 데이터 구조 정의
│   ├── claude_client.py        # Mock/Real Claude 클라이언트
│   ├── worker_base.py          # 분산 워커 베이스
│   ├── teams/                  # 5개 팀 에이전트 로직
│   │   ├── planner_agent.py
│   │   ├── implementer_agent.py
│   │   ├── validator_agent.py
│   │   ├── demo_agent.py
│   │   └── analyzer_agent.py
│   └── workers/                # 5개 팀 독립 HTTP 워커
│       ├── planner_worker.py
│       ├── implementer_worker.py
│       ├── validator_worker.py
│       ├── demo_worker.py
│       └── analyzer_worker.py
│
├── elixir_pipeline/            # Elixir 오케스트레이터
│   ├── lib/elixir_pipeline/
│   │   ├── worker_registry.ex      # GenServer 워커 등록소
│   │   ├── registration_server.ex  # TCP HTTP 서버
│   │   ├── task_router.ex          # 팀→워커 라우터
│   │   ├── pipeline_runner.ex      # 5단계 파이프라인
│   │   ├── python_client.ex        # HTTP 클라이언트
│   │   ├── result_printer.ex       # 출력 포맷터
│   │   └── cli.ex                  # 대화형 CLI
│   └── lib/mix/tasks/
│       ├── pipeline.cli.ex         # mix pipeline.cli
│       └── pipeline.demo.ex        # mix pipeline.demo
│
├── scripts/
│   ├── start_orchestrator.sh   # 오케스트레이터 시작
│   └── start_worker.sh         # 원격 워커 시작
│
├── validate_h1_serialization.py  # 가설 검증: JSON 직렬화
├── validate_h2_worker_server.py  # 가설 검증: HTTP 워커
├── validate_h3_elixir_http.exs  # 가설 검증: Elixir HTTP
├── docker-compose.yml           # 분산 환경 시뮬레이션
├── Dockerfile.python            # Python 이미지
└── requirements.txt             # Python 의존성
```

---

## 가설 검증 기록

구현 전 핵심 리스크를 최소 코드로 검증했다.

| 가설 | 파일 | 검증 항목 | 결과 |
|------|------|-----------|------|
| H1: JSON 직렬화 | `validate_h1_serialization.py` | `ResearchTask` + `TaskStatus` Enum 왕복 직렬화 | PASSED |
| H2: HTTP 워커 | `validate_h2_worker_server.py` | aiohttp 서버 + mock 에이전트 HTTP 응답 | PASSED |
| H3: Elixir HTTP | `validate_h3_elixir_http.exs` | OTP `:httpc`로 Python 서버 GET/POST | PASSED |
| H4: BEAM 노드 | (명령어) | `Node.list()` 검증 | PASSED |

---

## 개발 가이드

### 새 팀 에이전트 추가

1. `pipeline/teams/` 에 `my_agent.py` 작성 (`BaseClaude` 사용)
2. `pipeline/workers/` 에 `my_worker.py` 작성 (`WorkerBase` 상속)
3. `pipeline/claude_client.py` Mock 클라이언트에 `_mock_my()` 추가
4. `elixir_pipeline/lib/elixir_pipeline/pipeline_runner.ex` 에 단계 추가
5. `docker-compose.yml` 에 서비스 추가

### API 키 없이 테스트

```bash
# MockClaudeClient 자동 활성화 (API 키 없을 때)
cd elixir_pipeline
mix pipeline.demo "테스트 목표"
```

### 실제 API 연결

```bash
export ANTHROPIC_API_KEY=sk-ant-xxx
cd elixir_pipeline
mix pipeline.demo "실제 Claude로 분석할 주제"
```
