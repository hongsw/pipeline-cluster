#!/usr/bin/env python3
"""
pipeline-worker — 파이프라인 클러스터 워커 바이너리
Python 없이 실행 가능한 단일 실행 파일 (PyInstaller 빌드)

사용법:
    pipeline-worker join http://192.168.1.100:4001
    pipeline-worker join http://192.168.1.100:4001 planner,implementer
    pipeline-worker leave
    pipeline-worker status http://192.168.1.100:4001
    pipeline-worker run-team --team planner --port 5001 --orch http://...  (내부용)
"""

import sys
import os
import json
import socket
import time
import subprocess
import platform
import signal
import argparse
import asyncio
import importlib
from pathlib import Path
from urllib import request as urllib_req

# ── 경로 설정 ─────────────────────────────────────────────────────────────────
# PyInstaller 번들에서는 sys._MEIPASS 가 임시 압축 해제 경로
if getattr(sys, "frozen", False):
    _BASE = Path(sys.executable).parent  # 바이너리가 있는 디렉토리
else:
    _BASE = Path(__file__).resolve().parent.parent  # 개발 시: 프로젝트 루트

PID_FILE   = _BASE / ".worker_pids.json"
LOG_DIR    = _BASE / "logs"
IS_WINDOWS = platform.system() == "Windows"

TEAM_PORTS = {
    "planner":     5001,
    "implementer": 5002,
    "validator":   5003,
    "demo":        5004,
    "analyzer":    5005,
}
ALL_TEAMS = list(TEAM_PORTS.keys())

# ── 색상 출력 ─────────────────────────────────────────────────────────────────
def _ansi():
    if IS_WINDOWS:
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleMode(
                ctypes.windll.kernel32.GetStdHandle(-11), 7)
            return True
        except Exception:
            return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

_C = _ansi()
B = "\033[0;34m" if _C else ""; G = "\033[0;32m" if _C else ""
Y = "\033[1;33m" if _C else ""; R = "\033[0;31m" if _C else ""
BOLD = "\033[1m" if _C else ""; NC = "\033[0m" if _C else ""

def log(m):  print(f"{B}▶{NC} {m}", flush=True)
def ok(m):   print(f"{G}✅{NC} {m}", flush=True)
def warn(m): print(f"{Y}⚠️ {NC} {m}", flush=True)
def err(m):  print(f"{R}❌{NC} {m}", file=sys.stderr, flush=True); sys.exit(1)

# ── 유틸리티 ──────────────────────────────────────────────────────────────────
def http_get(url: str, timeout: int = 5):
    with urllib_req.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())

def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0

