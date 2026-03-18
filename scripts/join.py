#!/usr/bin/env python3
"""
파이프라인 클러스터 합류 스크립트 — 크로스플랫폼
macOS · Linux · Windows · Raspberry Pi 지원

사용법:
    python scripts/join.py http://192.168.1.100:4001
    python scripts/join.py http://192.168.1.100:4001 planner,implementer
    ANTHROPIC_API_KEY=sk-... python scripts/join.py http://192.168.1.100:4001
"""

import sys
import os
import json
import socket
import time
import subprocess
import platform
import signal
from pathlib import Path
from urllib import request as urllib_req
from urllib.error import URLError

# ── 경로 ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR  = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
PID_FILE     = PROJECT_ROOT / ".worker_pids.json"
LOG_DIR      = PROJECT_ROOT / "logs"

TEAM_PORTS = {
    "planner":     5001,
    "implementer": 5002,
    "validator":   5003,
    "demo":        5004,
    "analyzer":    5005,
}
ALL_TEAMS = list(TEAM_PORTS.keys())

IS_WINDOWS = platform.system() == "Windows"

# ── 색상 ─────────────────────────────────────────────────────────────────────
def _color_support():
    if IS_WINDOWS:
        # Windows 10+ 는 ANSI 지원, 그 이하는 미지원
        try:
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.SetConsoleMode(kernel.GetStdHandle(-11), 7)
            return True
        except Exception:
            return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

_C = _color_support()
BLUE   = "\033[0;34m" if _C else ""
GREEN  = "\033[0;32m" if _C else ""
YELLOW = "\033[1;33m" if _C else ""
RED    = "\033[0;31m" if _C else ""
BOLD   = "\033[1m"    if _C else ""
NC     = "\033[0m"    if _C else ""

