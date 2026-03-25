"""
types.py — 시스템 전체 공유 데이터 구조
모든 모듈이 여기서 임포트함. 순환 의존성 없음.
"""
from __future__ import annotations
import enum
from dataclasses import dataclass, field
from typing import Optional


class TaskStatus(enum.Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    SOLVED    = "solved"
    BLOCKED   = "blocked"
    ESCALATED = "escalated"
    FAILED    = "failed"


class UnstuckStrategy(enum.Enum):
    REPHRASE       = "rephrase"        # 전략1: 질문 재표현
    DECOMPOSE      = "decompose"       # 전략2: 더 작은 문제로 분해
    CONTEXT_INJECT = "context_inject"  # 전략3: 전체 세션 발견물 주입
    ESCALATE       = "escalate"        # 전략4: 상위 모델로 에스컬레이션


class ReflectionVerdict(enum.Enum):
    SOLVED  = "solved"
    PARTIAL = "partial"
    BLOCKED = "blocked"


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens + other.cache_read_input_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens + other.cache_creation_input_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
            estimated_cost_usd=self.estimated_cost_usd + other.estimated_cost_usd,
        )


@dataclass
class ResearchTask:
    task_id: str
    query: str
    session_id: str
    assigned_agent_id: str
    status: TaskStatus = TaskStatus.PENDING
    depth: int = 0
    parent_task_id: Optional[str] = None
    result: Optional[str] = None
    reflection_notes: str = ""
    iterations: int = 0
    created_at: str = ""
    updated_at: str = ""


@dataclass
class AgentResult:
    agent_id: str
    task_id: str
    raw_response: str
    usage: TokenUsage
    stop_reason: str
    is_solved: bool
    is_blocked: bool
    tags_found: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0


@dataclass
class UnstuckAttempt:
    strategy: UnstuckStrategy
    original_task_id: str
    attempt_number: int
    modified_query: str
    injected_context: Optional[str] = None
    result: Optional[AgentResult] = None
    success: bool = False


@dataclass
class SessionState:
    session_id: str
    research_goal: str
    tasks: list[ResearchTask] = field(default_factory=list)
    global_findings: list[str] = field(default_factory=list)
    final_synthesis: str = ""
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    started_at: str = ""
    completed_at: Optional[str] = None
    escalation_count: int = 0
    stuck_count: int = 0