# ══════════════════════════════════════════════════════════════════════════════
# CMD: join — 클러스터 참여
# ══════════════════════════════════════════════════════════════════════════════
def cmd_join(orch_url: str, teams_arg: str = "all"):
    teams = ALL_TEAMS if teams_arg == "all" else [t.strip() for t in teams_arg.split(",")]
    bad = [t for t in teams if t not in TEAM_PORTS]
    if bad:
        err(f"알 수 없는 팀: {bad}  유효: {ALL_TEAMS}")

    device = os.environ.get("DEVICE_NAME", socket.gethostname())
    arch   = platform.machine()

    print(f"\n{BOLD}══════════════════════════════════════════{NC}")
    print(f"{BOLD}  🌐 인트라넷 클러스터 참여{NC}")
    print(f"{BOLD}  플랫폼: {platform.system()} {arch}{NC}")
    print(f"{BOLD}══════════════════════════════════════════{NC}\n")

    log(f"오케스트레이터 연결 확인: {orch_url}")
    try:
        http_get(f"{orch_url}/workers")
    except Exception:
        err(
            f"오케스트레이터에 연결할 수 없습니다: {orch_url}\n"
            "  - 오케스트레이터 실행 여부 확인\n"
            "  - 방화벽 포트 4001 허용 여부 확인\n"
            "  - 같은 네트워크(인트라넷/VPN)인지 확인"
        )
    ok("오케스트레이터 연결됨")

    worker_host = os.environ.get("WORKER_HOST") or get_lan_ip()
    log(f"이 머신: {device} ({worker_host}) [{platform.system()} {arch}]")

    if PID_FILE.exists():
        warn("이미 실행 중인 워커 PID 파일이 있습니다.")
        try:
            answer = input("계속하시겠습니까? (y/N): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != "y":
            err("취소됨 (먼저 leave 를 실행하세요)")
        PID_FILE.unlink()

    LOG_DIR.mkdir(exist_ok=True)
    print()
    log("워커 시작 중...")
    print()

    started = []
    for team in teams:
        port = TEAM_PORTS[team]
        if is_port_in_use(port):
            warn(f"  포트 {port} 이미 사용 중 — {team} 건너뜀")
            continue

        log_file = LOG_DIR / f"{team}_worker.log"

        # 동일한 바이너리를 run-team 모드로 호출 (Python 불필요)
        cmd = [sys.executable, "run-team",
               "--team",   team,
               "--port",   str(port),
               "--orch",   orch_url,
               "--host",   worker_host,
               "--device", device]

        env = os.environ.copy()
        env["ANTHROPIC_API_KEY"] = os.environ.get("ANTHROPIC_API_KEY", "")

        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]

        with open(log_file, "w", encoding="utf-8") as lf:
            proc = subprocess.Popen(cmd, cwd=str(_BASE), env=env,
                                    stdout=lf, stderr=subprocess.STDOUT, **kwargs)

        started.append({"team": team, "port": port, "pid": proc.pid})
        print(f"  {team:<15} PID={proc.pid:<7} 포트={port} → logs/{team}_worker.log")

    if not started:
        err("시작된 워커가 없습니다. 포트 충돌을 확인하세요.")

    PID_FILE.write_text(json.dumps({
        "orchestrator_url": orch_url,
        "device_name":      device,
        "platform":         platform.system(),
        "arch":             arch,
        "workers":          started,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # 등록 대기
    print()
    log("오케스트레이터 등록 대기 중 (최대 20초)...")
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            data = http_get(f"{orch_url}/workers", timeout=3)
            healthy = sum(1 for v in data.values()
                          if isinstance(v, dict) and v.get("healthy", 0) > 0)
            if healthy >= len(started):
                break
        except Exception:
            pass
        time.sleep(0.5)

    cmd_status(orch_url)
    print()
    ok("클러스터 참여 완료!")
    print()
    print(f"  종료:  {Y}pipeline-worker leave{NC}")
    print(f"  로그:  {Y}tail -f logs/<team>_worker.log{NC}")
    print(f"  상태:  {Y}pipeline-worker status {orch_url}{NC}")
    print()


# ══════════════════════════════════════════════════════════════════════════════
# CMD: leave — 클러스터 이탈
# ══════════════════════════════════════════════════════════════════════════════
def cmd_leave():
    print("\n🛑 파이프라인 워커 종료 중...\n")

    if not PID_FILE.exists():
        warn("PID 파일 없음 — 프로세스 이름으로 직접 종료 시도...")
        if IS_WINDOWS:
            os.system("wmic process where \"CommandLine like '%run-team%'\" delete >nul 2>&1")
        else:
            result = subprocess.run(["pkill", "-f", "run-team"], capture_output=True)
            if result.returncode == 0:
                ok("워커 프로세스 종료됨")
            else:
                warn("실행 중인 워커를 찾을 수 없습니다")
        print()
        return

    data    = json.loads(PID_FILE.read_text(encoding="utf-8"))
    orch    = data.get("orchestrator_url", "")
    workers = data.get("workers", [])

    print(f"  오케스트레이터: {orch}")
    print(f"  플랫폼:         {data.get('platform', '')} {data.get('arch', '')}")
    print(f"  워커 수:        {len(workers)}개\n")

    for w in workers:
        pid  = w.get("pid")
        team = w.get("team", "?")
        if pid is None:
            continue
        if IS_WINDOWS:
            r = subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
            print(f"  {'종료됨' if r.returncode == 0 else '이미 종료됨'}: {team} (PID {pid})")
        else:
            try:
                os.kill(pid, signal.SIGTERM)
                print(f"  종료됨: {team} (PID {pid})")
            except (ProcessLookupError, PermissionError):
                print(f"  이미 종료됨: {team} (PID {pid})")

    PID_FILE.unlink(missing_ok=True)
    print()
    ok("모든 워커 종료됨")
    if orch:
        print(f"\n  TTL(90초) 후 오케스트레이터에서 자동 등록 해제됩니다.")
        print(f"  상태 확인: pipeline-worker status {orch}\n")


# ══════════════════════════════════════════════════════════════════════════════
# CMD: status — 클러스터 상태 조회
# ══════════════════════════════════════════════════════════════════════════════
def cmd_status(orch_url: str):
    try:
        data = http_get(f"{orch_url}/workers")
    except Exception:
        warn(f"오케스트레이터에 연결할 수 없음: {orch_url}")
        return

    print("\n현재 클러스터 상태:")
    total_healthy = 0
    for team, info in sorted(data.items()):
        if isinstance(info, dict):
            h = info.get("healthy", 0)
            t = info.get("total", 0)
            s = "✅" if h > 0 else "❌"
            print(f"  {s} {team:<15}: {h}/{t} healthy")
            total_healthy += h
    print(f"\n  합계: {total_healthy}개 팀 활성")


# ══════════════════════════════════════════════════════════════════════════════
# CMD: run-team — 단일 팀 워커 실행 (join이 내부적으로 호출)
# ══════════════════════════════════════════════════════════════════════════════
def cmd_run_team(args):
    """단일 팀 aiohttp 워커 서버 실행. join 커맨드가 subprocess로 호출."""
    os.environ.setdefault("ORCHESTRATOR_URL",  args.orch)
    os.environ.setdefault("WORKER_PORT",       str(args.port))
    os.environ.setdefault("WORKER_HOST",       args.host)
    os.environ.setdefault("DEVICE_NAME",       args.device)

    # 팀별 WorkerClass 임포트 (PyInstaller가 모두 번들에 포함)
    team  = args.team
    names = {
        "planner":     ("pipeline.workers.planner_worker",     "PlannerWorker"),
        "implementer": ("pipeline.workers.implementer_worker", "ImplementerWorker"),
        "validator":   ("pipeline.workers.validator_worker",   "ValidatorWorker"),
        "demo":        ("pipeline.workers.demo_worker",        "DemoWorker"),
        "analyzer":    ("pipeline.workers.analyzer_worker",    "AnalyzerWorker"),
    }
    if team not in names:
        print(f"알 수 없는 팀: {team}", file=sys.stderr)
        sys.exit(1)

    mod_name, cls_name = names[team]
    module   = importlib.import_module(mod_name)
    WorkerCls = getattr(module, cls_name)
    asyncio.run(WorkerCls().run())


# ══════════════════════════════════════════════════════════════════════════════
# CLI 진입점
# ══════════════════════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(
        prog="pipeline-worker",
        description="분산 파이프라인 클러스터 워커 관리",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  pipeline-worker join http://192.168.1.100:4001
  pipeline-worker join http://192.168.1.100:4001 planner,implementer
  pipeline-worker leave
  pipeline-worker status http://192.168.1.100:4001
        """,
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    # join
    jp = sub.add_parser("join", help="클러스터 참여 (워커 시작 + 등록)")
    jp.add_argument("orchestrator", help="오케스트레이터 URL  예: http://192.168.1.100:4001")
    jp.add_argument("teams", nargs="?", default="all",
                    help="시작할 팀 (기본: all)  예: planner,implementer")

    # leave
    sub.add_parser("leave", help="클러스터 이탈 (워커 종료)")

    # status
    sp = sub.add_parser("status", help="클러스터 상태 조회")
    sp.add_argument("orchestrator", nargs="?",
                    default=os.environ.get("ORCHESTRATOR_URL", "http://localhost:4001"))

    # run-team (internal — called by join via subprocess)
    rp = sub.add_parser("run-team", help=argparse.SUPPRESS)
    rp.add_argument("--team",   required=True)
    rp.add_argument("--port",   type=int, required=True)
    rp.add_argument("--orch",   required=True)
    rp.add_argument("--host",   required=True)
    rp.add_argument("--device", default=socket.gethostname())

    args = parser.parse_args()

    try:
        if args.command == "join":
            cmd_join(args.orchestrator, args.teams)
        elif args.command == "leave":
            cmd_leave()
        elif args.command == "status":
            cmd_status(args.orchestrator)
        elif args.command == "run-team":
            cmd_run_team(args)
    except KeyboardInterrupt:
        print("\n\n중단됨")
        sys.exit(0)


if __name__ == "__main__":
    main()
