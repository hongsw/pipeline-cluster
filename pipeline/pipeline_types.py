"""
pipeline_types.py — 파이프라인 전용 데이터 구조
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SubTask:
    task_id: str
    description: str
    priority: int = 1


@dataclass
class PlanResult:
    session_id: str
    goal: str
    subtasks: list[SubTask]
    mode: str = "mock"
    duration_seconds: float = 0.0


@dataclass
class SingleImplResult:
    task_id: str
    output: str
    status: str = "solved"  # solved | failed
    duration_seconds: float = 0.0


@dataclass
class ImplResult:
    session_id: str
    results: list[SingleImplResult]
    mode: str = "mock"
    duration_seconds: float = 0.0


@dataclass
class SingleValidation:
    task_id: str
    passed: bool
    score: float
    feedback: str


@dataclass
class ValidResult:
    session_id: str
    validations: list[SingleValidation]
    overall_quality_score: float
    retry_tasks: list[str]  # task_ids to retry
    mode: str = "mock"
    duration_seconds: float = 0.0


@dataclass
class DemoResult:
    session_id: str
    summary: str
    highlights: list[str]
    demo_output: str
    mode: str = "mock"
    duration_seconds: float = 0.0


@dataclass
class TeamMetrics:
    duration_seconds: float
    extra: dict = field(default_factory=dict)


@dataclass
class PipelineMetrics:
    total_duration_seconds: float
    total_tasks: int
    success_rate: float
    average_quality_score: float


@dataclass
class AnalysisResult:
    session_id: str
    pipeline_metrics: PipelineMetrics
    team_performance: dict  # team_name -> TeamMetrics dict
    bottlenecks: list[str]
    recommendations: list[str]
    mode: str = "mock"
    duration_seconds: float = 0.0


@dataclass
class PipelineTrace:
    """파이프라인 전체 실행 기록 - AnalyzerAgent에 전달"""
    session_id: str
    goal: str
    plan: Optional[dict] = None
    implement: Optional[dict] = None
    validate: Optional[dict] = None
    demo: Optional[dict] = None
    started_at: str = ""
    completed_at: str = ""
