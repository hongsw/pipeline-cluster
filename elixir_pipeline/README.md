# Elixir Pipeline Orchestrator

The Elixir side of the distributed multi-agent pipeline. It manages worker registration, health monitoring, and request routing — without any external HTTP library dependencies.

---

## Architecture

```
Application
├── WorkerRegistry  (GenServer)     — worker state, TTL, round-robin
├── RegistrationServer (:gen_tcp)   — HTTP server for worker registration
└── (TaskRouter, PipelineRunner, etc. — called by Mix tasks)
```

### Design Principles

- **Zero external HTTP deps**: Registration server uses raw `:gen_tcp`. HTTP client uses OTP `:httpc`.
- **One external dep**: Only `Jason` (JSON encode/decode).
- **OTP supervision**: `WorkerRegistry` and `RegistrationServer` are supervised — crashes restart automatically.
- **Fallback routing**: If no distributed workers available, routes to `localhost:4002` (single-server mode).

---

## Quick Start

```bash
cd elixir_pipeline
mix deps.get
mix pipeline.cli          # interactive orchestrator
```

### All-in-one demo (starts Python workers too)

```bash
mix pipeline.demo "마이크로서비스 아키텍처 설계"
```

This starts 5 Python worker processes via `Port.open`, waits for them to register, runs the full pipeline, then kills the workers.

---

## Mix Tasks

| Task | Description |
|------|-------------|
| `mix pipeline.cli` | Start orchestrator with interactive CLI |
| `mix pipeline.demo [goal]` | Start workers + run one pipeline, then exit |

### `mix pipeline.cli`

Interactive REPL. Available commands:

```
> run <goal>     Run full pipeline with the given goal
> workers        Show all registered workers and health status
> help           Show command list
> quit           Exit
```

### `mix pipeline.demo`

```bash
# Default goal
mix pipeline.demo

# Custom goal
mix pipeline.demo "클라우드 네이티브 마이그레이션 전략"
```

---

## Configuration

`config/config.exs`:

```elixir
config :elixir_pipeline,
  python_server_url:   "http://localhost:4002",  # single-server fallback URL
  request_timeout_ms:  30_000,                   # per-request HTTP timeout
  max_retry_attempts:  2                          # implementer retry count
```

Environment variable overrides:

| Variable | Config Key | Description |
|----------|------------|-------------|
| `REGISTRATION_PORT` | — | Port for worker registration (default: 4001) |

---

## Module Reference

### `ElixirPipeline.WorkerRegistry`

GenServer that tracks all registered workers.

**State structure:**
```elixir
%{
  workers: %{
    "planner"     => [%{worker_id: "...", host: "...", port: 5001, healthy: true, last_seen: 1710000000, ...}],
    "implementer" => [...],
    ...
  },
  round_robin: %{
    "planner" => 0,   # current index for round-robin
    ...
  }
}
```

**Public API:**

```elixir
WorkerRegistry.register_worker(%{
  "team"      => "planner",
  "host"      => "192.168.1.10",
  "port"      => 5001,
  "device"    => "macbook"
})
# => {:ok, "planner-192.168.1.10-5001"}

WorkerRegistry.get_worker("planner")
# => {:ok, %{host: "192.168.1.10", port: 5001, ...}}
# => {:error, :no_healthy_workers}

WorkerRegistry.list_workers()
# => %{"planner" => [...], "implementer" => [...], ...}

WorkerRegistry.heartbeat("planner-192.168.1.10-5001")
# => :ok

WorkerRegistry.mark_unhealthy("planner-192.168.1.10-5001")
# => :ok
```

**Health lifecycle:**
- Registration → `healthy: true`, `last_seen: now()`
- Heartbeat → `last_seen: now()` refreshed
- Health check timer (every 30s) → workers with `last_seen` > 90s ago → `healthy: false`

---

### `ElixirPipeline.RegistrationServer`

Raw TCP server that speaks HTTP/1.1. Listens on `0.0.0.0:REGISTRATION_PORT`.

**Handled routes:**

| Method | Path | Handler |
|--------|------|---------|
| `POST` | `/register` | `WorkerRegistry.register_worker/1` |
| `POST` | `/heartbeat` | `WorkerRegistry.heartbeat/1` |
| `GET`  | `/workers`   | `WorkerRegistry.list_workers/0` |

Each incoming connection is handled in a separate process (`spawn_link`). The server parses HTTP manually: splits on `\r\n\r\n`, extracts body, decodes JSON with Jason.

```elixir
# Port configuration
def port do
  case System.get_env("REGISTRATION_PORT") do
    nil  -> 4001
    port -> String.to_integer(port)
  end
end
```

---

### `ElixirPipeline.TaskRouter`

Routes pipeline stage calls to the correct worker (distributed) or falls back to the single server.

