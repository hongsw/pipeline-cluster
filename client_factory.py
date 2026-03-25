"""
client_factory.py — AsyncAnthropic 클라이언트 생성 및 재시도 래퍼
"""
from __future__ import annotations
import asyncio
import logging
import time

import anthropic

import config

logger = logging.getLogger(__name__)


def build_async_client() -> anthropic.AsyncAnthropic:
    if not config.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY 환경 변수가 설정되지 않았습니다.")
    return anthropic.AsyncAnthropic(
        api_key=config.ANTHROPIC_API_KEY,
        timeout=config.REQUEST_TIMEOUT,
        max_retries=0,  # 재시도는 아래 call_with_retry에서 직접 관리
    )


async def call_with_retry(
    client: anthropic.AsyncAnthropic,
    *,
    model: str,
    system: str,
    messages: list[dict],
    max_tokens: int = config.MAX_TOKENS_PER_CALL,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    thinking: dict | None = None,
) -> anthropic.types.Message:
    """
    SDK 호출 + 지수 백오프 재시도
    - RateLimitError    → 재시도 (최대 max_attempts)
    - APITimeoutError   → 재시도
    - APIConnectionError→ 재시도
    - 나머지 4xx        → 즉시 재발생
    """
    kwargs: dict = dict(
        model=model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
    )
    if thinking:
        kwargs["thinking"] = thinking

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            t0 = time.monotonic()
            msg = await client.messages.create(**kwargs)
            elapsed = time.monotonic() - t0
            logger.debug("API 호출 성공 (%.1fs, 시도 %d/%d)", elapsed, attempt, max_attempts)
            return msg

        except anthropic.RateLimitError as e:
            last_exc = e
            delay = base_delay * (2 ** (attempt - 1))
            retry_after = float(e.response.headers.get("retry-after", delay))
            logger.warning("Rate limit. %.1fs 후 재시도 (%d/%d)", retry_after, attempt, max_attempts)
            await asyncio.sleep(retry_after)

        except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
            last_exc = e
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning("%s. %.1fs 후 재시도 (%d/%d)", type(e).__name__, delay, attempt, max_attempts)
            await asyncio.sleep(delay)

        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                last_exc = e
                delay = base_delay * (2 ** (attempt - 1))
                logger.warning("서버 오류 %d. %.1fs 후 재시도 (%d/%d)", e.status_code, delay, attempt, max_attempts)
                await asyncio.sleep(delay)
            else:
                raise  # 4xx (bad request 등) 즉시 재발생

    raise last_exc  # type: ignore[misc]
