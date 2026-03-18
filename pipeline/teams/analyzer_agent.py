"""
analyzer_agent.py — 효과팀: 파이프라인 성과 수치 분석
순수 계산 로직 (LLM 불필요)
"""
from __future__ import annotations
import time

from pipeline.pipeline_types import AnalysisResult, PipelineMetrics, PipelineTrace, TeamMetrics


class AnalyzerAgent:
    async def analyze(self, trace: PipelineTrace, session_id: str) -> AnalysisResult:
        t0 = time.monotonic()

        plan = trace.plan or {}
        impl = trace.implement or {}
        val = trace.validate or {}
        demo = trace.demo or {}

        total_duration = (
            plan.get("duration_seconds", 0)
            + impl.get("duration_seconds", 0)
            + val.get("duration_seconds", 0)
            + demo.get("duration_seconds", 0)
        )
        total_tasks = impl.get("results_count", 0)
        solved_count = impl.get("solved_count", total_tasks)
        success_rate = round(solved_count / total_tasks, 3) if total_tasks else 1.0
        avg_quality = round(val.get("overall_quality_score", 0.0), 3)

        # 병목 감지
        stage_durations = {
            "planner": plan.get("duration_seconds", 0),
            "implementer": impl.get("duration_seconds", 0),
            "validator": val.get("duration_seconds", 0),
            "demo": demo.get("duration_seconds", 0),
        }
        bottlenecks = []
        if total_duration > 0:
            slowest = max(stage_durations, key=stage_durations.get)
            ratio = stage_durations[slowest] / total_duration
            if ratio > 0.4:
                pct = int(ratio * 100)
                bottlenecks.append(f"{slowest} 팀이 전체 시간의 {pct}%를 차지 ({stage_durations[slowest]:.2f}s)")

        # 권고사항
        recommendations = []
        if total_tasks > 5:
            recommendations.append("서브태스크가 많을 경우 기획팀 subtask 수 제한 권장 (≤5)")
        if avg_quality < 0.7:
            recommendations.append("품질 점수가 낮습니다. 구현팀 프롬프트 개선을 검토하세요")
        if not recommendations:
            recommendations.append("파이프라인이 효율적으로 동작했습니다. 현재 설정 유지 권장")

        return AnalysisResult(
            session_id=session_id,
            pipeline_metrics=PipelineMetrics(
                total_duration_seconds=round(total_duration, 3),
                total_tasks=total_tasks,
                success_rate=success_rate,
                average_quality_score=avg_quality,
            ),
            team_performance={
                "planner": {"duration_seconds": plan.get("duration_seconds", 0), "subtasks_generated": plan.get("subtasks_count", 0)},
                "implementer": {"duration_seconds": impl.get("duration_seconds", 0), "parallelism_factor": total_tasks},
                "validator": {"duration_seconds": val.get("duration_seconds", 0), "pass_rate": success_rate},
                "demo": {"duration_seconds": demo.get("duration_seconds", 0)},
            },
            bottlenecks=bottlenecks,
            recommendations=recommendations,
            mode="computed",
            duration_seconds=round(time.monotonic() - t0, 4),
        )