```elixir
# Route to a team worker
TaskRouter.route("planner", "/plan", %{session_id: "s1", goal: "..."})
# => {:ok, %{"subtasks" => [...]}}
# => {:error, reason}

# Check if all 5 teams have healthy workers
TaskRouter.all_teams_ready?()
# => :ok
# => {:missing, ["demo", "analyzer"]}

# Print worker status table
TaskRouter.print_status()
```

**Routing logic:**
1. `WorkerRegistry.get_worker(team)` — returns a healthy worker (round-robin)
2. If found → `PythonClient.post_to("http://host:port", path, payload)`
3. If not found → `PythonClient.post(path, payload)` → `localhost:4002`

---

### `ElixirPipeline.PythonClient`

HTTP client using OTP `:httpc`.

```elixir
PythonClient.get("/health")
# => {:ok, %{"status" => "ok"}}
# => {:error, reason_string}

PythonClient.post("/plan", %{goal: "..."})
# => {:ok, %{"subtasks" => [...]}}

PythonClient.post_to("http://192.168.1.10:5001", "/plan", %{goal: "..."})
# => {:ok, %{"subtasks" => [...]}}

PythonClient.health_check()
# => :ok
# => {:error, reason}
```

**Important implementation notes:**

- HTTP body is passed as a binary (Elixir string), **not** a charlist. `:httpc` accepts both but binary is safer.
- Response body from `:httpc` is a byte list. Use `IO.iodata_to_binary/1` before passing to `Jason.decode/1` to correctly handle multi-byte UTF-8 characters (e.g., Korean text).
- Python server uses `ensure_ascii=True` for JSON output, so Korean text arrives as `\uXXXX` escape sequences which Jason handles correctly regardless of byte interpretation.

---

### `ElixirPipeline.PipelineRunner`

Orchestrates the 5-stage pipeline using `with` chains.

```elixir
PipelineRunner.run("마이크로서비스 아키텍처 설계")
# => {:ok, %{session_id: "...", plan: ..., implement: ..., validate: ..., demo: ..., analysis: ...}}
# => {:error, "plan_failed: ..."}
```

**Stage sequence:**
```
check_server
  → stage_plan (goal → subtasks)
  → stage_implement_with_retry (subtasks → results, up to max_retry_attempts)
  → stage_validate (results → validations + scores)
  → stage_demo (validated_results → report)
  → stage_analyze (pipeline_trace → metrics)
```

**Implementer retry logic:**
- Retries up to `max_retry_attempts` (default: 2) on failure
- Configured in `config/config.exs` via `:max_retry_attempts`

---

## Supervision Tree

```
ElixirPipeline.Application
└── Supervisor (one_for_one)
    ├── ElixirPipeline.WorkerRegistry  (GenServer)
    └── ElixirPipeline.RegistrationServer (Task)
```

Both children restart independently. If `WorkerRegistry` crashes, worker state is lost — workers will re-register on their next heartbeat attempt (within 30 seconds).

---

## Development

```bash
# Start IEx with all apps loaded
iex -S mix

# Inspect worker registry state
ElixirPipeline.WorkerRegistry.list_workers()

# Manual route test
ElixirPipeline.TaskRouter.route("planner", "/plan", %{goal: "test"})

# Check server connectivity
ElixirPipeline.PythonClient.health_check()
```

### Running Tests

```bash
mix test
```

---

## Dependencies

```elixir
# mix.exs
defp deps do
  [{:jason, "~> 1.4"}]
end
```

OTP applications used (no Hex packages):
- `:inets` — provides `:httpc` HTTP client
- `:ssl` — required by `:inets` for HTTPS support
- `:logger` — structured logging

---

## Common Issues

### `{:error, :eaddrinuse}` on startup

Another process holds port 4001. Find and kill it:

```bash
lsof -i :4001
kill <PID>
```

Or change the port:

```bash
REGISTRATION_PORT=4002 mix pipeline.cli
```

### Workers register but show `healthy: false`

The health check timer runs every 30 seconds. Immediately after registration, workers may briefly appear unhealthy in `list_workers/0` if polled before the first heartbeat refreshes `last_seen`. Wait 5 seconds and retry.

### Korean text appears garbled

Ensure Python server is running with `ensure_ascii=True` in JSON responses (default in `pipeline_server.py`). On the Elixir side, use `IO.iodata_to_binary/1` before `Jason.decode/1` — never `List.to_string/1`, which misinterprets bytes as Unicode codepoints.

### `mix pipeline.demo` times out waiting for workers

Workers need ~2 seconds to start and register. If timeout occurs:
1. Check Python is installed: `python3 --version`
2. Check `requirements.txt` dependencies: `pip install aiohttp`
3. Increase `wait_for_workers` timeout in `pipeline.demo.ex` (default: 10 seconds)
