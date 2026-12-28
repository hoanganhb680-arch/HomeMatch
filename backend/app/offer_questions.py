"""Read-only listing questions. Only the question is routed by the model."""

import asyncio
import logging
import os
import time
from typing import Literal
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from . import research_intelligence
from .chat_middleware import MIN_RETRY_SECONDS, RETRY_DELAY_SECONDS, header_window
from .chat_model import GEMINI_COOLDOWN_SECONDS, gemini_retry_delay
from .research_intelligence import MODEL_ATTEMPT_SECONDS

logger = logging.getLogger(__name__)
Topic = Literal["cost", "location", "details", "availability", "match"]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    offer_id: str | None = Field(default=None, min_length=1, max_length=256)
    url: str = Field(min_length=1, max_length=4096)
    question: str = Field(min_length=1, max_length=500)


class Topics(BaseModel):
    topics: list[Topic] = Field(max_length=5)


def resolve_offer(research, owner, job_id, body):
    receipt = research.get(owner, job_id)
    leads = (receipt.get("report") or {}).get("leads", [])
    matches = [
        lead for lead in leads if lead.get("offer_id") == body.offer_id and lead["url"] == body.url
    ]
    if receipt["status"] != "COMPLETED" or len(matches) != 1:
        raise HTTPException(409, "Tin không còn trong kết quả hiện tại.")
    return receipt["versions"], matches[0]


def _header_timer(timer, deadline, metrics):
    """Reserve one replay until headers arrive. Body reads use the original deadline."""

    def update(started):
        if timer.expired():
            return
        now = asyncio.get_running_loop().time()
        window = header_window(deadline - now) if started else None
        if window is not None:
            metrics["header_window_ms"] = round(window * 1000)
        timer.reschedule(None if window is None else now + window)

    return update


def mount_questions(app, research, principal, settings):
    available_after = 0.0

    @app.post("/v1/research/jobs/{job_id}/question")
    async def question(
        job_id: UUID, body: Question, request: Request, owner: str = Depends(principal)
    ):
        nonlocal available_after
        args = research, owner, str(job_id), body
        snapshot = await run_in_threadpool(resolve_offer, *args)
        if research_intelligence.sensitive(body.question):
            raise HTTPException(422, "Không gửi thông tin liên hệ hoặc liên kết.")
        if (
            settings.model_mode != "live"
            or settings.model_provider != "gemini"
            or not os.getenv("GEMINI_API_KEY")
            or time.monotonic() < available_after
        ):
            raise HTTPException(503, "Chưa có kết nối AI.")

        async def ensure_current():
            if await run_in_threadpool(principal, request) != owner:
                raise HTTPException(401)
            if snapshot != await run_in_threadpool(resolve_offer, *args):
                raise HTTPException(409, "Tin đã thay đổi.")

        start = time.monotonic()
        attempts = []
        outcome = "unavailable"
        try:
            loop = asyncio.get_running_loop()
            deadline = loop.time() + MODEL_ATTEMPT_SECONDS
            async with asyncio.timeout_at(deadline) as guard:
                for attempt in range(2):
                    if attempt:
                        await asyncio.sleep(RETRY_DELAY_SECONDS)
                        await ensure_current()
                        if (
                            time.monotonic() < available_after
                            or deadline - loop.time() < MIN_RETRY_SECONDS
                        ):
                            raise TimeoutError
                    metrics = {}
                    attempts.append(metrics)
                    timer = asyncio.timeout(None)
                    try:
                        async with timer:
                            raw, _ = await research_intelligence.gemini(
                                "question",
                                {"question": body.question},
                                Topics,
                                metrics=metrics,
                                header_timer=None
                                if attempt
                                else _header_timer(timer, deadline, metrics),
                            )
                        if guard.expired() or timer.expired() or loop.time() >= deadline:
                            raise TimeoutError
                    except (TimeoutError, httpx.ReadTimeout):
                        if (
                            attempt
                            or metrics.get("phase") != "receive_response_headers"
                            or "receive_response_headers_ms" in metrics
                            or deadline - loop.time() < MIN_RETRY_SECONDS + RETRY_DELAY_SECONDS
                        ):
                            raise
                        continue
                    finally:
                        metrics["elapsed_total_ms"] = round((time.monotonic() - start) * 1000)
                    topics = Topics.model_validate(raw).topics
                    break
            await ensure_current()
            outcome = "ok"
        except httpx.HTTPStatusError as exc:
            wait = await gemini_retry_delay(exc.response)
            if exc.response.status_code == 429 and not wait:
                wait = GEMINI_COOLDOWN_SECONDS
            available_after = max(available_after, time.monotonic() + wait)
            raise HTTPException(503, "Chưa hỏi được AI.") from None
        except (TimeoutError, httpx.TransportError, ValueError, KeyError, TypeError, IndexError):
            raise HTTPException(503, "Chưa hỏi được AI.") from None
        finally:
            logger.info(
                "offer_question attempts=%d status=%s elapsed_ms=%d timings=%s",
                len(attempts),
                outcome,
                1000 * (time.monotonic() - start),
                attempts,
            )
        return {"job_id": str(job_id), "lead": snapshot[1], "topics": list(dict.fromkeys(topics))}
