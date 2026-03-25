"""
H1 검증: ResearchTask JSON 직렬화/역직렬화
성공 기준: 모든 필드 왕복 일치
"""
import json
from dataclasses import asdict
from agent_types import ResearchTask, TaskStatus


def serialize(task: ResearchTask) -> str:
    d = asdict(task)
    d["status"] = task.status.value  # Enum → str
    return json.dumps(d)


def deserialize(json_str: str) -> ResearchTask:
    d = json.loads(json_str)
    d["status"] = TaskStatus(d["status"])  # str → Enum
    return ResearchTask(**d)


def main():
    original = ResearchTask(
        task_id="task-001",
        query="What is the capital of France?",
        session_id="sess-abc",
        assigned_agent_id="agent-1",
        status=TaskStatus.RUNNING,
        depth=1,
        parent_task_id=None,
        result="Paris",
        reflection_notes="Straightforward factual question.",
        iterations=2,
        created_at="2026-03-15T00:00:00Z",
        updated_at="2026-03-15T00:01:00Z",
    )

    json_str = serialize(original)
    print(f"[H1] Serialized JSON:\n{json_str}\n")

    restored = deserialize(json_str)
    print(f"[H1] Restored task: {restored}\n")

    # 필드별 비교
    failures = []
    for field_name in original.__dataclass_fields__:
        orig_val = getattr(original, field_name)
        rest_val = getattr(restored, field_name)
        if orig_val != rest_val:
            failures.append(f"  MISMATCH [{field_name}]: {orig_val!r} != {rest_val!r}")

    if failures:
        print("❌ H1 FAILED:")
        for f in failures:
            print(f)
    else:
        print("✅ H1 PASSED: 모든 필드 왕복 일치")


if __name__ == "__main__":
    main()
