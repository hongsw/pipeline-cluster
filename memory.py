"""
memory.py — 세션 상태 영속 저장 (JSON 파일 기반)
원자적 쓰기로 충돌 방지, asyncio.to_thread로 블로킹 I/O 처리
"""
from __future__ import annotations
import asyncio
import dataclasses
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import config
from agent_types import (
    SessionState, ResearchTask, TaskStatus, TokenUsage
)

logger = logging.getLogger(__name__)


class MemoryStore:
    def __init__(self, session_id: str, memory_dir: Path = config.MEMORY_DIR):
        self.session_id = session_id
        self._path = memory_dir / f"session_{session_id}.json"
        self._lock = asyncio.Lock()

    # ── 세션 로드/저장 ────────────────────────────────────────────────────────
    async def load_session(self) -> Optional[SessionState]:
        if not self._path.exists():
            return None
        async with self._lock:
            data = await asyncio.to_thread(self._read_json)
        return self._deserialize(data)

    async def save_session(self, state: SessionState) -> None:
        async with self._lock:
            await asyncio.to_thread(self._atomic_write, self._serialize(state))
        logger.debug("세션 저장: %s", self.session_id)

    # ── 부분 업데이트 ─────────────────────────────────────────────────────────
    async def update_task(self, task: ResearchTask) -> None:
        async with self._lock:
            data = await asyncio.to_thread(self._read_json)
        state = self._deserialize(data)
        for i, t in enumerate(state.tasks):
            if t.task_id == task.task_id:
                task.updated_at = _now()
                state.tasks[i] = task
                break
        else:
            task.updated_at = _now()
            state.tasks.append(task)
        async with self._lock:
            await asyncio.to_thread(self._atomic_write, self._serialize(state))

    async def append_finding(self, finding: str) -> None:
        async with self._lock:
            data = await asyncio.to_thread(self._read_json)
        state = self._deserialize(data)
        state.global_findings.append(finding)
        async with self._lock:
            await asyncio.to_thread(self._atomic_write, self._serialize(state))

    async def get_all_findings(self) -> list[str]:
        if not self._path.exists():
            return []
        async with self._lock:
            data = await asyncio.to_thread(self._read_json)
        return data.get("global_findings", [])

    async def increment_stuck(self) -> None:
        async with self._lock:
            data = await asyncio.to_thread(self._read_json)
        state = self._deserialize(data)
        state.stuck_count += 1
        async with self._lock:
            await asyncio.to_thread(self._atomic_write, self._serialize(state))

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────────────
    def _read_json(self) -> dict:
        with open(self._path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _atomic_write(self, data: dict) -> None:
        tmp = self._path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self._path)  # POSIX 원자적 교체

    def _serialize(self, state: SessionState) -> dict:
        d = dataclasses.asdict(state)
        # enum → 문자열 변환
        for task in d.get("tasks", []):
            task["status"] = task["status"].value if hasattr(task["status"], "value") else task["status"]
        return d

    def _deserialize(self, data: dict) -> SessionState:
        tasks = [
            ResearchTask(
                task_id=t["task_id"],
                query=t["query"],
                session_id=t["session_id"],
                assigned_agent_id=t["assigned_agent_id"],
                status=TaskStatus(t["status"]),
                depth=t.get("depth", 0),
                parent_task_id=t.get("parent_task_id"),
                result=t.get("result"),
                reflection_notes=t.get("reflection_notes", ""),
                iterations=t.get("iterations", 0),
                created_at=t.get("created_at", ""),
                updated_at=t.get("updated_at", ""),
            )
            for t in data.get("tasks", [])
        ]
        return SessionState(
            session_id=data["session_id"],
            research_goal=data["research_goal"],
            tasks=tasks,
            global_findings=data.get("global_findings", []),
            final_synthesis=data.get("final_synthesis", ""),
            total_cost_usd=data.get("total_cost_usd", 0.0),
            total_tokens=data.get("total_tokens", 0),
            started_at=data.get("started_at", ""),
            completed_at=data.get("completed_at"),
            escalation_count=data.get("escalation_count", 0),
            stuck_count=data.get("stuck_count", 0),
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