def log(msg):  print(f"{BLUE}▶{NC} {msg}", flush=True)
def ok(msg):   print(f"{GREEN}✅{NC} {msg}", flush=True)
def warn(msg): print(f"{YELLOW}⚠️ {NC} {msg}", flush=True)
def err(msg):
    print(f"{RED}❌{NC} {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


# ── venv 부트스트랩 ──────────────────────────────────────────────────────────
def bootstrap_venv():
    """venv가 없으면 생성하고 venv Python으로 재실행 (모든 플랫폼 지원)."""
    if IS_WINDOWS:
        venv_python = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
        venv_pip    = PROJECT_ROOT / ".venv" / "Scripts" / "pip.exe"
    else:
        venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
        venv_pip    = PROJECT_ROOT / ".venv" / "bin" / "pip"

    # 이미 올바른 venv 안에서 실행 중이면 스킵
    # sys.prefix를 사용 (sys.executable은 심볼릭 링크로 인해 오탐 가능)
    correct_venv = str(Path(sys.prefix).resolve()).startswith(
        str((PROJECT_ROOT / ".venv").resolve())
    )
    if correct_venv:
        return

    if not venv_python.exists():
        log("Python 가상환경 생성 중 (.venv/)...")
        subprocess.run([sys.executable, "-m", "venv", str(PROJECT_ROOT / ".venv")],
                       check=True)
        log("의존성 설치 중...")
        subprocess.run([str(venv_pip), "install", "-q", "-r",
                        str(PROJECT_ROOT / "requirements.txt")], check=True)
        ok("가상환경 준비됨")

    # venv Python으로 재실행
    if IS_WINDOWS:
        # Windows 에서는 os.execv 대신 subprocess 사용
        result = subprocess.run([str(venv_python)] + sys.argv)
        sys.exit(result.returncode)
    else:
        os.execv(str(venv_python), [str(venv_python)] + sys.argv)


# ── 오케스트레이터 확인 ──────────────────────────────────────────────────────
def check_orchestrator(url: str) -> bool:
    try:
        with urllib_req.urlopen(f"{url}/workers", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


# ── LAN IP 감지 ──────────────────────────────────────────────────────────────
def get_lan_ip() -> str:
    """인트라넷 LAN IP 자동 감지 (실제 패킷 전송 없음)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ── 포트 사용 확인 ────────────────────────────────────────────────────────────
def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


# ── 워커 프로세스 시작 ────────────────────────────────────────────────────────
def start_worker(team: str, port: int, orchestrator_url: str,
                 worker_host: str, device_name: str) -> subprocess.Popen:
    LOG_DIR.mkdir(exist_ok=True)
    log_file = LOG_DIR / f"{team}_worker.log"

    env = os.environ.copy()
    env.update({
        "ORCHESTRATOR_URL":  orchestrator_url,
        "WORKER_PORT":       str(port),
        "WORKER_HOST":       worker_host,
        "DEVICE_NAME":       device_name,
        "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY", ""),
        "PYTHONUNBUFFERED":  "1",
    })

    # Windows: CREATE_NO_WINDOW 플래그로 콘솔 창 숨김
    kwargs = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]

    with open(log_file, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(
            [sys.executable, "-m", f"pipeline.workers.{team}_worker"],
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=lf,
            stderr=subprocess.STDOUT,
            **kwargs,
        )
    return proc


# ── 등록 대기 ────────────────────────────────────────────────────────────────
def wait_for_registration(orchestrator_url: str, expected: int, timeout: int = 20) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib_req.urlopen(f"{orchestrator_url}/workers", timeout=3) as r:
                data = json.loads(r.read())
            healthy = sum(
                1 for v in data.values()
                if isinstance(v, dict) and v.get("healthy", 0) > 0
            )
            if healthy >= expected:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


# ── 클러스터 상태 출력 ────────────────────────────────────────────────────────
def print_cluster_status(orchestrator_url: str):
    try:
        with urllib_req.urlopen(f"{orchestrator_url}/workers", timeout=5) as r:
            data = json.loads(r.read())
        print("\n현재 클러스터 상태:")
        for team, info in sorted(data.items()):
            if isinstance(info, dict):
                h = info.get("healthy", 0)
                t = info.get("total", 0)
                s = "✅" if h > 0 else "❌"
                print(f"  {s} {team:<15}: {h}/{t} healthy")
    except Exception:
        warn("클러스터 상태를 가져올 수 없습니다")


# ── 메인 ─────────────────────────────────────────────────────────────────────
def main():
    bootstrap_venv()

    # 인수 파싱
    orchestrator_url = os.environ.get("ORCHESTRATOR_URL") or (sys.argv[1] if len(sys.argv) >= 2 else "")
    teams_arg        = sys.argv[2] if len(sys.argv) >= 3 else os.environ.get("TEAMS", "all")

    if not orchestrator_url:
        print(f"\n{BOLD}사용법:{NC} python scripts/join.py <오케스트레이터-URL> [팀목록]")
        print()
        print("  python scripts/join.py http://192.168.1.100:4001")
        print("  python scripts/join.py http://192.168.1.100:4001 planner,implementer")
        print()
        sys.exit(1)

    teams = ALL_TEAMS if teams_arg == "all" else [t.strip() for t in teams_arg.split(",")]
    unknown = [t for t in teams if t not in TEAM_PORTS]
    if unknown:
        err(f"알 수 없는 팀: {unknown}\n  유효한 팀: {ALL_TEAMS}")

    device_name = os.environ.get("DEVICE_NAME", socket.gethostname())
    os_info = f"{platform.system()} {platform.machine()}"

    print(f"\n{BOLD}══════════════════════════════════════════{NC}")
    print(f"{BOLD}  🌐 인트라넷 클러스터 참여{NC}")
    print(f"{BOLD}  플랫폼: {os_info}{NC}")
    print(f"{BOLD}══════════════════════════════════════════{NC}\n")

    # 오케스트레이터 연결 확인
    log(f"오케스트레이터 연결 확인: {orchestrator_url}")
    if not check_orchestrator(orchestrator_url):
        err(
            f"오케스트레이터에 연결할 수 없습니다: {orchestrator_url}\n"
            "  - 오케스트레이터가 실행 중인지 확인하세요\n"
            "  - 방화벽에서 포트 4001 이 열려 있는지 확인하세요\n"
            "  - 같은 네트워크(인트라넷/VPN)인지 확인하세요"
        )
    ok("오케스트레이터 연결됨")

    # 의존성 확인
    try:
        import aiohttp  # noqa: F401
        ok("의존성 확인됨")
    except ImportError:
        log("의존성 설치 중...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "-r",
             str(PROJECT_ROOT / "requirements.txt")],
            check=True,
        )
        ok("의존성 설치됨")

    # LAN IP 감지
    worker_host = os.environ.get("WORKER_HOST") or get_lan_ip()
    log(f"이 머신: {device_name} ({worker_host}) [{os_info}]")

    # 기존 PID 파일 확인
    if PID_FILE.exists():
        warn("이미 실행 중인 워커 PID 파일이 있습니다.")
        try:
            answer = input("계속 진행하시겠습니까? (y/N): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != "y":
            err("취소됨 (leave.py 를 먼저 실행하세요)")
        PID_FILE.unlink()

    # 워커 시작
    print()
    log("워커 시작 중...")
    print()

    started = []
    for team in teams:
        port = TEAM_PORTS[team]
        if is_port_in_use(port):
            warn(f"  포트 {port} 이미 사용 중 — {team} 건너뜀")
            continue

        proc = start_worker(team, port, orchestrator_url, worker_host, device_name)
        started.append({"team": team, "port": port, "pid": proc.pid})
        print(f"  {team:<15} PID={proc.pid:<7} 포트={port} → logs/{team}_worker.log")

    if not started:
        err("시작된 워커가 없습니다. 포트 충돌을 확인하세요.")

    # PID 파일 저장
    PID_FILE.write_text(json.dumps({
        "orchestrator_url": orchestrator_url,
        "device_name":      device_name,
        "platform":         platform.system(),
        "arch":             platform.machine(),
        "workers":          started,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # 등록 대기
    print()
    log("오케스트레이터 등록 대기 중 (최대 20초)...")
    registered = wait_for_registration(orchestrator_url, len(started))

    # 클러스터 상태
    print_cluster_status(orchestrator_url)
    print()

    if registered:
        ok("클러스터 참여 완료!")
    else:
        warn("일부 워커가 아직 등록되지 않았습니다. 잠시 후 다시 확인하세요.")

    print()
    print(f"  종료:  {YELLOW}python scripts/leave.py{NC}")
    if not IS_WINDOWS:
        print(f"  로그:  {YELLOW}tail -f logs/<team>_worker.log{NC}")
    else:
        print(f"  로그:  {YELLOW}Get-Content logs\\<team>_worker.log -Wait{NC}  (PowerShell)")
    print(f"  상태:  {YELLOW}curl {orchestrator_url}/workers{NC}")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n취소됨")
        sys.exit(0)
