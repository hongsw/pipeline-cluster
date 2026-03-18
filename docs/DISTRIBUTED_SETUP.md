# Distributed Multi-Device Setup Guide

Step-by-step guide for running agent teams across multiple physical devices.

---

## Overview

In distributed mode, each device runs one or more agent team workers. An Elixir orchestrator (running on any one device) coordinates all workers, routes tasks, and monitors health.

```
Device A (Mac)          Device B (Linux)        Device C (Any)
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Elixir          │    │ planner_worker  │    │ demo_worker     │
│ Orchestrator    │    │ (port 5001)     │    │ (port 5004)     │
│ (port 4001)     │    │                 │    │                 │
│                 │    │ implementer_    │    │ analyzer_worker │
│                 │    │ worker          │    │ (port 5005)     │
│                 │    │ (port 5002)     │    │                 │
│                 │    │                 │    │                 │
│                 │    │ validator_      │    │                 │
│                 │    │ worker          │    │                 │
│                 │    │ (port 5003)     │    │                 │
└────────┬────────┘    └────────┬────────┘    └────────┬────────┘
         │                      │                      │
         └──────────────────────┴──────────────────────┘
                         Same LAN / VPN
```

All devices must be on the same network and able to reach each other's IP addresses.

---

## Prerequisites

### All Devices
- Network connectivity between all devices (same LAN or VPN)
- Firewall allows inbound TCP on worker ports (5001–5005)
- Python 3.9+ installed
- Git access to this repository (or copy of the project files)

### Orchestrator Device Only
- Elixir 1.14+ and Mix installed
- Firewall allows inbound TCP on port 4001 (registration port)

---

## Step 1: Find the Orchestrator IP

On the device that will run the Elixir orchestrator, find its LAN IP:

```bash
# macOS / Linux
ip addr show | grep "inet " | grep -v 127.0.0.1

# macOS alternative
ifconfig | grep "inet " | grep -v 127.0.0.1

# Example output: inet 192.168.1.100/24
# Your orchestrator IP: 192.168.1.100
```

Note this IP — every worker device needs it.

---

## Step 2: Start the Elixir Orchestrator

On the **orchestrator device**:

```bash
cd /path/to/study_claude_sdk/elixir_pipeline

# Install dependencies (first time only)
mix deps.get

# Compile
mix compile

# Start the orchestrator (interactive CLI)
mix pipeline.cli
```

Expected output:
```
🚀 Elixir Pipeline Orchestrator 시작
   등록 서버: http://0.0.0.0:4001
   Python 서버: http://localhost:4002 (폴백)

명령어: run <goal> | workers | help | quit
>
```

The registration server is now listening on `0.0.0.0:4001` (all interfaces).

**Verify it's reachable from another device:**
```bash
# From any worker device
curl http://192.168.1.100:4001/workers
# Expected: {"planner":[],"implementer":[],...}
```

---

## Step 3: Set Up Python Environment on Worker Devices

On each **worker device**:

```bash
cd /path/to/study_claude_sdk

# Create virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt
```

`requirements.txt` contains:
```
aiohttp>=3.9
anthropic>=0.25
```

---

## Step 4: Start Workers on Each Device

Use the provided script or start workers manually.

### Option A: Using the start script

```bash
cd /path/to/study_claude_sdk

# Set the orchestrator URL and start a worker
ORCHESTRATOR_URL=http://192.168.1.100:4001 \
TEAM=planner \
bash scripts/start_worker.sh
```

### Option B: Manual start

```bash
cd /path/to/study_claude_sdk
source .venv/bin/activate

# Required environment variables
export ORCHESTRATOR_URL=http://192.168.1.100:4001
export WORKER_PORT=5001           # Port for this worker's HTTP server
export DEVICE_NAME=my-laptop      # Human-readable name (optional)

# Optional: Use real Claude API
export ANTHROPIC_API_KEY=sk-ant-...

# Start the planner worker
python -m pipeline.workers.planner_worker
```

**Worker team → port mapping:**

| Team | Variable | Default Port |
|------|----------|-------------|
| planner | `TEAM=planner` | 5001 |
| implementer | `TEAM=implementer` | 5002 |
| validator | `TEAM=validator` | 5003 |
| demo | `TEAM=demo` | 5004 |
| analyzer | `TEAM=analyzer` | 5005 |

### One-liner: Start multiple workers on one device

```bash
cd /path/to/study_claude_sdk
source .venv/bin/activate

ORCH=http://192.168.1.100:4001

# Start all 5 workers in background
ORCHESTRATOR_URL=$ORCH WORKER_PORT=5001 DEVICE_NAME=server-1 \
  python -m pipeline.workers.planner_worker &

ORCHESTRATOR_URL=$ORCH WORKER_PORT=5002 DEVICE_NAME=server-1 \
  python -m pipeline.workers.implementer_worker &

ORCHESTRATOR_URL=$ORCH WORKER_PORT=5003 DEVICE_NAME=server-1 \
  python -m pipeline.workers.validator_worker &

ORCHESTRATOR_URL=$ORCH WORKER_PORT=5004 DEVICE_NAME=server-1 \
  python -m pipeline.workers.demo_worker &

ORCHESTRATOR_URL=$ORCH WORKER_PORT=5005 DEVICE_NAME=server-1 \
  python -m pipeline.workers.analyzer_worker &

wait
```

---

## Step 5: Verify Workers Are Registered

### From the orchestrator device

```bash
curl http://localhost:4001/workers | python3 -m json.tool
```

