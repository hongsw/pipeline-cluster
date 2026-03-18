#!/usr/bin/env python3
"""
파이프라인 클러스터 이탈 스크립트 — 크로스플랫폼
macOS · Linux · Windows · Raspberry Pi 지원

사용법:
    python scripts/leave.py
"""

import sys
import os
import json
import platform
import subprocess
from pathlib import Path

SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
PID_FILE     = PROJECT_ROOT / ".worker_pids.json"

IS_WINDOWS = platform.system() == "Windows"


def _kill_pid(pid: int) -> bool:
    """플랫폼에 맞는 프로세스 종료."""
    if IS_WINDOWS:
        result = subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            capture_output=True,
        )
        return result.returncode == 0
    else:
        import signal
        try:
            os.kill(pid, signal.SIGTERM)
            return True
        except (ProcessLookupError, PermissionError):
            return False


def _force_kill_by_name():
    """PID 파일 없을 때 프로세스 이름으로 강제 종료."""
    if IS_WINDOWS:
        # Windows: 파이프라인 워커 프로세스 종료
        result = subprocess.run(
            ["wmic", "process", "where",
             "CommandLine like '%pipeline.workers%'", "delete"],
            capture_output=True,
        )
        found = result.returncode == 0
    else:
        result = subprocess.run(
            ["pkill", "-f", "pipeline.workers"],
            capture_output=True,
        )
        found = result.returncode == 0

    if found:
        print("  ✅ pipeline.workers 프로세스 종료됨")
    else:
        print("  ℹ️  실행 중인 워커 프로세스를 찾을 수 없습니다")


def main():
    print("\n🛑 파이프라인 워커 종료 중...\n")

    if not PID_FILE.exists():
        print("⚠️  PID 파일을 찾을 수 없습니다 (.worker_pids.json)")
        print("   프로세스 이름으로 직접 종료를 시도합니다...\n")
        _force_kill_by_name()
        print()
        return

    try:
        data = json.loads(PID_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"⚠️  PID 파일 읽기 실패: {e}")
        PID_FILE.unlink(missing_ok=True)
        return

    orch      = data.get("orchestrator_url", "")
    plat      = data.get("platform", "")
    arch      = data.get("arch", "")
    workers   = data.get("workers", [])

    print(f"  오케스트레이터: {orch}")
    print(f"  플랫폼:         {plat} {arch}")
    print(f"  워커 수:        {len(workers)}개\n")

    for w in workers:
        team = w.get("team", "?")
        pid  = w.get("pid")

        if pid is None:
            continue

        success = _kill_pid(pid)
        status  = "종료됨" if success else "이미 종료됨"
        print(f"  {status}: {team:<15} (PID {pid})")

    PID_FILE.unlink(missing_ok=True)

    print("\n✅ 모든 워커 종료됨")

    if orch:
        print(f"\n  TTL(90초) 후 오케스트레이터에서 자동 등록 해제됩니다.")
        print(f"  상태 확인: curl {orch}/workers\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n취소됨")
        sys.exit(0)
