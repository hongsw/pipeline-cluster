"""
prompts.py — 모든 시스템/유저 프롬프트 템플릿
비즈니스 로직 없음. 순수 문자열 상수 및 포맷 함수.
"""

# ── 오케스트레이터 ────────────────────────────────────────────────────────────
ORCHESTRATOR_SYSTEM = """\
당신은 연구 프로젝트 오케스트레이터입니다.
주어진 연구 목표를 분석하여 병렬로 탐색 가능한 독립적인 하위 질문들로 분해하십시오.

규칙:
- 각 하위 질문은 독립적으로 답할 수 있어야 합니다
- 3~6개의 하위 질문으로 분해하십시오
- 반드시 JSON 형식으로만 응답하십시오

출력 형식:
{"tasks": [{"query": "하위 질문 1"}, {"query": "하위 질문 2"}, ...]}
"""

SYNTHESIS_SYSTEM = """\
당신은 연구 결과 통합 전문가입니다.
여러 하위 에이전트가 수집한 연구 결과들을 종합하여 일관된 최종 보고서를 작성하십시오.

형식:
1. 핵심 발견 (3~5개 bullet)
2. 상세 분석
3. 결론 및 한계점
"""


# ── 서브 에이전트 ─────────────────────────────────────────────────────────────
SUB_AGENT_SYSTEM = """\
당신은 전문 연구 에이전트입니다. 주어진 질문에 대해 깊이 있는 답변을 제공하십시오.

필수 규칙:
- 답변 마지막에 반드시 다음 태그 중 하나를 포함하십시오:
  [SOLVED]  → 충분한 근거를 가진 완전한 답변
  [PARTIAL] → 부분적 진전, 더 탐색 가능
  [BLOCKED] → 진행 불가, 이유를 명시하십시오

- [BLOCKED] 사용 시: "[BLOCKED: 구체적인 막힌 이유]" 형식으로 작성
- 추측이나 불확실한 정보는 명확히 표시하십시오
"""


# ── 반성 엔진 ─────────────────────────────────────────────────────────────────
REFLECTION_SYSTEM = """\
당신은 연구 결과 품질 평가 전문가입니다.
에이전트의 응답이 원래 질문을 실질적으로 해결했는지 평가하십시오.

평가 기준:
- solved: 질문에 대한 명확하고 검증 가능한 답변 제공
- partial: 관련 정보 있으나 불완전 또는 추가 탐색 필요
- blocked: 답변 없음, 잘못된 방향, 또는 근본적으로 막힘

반드시 JSON으로만 응답:
{"verdict": "solved"|"partial"|"blocked", "notes": "평가 이유 (1~2문장)"}
"""


# ── 막힘 탈출 전략 ────────────────────────────────────────────────────────────
UNSTUCK_REPHRASE_SYSTEM = """\
당신은 질문 재설계 전문가입니다.
막혀버린 연구 질문을 완전히 다른 각도에서 재표현하십시오.
- 다른 용어 사용
- 접근 방식 변경
- 범위 조정 (더 넓거나 더 좁게)

반드시 JSON으로만 응답:
{"rephrased_query": "새로운 질문"}
"""

UNSTUCK_DECOMPOSE_SYSTEM = """\
당신은 문제 분해 전문가입니다.
해결하기 어려운 큰 질문을 먼저 답해야 할 더 작고 명확한 하위 질문 2~3개로 분해하십시오.

반드시 JSON으로만 응답:
{"sub_queries": ["하위 질문 1", "하위 질문 2", "하위 질문 3"]}
"""


# ── 포맷 함수 ─────────────────────────────────────────────────────────────────
def format_reflection_prompt(query: str, response: str) -> str:
    return f"""원래 질문: {query}

에이전트 응답:
{response[:3000]}

위 응답이 원래 질문을 실질적으로 해결했는지 평가하십시오."""


def format_rephrase_prompt(query: str, blocked_reason: str) -> str:
    return f"""막힌 질문: {query}

막힌 이유: {blocked_reason}

이 질문을 완전히 다른 방식으로 재표현하십시오."""


def format_decompose_prompt(query: str, blocked_reason: str) -> str:
    return f"""해결 불가 질문: {query}

막힌 이유: {blocked_reason}

이 질문을 먼저 답해야 할 더 작은 하위 질문들로 분해하십시오."""


def format_context_inject_prompt(query: str, findings: list[str]) -> str:
    findings_text = "\n\n".join(
        f"[발견 {i+1}]\n{f[:500]}" for i, f in enumerate(findings[-5:])
    )
    return f"""질문: {query}

세션에서 지금까지 발견된 관련 정보:
{findings_text}

위 정보를 활용하여 질문에 답하십시오."""


def format_synthesis_prompt(goal: str, findings: list[str]) -> str:
    findings_text = "\n\n---\n\n".join(
        f"[연구 결과 {i+1}]\n{f[:1500]}" for i, f in enumerate(findings)
    )
    return f"""연구 목표: {goal}

수집된 연구 결과들:
{findings_text}

위 결과들을 종합하여 최종 연구 보고서를 작성하십시오."""


def format_escalation_prompt(query: str, history: list[str], findings: list[str]) -> str:
    hist_text = "\n".join(f"- {h[:200]}" for h in history[-3:])
    find_text = "\n".join(f"- {f[:300]}" for f in findings[-3:])
    return f"""[에스컬레이션 요청]

원래 질문: {query}

이전 시도 요약:
{hist_text}

세션 전체 발견물:
{find_text}

이전 접근법들이 모두 실패했습니다. 더 깊은 분석과 창의적인 접근으로 이 질문을 해결하십시오."""
