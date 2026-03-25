"""
config.py — 환경 변수 및 상수 관리
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── API ─────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY: str = os.environ.get("ANTHROPIC_API_KEY", "")

# ── 모델 ─────────────────────────────────────────────────────────────────────
DEFAULT_MODEL: str      = os.environ.get("DEFAULT_MODEL", "claude-sonnet-4-6")
ORCHESTRATOR_MODEL: str = os.environ.get("ORCHESTRATOR_MODEL", "claude-opus-4-6")

# ── 실행 제한 ────────────────────────────────────────────────────────────────
MAX_PARALLEL_AGENTS: int       = int(os.environ.get("MAX_PARALLEL_AGENTS", "5"))
MAX_REFLECTION_ITERATIONS: int = int(os.environ.get("MAX_REFLECTION_ITERATIONS", "3"))
MAX_UNSTUCK_ATTEMPTS: int      = 4   # 전략 수와 동일
MAX_ESCALATION_DEPTH: int      = 2
MAX_TOKENS_PER_CALL: int       = 4096
REQUEST_TIMEOUT: float         = 120.0

# ── 태그 ─────────────────────────────────────────────────────────────────────
SOLVED_TAG  = "[SOLVED]"
BLOCKED_TAG = "[BLOCKED]"
PARTIAL_TAG = "[PARTIAL]"

# ── 경로 ─────────────────────────────────────────────────────────────────────
MEMORY_DIR: Path = Path(__file__).parent / "memory"
MEMORY_DIR.mkdir(exist_ok=True)

# ── 가격표 (USD / 1M 토큰) ────────────────────────────────────────────────────
PRICING_TABLE: dict[str, dict[str, float]] = {
    "claude-opus-4-6": {
        "input": 5.00,
        "output": 25.00,
        "cache_read": 0.50,       # input의 10%
        "cache_creation": 6.25,   # input의 125%
    },
    "claude-sonnet-4-6": {
        "input": 3.00,
        "output": 15.00,
        "cache_read": 0.30,
        "cache_creation": 3.75,
    },
    "claude-haiku-4-5": {
        "input": 1.00,
        "output": 5.00,
        "cache_read": 0.10,
        "cache_creation": 1.25,
    },
}
