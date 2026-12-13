"""API endpoint for Atlas Copilot ticket summarization."""

from fastapi import APIRouter, HTTPException, Request, status

from atlas_project_ai.llm.schemas import SummarizeRequest
from atlas_project_ai.llm.service import (
    CostLimitExceeded,
    InvalidModelOutput,
    SummarizationError,
)

router = APIRouter(tags=["summarization"])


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
