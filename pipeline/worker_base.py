"""
worker_base.py — 분산 Python 워커 공통 베이스
각 팀 워커가 이 클래스를 상속하여 오케스트레이터에 자신을 등록하고 heartbeat를 보낸다.
"""
from __future__ import annotations
import asyncio
import json
import logging
import os
import socket
import time
import uuid
from abc import ABC, abstractmethod
from typing import Optional

import aiohttp
from aiohttp import web

logger = logging.getLogger(__name__)


class WorkerBase(ABC):
    """
    분산 에이전트 워커 베이스 클래스.
    - 시작 시 오케스트레이터에 /register POST
    - 30초마다 /heartbeat POST
    - /health GET 엔드포인트 제공
    """

    def __init__(self, team: str):
        self.team = team
        self.port = int(os.environ.get("WORKER_PORT", self._default_port()))
        self.worker_id = f"worker-{team}-{uuid.uuid4().hex[:6]}"
        self.orchestrator_url = os.environ.get(
            "ORCHESTRATOR_URL", "http://localhost:4001"
        )
        self.worker_host = os.environ.get("WORKER_HOST", self._detect_host())
        self.device_name = os.environ.get("DEVICE_NAME", socket.gethostname())
        self._registered = False

    def _default_port(self) -> int:
        """팀별 기본 포트"""
        defaults = {
            "planner": 5001,
            "implementer": 5002,
            "validator": 5003,
            "demo": 5004,
            "analyzer": 5005,
        }
        return defaults.get(self.team, 5000)

    def _detect_host(self) -> str:
        """로컬 네트워크 IP 자동 감지"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    # ── 등록 & Heartbeat ─────────────────────────────────────────────────

    def _register_sync(self) -> bool:
        """동기 등록 (시작 시 1회, 재시도 포함)"""
        import urllib.request
        import urllib.error

        payload = json.dumps({
            "worker_id": self.worker_id,
            "team": self.team,
            "host": self.worker_host,
            "port": self.port,
            "capabilities": [self.team],
            "device_name": self.device_name,
        }).encode()

        url = f"{self.orchestrator_url}/register"
        for attempt in range(1, 6):
            try:
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read())
                    logger.info(
                        f"[{self.team}] 오케스트레이터 등록 완료: {body}"
                    )
                    self._registered = True
                    return True
            except Exception as e:
                logger.warning(
                    f"[{self.team}] 등록 시도 {attempt}/5 실패: {e}"
                )
                if attempt < 5:
                    time.sleep(3)

        logger.warning(
            f"[{self.team}] 오케스트레이터 등록 실패 — 단독 모드로 실행"
        )
        return False

    async def _heartbeat_loop(self):
        """30초마다 오케스트레이터에 heartbeat POST"""
        import urllib.request

        payload = json.dumps({"worker_id": self.worker_id}).encode()
        url = f"{self.orchestrator_url}/heartbeat"

        while True:
            await asyncio.sleep(30)
            try:
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5):
                    pass
                logger.debug(f"[{self.team}] heartbeat OK")
            except Exception as e:
                logger.debug(f"[{self.team}] heartbeat 실패: {e}")

    # ── HTTP 엔드포인트 ──────────────────────────────────────────────────

    async def handle_health(self, request: web.Request) -> web.Response:
        return web.Response(
            content_type="application/json",
            text=json.dumps({
                "status": "ok",
                "team": self.team,
                "worker_id": self.worker_id,
                "device_name": self.device_name,
                "port": self.port,
                "registered": self._registered,
            }),
        )

    @abstractmethod
    def build_routes(self, router: web.RouteTableDef) -> None:
        """서브클래스에서 팀별 라우트 추가"""
        ...

    # ── 실행 ─────────────────────────────────────────────────────────────

    async def run(self):
        """워커 서버 시작"""
        # 등록 먼저 (동기, 재시도 포함)
        self._register_sync()

        app = web.Application()
        app.router.add_get("/health", self.handle_health)
        self.build_routes(app.router)

        # Heartbeat 백그라운드 태스크
        asyncio.create_task(self._heartbeat_loop())

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", self.port)
        await site.start()

        print(
            f"\n🤖 [{self.team.upper()} WORKER] {self.device_name} "
            f"running on http://0.0.0.0:{self.port}"
        )
        print(f"   worker_id: {self.worker_id}")
        print(f"   orchestrator: {self.orchestrator_url}")
        print(f"   registered: {self._registered}\n")

        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, asyncio.CancelledError):
            print(f"\n[{self.team}] 종료 중...")
        finally:
            await runner.cleanup()
