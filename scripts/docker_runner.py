"""
docker_runner.py — Docker 컨테이너에서 실행되는 파이프라인 트리거 스크립트.
1. 오케스트레이터(/workers) 폴링 → 5개 팀 모두 healthy 확인
2. POST /run 으로 파이프라인 실행
3. 결과 출력
"""
import json
import sys
import time
import urllib.error
import urllib.request

ORCHESTRATOR = "http://orchestrator:4001"
TEAMS = ["planner", "implementer", "validator", "demo", "analyzer"]
GOAL = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "도커 기반 분산 멀티에이전트 파이프라인 검증"

def check_workers():
    try:
        with urllib.request.urlopen(f"{ORCHESTRATOR}/workers", timeout=3) as r:
            data = json.loads(r.read())
        return all(data.get(t, {}).get("healthy", 0) > 0 for t in TEAMS)
    except Exception:
        return False

def main():
    print(f"\n🎯 목표: {GOAL}")
    print("⏳ 모든 워커가 등록될 때까지 대기 중...\n")

    for i in range(60):  # 최대 3분 대기
        if check_workers():
            print(f"✅ 5개 팀 모두 등록 완료!\n")
            break
        sys.stdout.write(f"\r   [{i*3:3d}s] 워커 대기 중...")
        sys.stdout.flush()
        time.sleep(3)
    else:
        print("\n❌ 타임아웃 — 워커가 충분히 등록되지 않았습니다.")
        sys.exit(1)

    print(f"🚀 파이프라인 실행 중 (오케스트레이터 로그를 함께 확인하세요)...\n")
    payload = json.dumps({"goal": GOAL}).encode()
    req = urllib.request.Request(
        f"{ORCHESTRATOR}/run",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            result = json.loads(r.read())
            print(f"\n✅ 파이프라인 완료!")
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"\n❌ 파이프라인 실패: {e.code} {body}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 오류: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