Expected output (after all workers connect):
```json
{
  "planner": [
    {
      "worker_id": "planner-192.168.1.101-5001",
      "team": "planner",
      "host": "192.168.1.101",
      "port": 5001,
      "device": "my-laptop",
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

### From the Elixir CLI

```
> workers
```

Expected:
```
팀 상태:
  planner     : 1개 워커 (✅ 1 healthy)
  implementer : 1개 워커 (✅ 1 healthy)
  validator   : 1개 워커 (✅ 1 healthy)
  demo        : 1개 워커 (✅ 1 healthy)
  analyzer    : 1개 워커 (✅ 1 healthy)
```

---

## Step 6: Run the Pipeline

From the Elixir CLI (orchestrator device):

```
> run 마이크로서비스 아키텍처 설계 가이드
```

The pipeline runs across all connected devices:
1. **Planner** (Device B) — breaks down the goal
2. **Implementer** (Device B) — executes subtasks in parallel
3. **Validator** (Device B) — scores each result
4. **Demo** (Device C) — generates final report
5. **Analyzer** (Device C) — computes performance metrics

---

## Environment Variables Reference

### Elixir Orchestrator

Set in `elixir_pipeline/config/config.exs` or via OS environment:

| Variable | Default | Description |
|----------|---------|-------------|
| `REGISTRATION_PORT` | `4001` | Port for worker registration server |
| `PYTHON_SERVER_URL` | `http://localhost:4002` | Fallback single-server URL |

### Python Workers

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ORCHESTRATOR_URL` | ✅ | — | Full URL of Elixir registration server |
| `WORKER_PORT` | ❌ | team default | Port for this worker's HTTP server |
| `DEVICE_NAME` | ❌ | hostname | Human-readable label |
| `ANTHROPIC_API_KEY` | ❌ | — | If absent, uses MockClaudeClient |

---

## Docker Compose (Single-Host Testing)

For testing distributed behavior on one machine using Docker:

```bash
cd /path/to/study_claude_sdk

# Set your API key (optional — mock mode works without it)
export ANTHROPIC_API_KEY=sk-ant-...

docker-compose up --build
```

This starts:
- `orchestrator` container (ports: 4001)
- `planner-worker` container (port 5001)
- `implementer-worker` container (port 5002)
- `validator-worker` container (port 5003)
- `demo-worker` container (port 5004)
- `analyzer-worker` container (port 5005)

All containers share the `pipeline-net` bridge network.

```bash
# Run the pipeline inside the orchestrator container
docker-compose exec orchestrator mix pipeline.cli
```

---

## Network Troubleshooting

### Worker can't reach orchestrator

```bash
# Test from worker device
curl http://192.168.1.100:4001/workers

# If this fails:
# 1. Check firewall on orchestrator device
sudo ufw allow 4001/tcp        # Ubuntu
# or
sudo firewall-cmd --add-port=4001/tcp --permanent  # CentOS/RHEL

# 2. Verify orchestrator is binding to 0.0.0.0 (not just 127.0.0.1)
# In registration_server.ex: :gen_tcp.listen(port, [..., {:ip, {0,0,0,0}}, ...])
```

### Orchestrator can't reach workers

The orchestrator calls workers at the IP they report during registration. Workers auto-detect their IP using a UDP connection to `8.8.8.8` (no actual traffic sent):

```python
# In worker_base.py
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.connect(("8.8.8.8", 80))
return s.getsockname()[0]
```

If this returns a wrong IP (e.g., VPN interface):

```bash
# Override by setting host explicitly in environment
WORKER_HOST=192.168.1.101 python -m pipeline.workers.planner_worker
```

### Workers keep dropping (TTL expiry)

Workers heartbeat every 30 seconds; TTL is 90 seconds. If you see workers going unhealthy:

1. Check network stability between worker and orchestrator
2. Look for Python exceptions in worker output
3. Verify the orchestrator process is still running

```bash
# Check worker heartbeat log
python -m pipeline.workers.planner_worker 2>&1 | grep heartbeat
```

### Port conflicts

If the default worker port is in use:

```bash
WORKER_PORT=6001 python -m pipeline.workers.planner_worker
```

Multiple workers of the same team can run on different ports — the orchestrator will round-robin across them.

---

## Horizontal Scaling

You can run multiple workers of the same team across devices for load balancing:

```
Device B: planner_worker (port 5001)
Device C: planner_worker (port 5001)
Device D: planner_worker (port 5001)
```

The Elixir `WorkerRegistry` tracks all of them and distributes requests using round-robin:

```
Request 1 → Device B planner
Request 2 → Device C planner
Request 3 → Device D planner
Request 4 → Device B planner  (wraps around)
```

No configuration needed — workers self-register and the orchestrator discovers them automatically.

---

## Security Considerations

The current implementation has **no authentication** — any process that can reach port 4001 can register as a worker and intercept tasks.

For production use:
- Run on a trusted private network or VPN
- Add a shared secret to the `ORCHESTRATOR_URL` header check
- Use TLS termination (nginx/caddy in front of both servers)
- Restrict registration port to specific IP ranges using firewall rules

---

## Stopping Workers

Workers respond to `SIGINT` (Ctrl+C) and `SIGTERM` cleanly:

```bash
# If started in foreground
Ctrl+C

# If started in background
kill $(pgrep -f planner_worker)

# All background workers at once
pkill -f pipeline.workers
```

The orchestrator marks a worker as unhealthy after 90 seconds of no heartbeats and stops routing tasks to it.
