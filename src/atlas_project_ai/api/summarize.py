"""API endpoint for Atlas Copilot ticket summarization."""

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from atlas_project_ai.guardrails import sanitize_untrusted_text
from atlas_project_ai.llm.schemas import SummarizeRequest
from atlas_project_ai.llm.service import (
    CostLimitExceeded,
    InvalidModelOutput,
    SummarizationError,
)

router = APIRouter(tags=["summarization"])


@router.post(
    "/chat/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    tags=["chat"],
)
async def stream_chat(payload: SummarizeRequest, request: Request) -> StreamingResponse:
    """Stream assistant text as server-sent events."""
    summarizer = getattr(request.app.state, "summarizer", None)
    if summarizer is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "LLM service is not configured. Set LLM_API_KEY and restart the API."
            ),
        )

    async def events():
        tokens: list[str] = []
        try:
            async for token in summarizer.stream_answer(payload.text):
                tokens.append(token)
            if tokens:
                yield (
                    "event: token\ndata: "
                    + json.dumps(sanitize_untrusted_text("".join(tokens)))
                    + "\n\n"
                )
            yield 'event: done\ndata: ""\n\n'
        except asyncio.CancelledError:
            raise
        except Exception:
            if tokens:
                yield (
                    "event: token\ndata: "
                    + json.dumps(sanitize_untrusted_text("".join(tokens)))
                    + "\n\n"
                )
            yield (
                'event: error\ndata: '
                + json.dumps(
                    {"detail": "The response stream failed. Retry your message."}
                )
                + "\n\n"
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/summarize")
async def summarize_ticket(
    payload: SummarizeRequest,
    request: Request,
) -> dict:
    """Summarize a support ticket using an LLM."""

    summarizer = getattr(
        request.app.state,
        "summarizer",
        None,
    )

    if summarizer is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "LLM service is not configured. Set LLM_API_KEY in the "
                "repository-root .env file, then restart the API with `uv run dev`."
            ),
        )

    try:
        result = await summarizer.summarize(
            payload.text,
            payload.ticket_id,
        )

        return result

    except CostLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

    except InvalidModelOutput as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="LLM request timed out",
        ) from exc

    except SummarizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
