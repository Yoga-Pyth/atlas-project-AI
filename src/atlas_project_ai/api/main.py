"""Atlas Copilot asynchronous HTTP API."""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langchain_openai import ChatOpenAI

from atlas_project_ai.api.auth import require_bearer_token
from atlas_project_ai.api.auth import router as auth_router
from atlas_project_ai.api.schemas import (
    AgentDecision,
    AgentMetricsResponse,
    AgentResponse,
    AskRequest,
    AskResponse,
    ClearMemoryRequest,
    DocumentsResponse,
    HealthResponse,
    IngestRequest,
    IngestResponse,
)
from atlas_project_ai.api.service import AtlasService
from atlas_project_ai.api.summarize import router as summarize_router
from atlas_project_ai.guardrails import sanitize_payload, sanitize_untrusted_text
from atlas_project_ai.ingest.pipeline import IngestionResult
from atlas_project_ai.llm.providers import OpenAICompatibleProvider
from atlas_project_ai.llm.service import Summarizer
from atlas_project_ai.llm.telemetry import TelemetryStore
from atlas_project_ai.mcp_server import (
    TOOL_SCOPES,
    AtlasMCPClient,
    create_atlas_mcp_server,
)
from atlas_project_ai.multi_agent import (
    MultiAgentConfig,
    SupervisorAgentEngine,
)
from atlas_project_ai.rag import ChromaCorpusStore, RAGConfig, RAGEngine

load_dotenv()
logger = logging.getLogger(__name__)


def _configure_langsmith_destination() -> None:
    if not (
        os.getenv("LANGSMITH_AGENT_ID")
        and os.getenv("LANGSMITH_AGENT_ENVIRONMENT")
    ):
        return
    for variable in (
        "LANGCHAIN_PROJECT",
        "LANGCHAIN_SESSION",
        "LANGSMITH_PROJECT",
    ):
        os.environ.pop(variable, None)


_configure_langsmith_destination()

service = AtlasService(
    max_concurrency=int(os.getenv("ATLAS_API_MAX_CONCURRENCY", "2")),
    max_attempts=int(os.getenv("ATLAS_SERVICE_MAX_ATTEMPTS", "2")),
    retry_delay=float(os.getenv("ATLAS_SERVICE_RETRY_DELAY", "0.5")),
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if os.getenv("LANGSMITH_API_KEY"):
        os.environ["LANGSMITH_TRACING"] = "true"

    api_key = os.getenv("LLM_API_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    provider = None
    if api_key:
        provider = OpenAICompatibleProvider(
            api_key=api_key,
            model=model,
            base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "20")),
        )
        app.state.summarizer = Summarizer(
            provider=provider,
            telemetry=TelemetryStore(
                os.getenv("LLM_TELEMETRY_DB", "data/llm_telemetry.db")
            ),
            model=model,
        )
    else:
        app.state.summarizer = None
    chat_model = None
    if api_key:
        chat_model = ChatOpenAI(
            api_key=api_key,
            model=model,
            base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "20")),
            temperature=0,
            max_tokens=700,
            streaming=True,
        )
    app.state.rag_engine = RAGEngine(
        store=ChromaCorpusStore(
            Path(os.getenv("ATLAS_CHROMA_PATH", "data/chroma")),
            collection_name=os.getenv(
                "ATLAS_CHROMA_COLLECTION",
                "atlas_corpus",
            ),
        ),
        provider=provider,
        config=RAGConfig(hybrid=True, rerank=True, rewrite=True),
        model=chat_model,
    )
    app.state.telemetry_store = TelemetryStore(
        os.getenv("LLM_TELEMETRY_DB", "data/llm_telemetry.db")
    )
    app.state.mcp_client = None
    if os.getenv("ATLAS_MCP_ENABLED", "").lower() in {"1", "true", "yes"}:
        mcp_token = os.getenv("ATLAS_MCP_TOKEN")
        if not mcp_token:
            raise RuntimeError(
                "ATLAS_MCP_TOKEN is required when MCP integration is enabled."
            )
        mcp_server = create_atlas_mcp_server(
            rag_engine=app.state.rag_engine,
            records_provider=lambda: service.documents,
        )
        app.state.mcp_client = AtlasMCPClient(
            mcp_server,
            auth_token=mcp_token,
            granted_scopes=[
                TOOL_SCOPES["knowledge_search"],
                TOOL_SCOPES["ticket_lookup"],
            ],
        )
    app.state.agent_engine = (
        SupervisorAgentEngine(
            provider=provider,
            rag_engine=app.state.rag_engine,
            records_provider=lambda: service.documents,
            external_write=_external_write,
            mcp_client=app.state.mcp_client,
            config=MultiAgentConfig(
                checkpoint_db_path=os.getenv(
                    "ATLAS_AGENT_CHECKPOINT_DB",
                    "data/agent_checkpoints.sqlite",
                )
            ),
        )
        if provider is not None
        else None
    )
    allowed_record_ids = os.getenv("ATLAS_ALLOWED_RECORD_IDS")
    app.state.allowed_record_ids = (
        {
            record_id.strip()
            for record_id in allowed_record_ids.split(",")
            if record_id.strip()
        }
        if allowed_record_ids
        else None
    )
    yield


app = FastAPI(
    title="Atlas Copilot API",
    description="Async service for ingesting and browsing the Atlas Copilot corpus.",
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "ATLAS_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ],
    allow_origin_regex=os.getenv(
        "ATLAS_CORS_ORIGIN_REGEX",
        r"^https?://(localhost|127\.0\.0\.1):517[0-9]$",
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="atlas-copilot", version=app.version)


@app.get(
    "/observability",
    response_model=AgentMetricsResponse,
    tags=["system"],
    dependencies=[Depends(require_bearer_token)],
)
async def observability(
    request: Request,
    hours: int = Query(default=24, ge=1, le=720),
) -> AgentMetricsResponse:
    metrics = await asyncio.to_thread(
        request.app.state.telemetry_store.agent_metrics,
        window_hours=hours,
    )
    return AgentMetricsResponse.model_validate(metrics)


@app.post(
    "/ingest",
    response_model=IngestResponse,
    tags=["ingestion"],
    dependencies=[Depends(require_bearer_token)],
)
async def ingest(payload: IngestRequest) -> IngestResponse:
    if payload.refresh:
        try:
            result: IngestionResult = await service.ingest()
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    else:
        result = service.last_result
        if result is None or service.last_ingest_at is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No previous ingestion is available to reuse.",
            )
    return IngestResponse(
        success=result.quality.passed,
        records_loaded=len(result.records),
        errors_count=len(result.errors),
        quality_passed=result.quality.passed,
        source_counts=result.quality.source_counts,
        errors=result.errors,
        completed_at=service.last_ingest_at,
    )


@app.get(
    "/documents",
    response_model=DocumentsResponse,
    tags=["documents"],
    dependencies=[Depends(require_bearer_token)],
)
async def documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    record_type: str | None = Query(
        default=None, pattern="^(document|ticket|api_record)$"
    ),
) -> DocumentsResponse:
    total, selected = service.get_documents(limit, offset, record_type)
    return DocumentsResponse(
        total=total,
        limit=limit,
        offset=offset,
        documents=selected,
    )


@app.post(
    "/ask",
    response_model=AskResponse,
    tags=["chat"],
    dependencies=[Depends(require_bearer_token)],
)
async def ask(payload: AskRequest) -> AskResponse:
    rag_engine = getattr(app.state, "rag_engine", None)
    if rag_engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retrieval service is not available.",
        )

    if not service.documents:
        try:
            await service.ingest()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    try:
        await asyncio.to_thread(rag_engine.index, service.documents)
        allowed_record_ids = getattr(app.state, "allowed_record_ids", None)
        if allowed_record_ids is not None:
            response = await rag_engine.ask(
                payload.question,
                record_type=payload.record_type,
                source=payload.source,
                allowed_record_ids=allowed_record_ids,
                conversation_id=payload.conversation_id,
            )
        else:
            response = await rag_engine.ask(
                payload.question,
                record_type=payload.record_type,
                source=payload.source,
                conversation_id=payload.conversation_id,
            )
        validated_response = AskResponse.model_validate(response)
        return AskResponse.model_validate(
            sanitize_payload(validated_response.model_dump(mode="json"))
        )
    except (httpx.HTTPError, KeyError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The grounded answer service failed to generate a response.",
        ) from exc


@app.post(
    "/ask/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    tags=["chat"],
    dependencies=[Depends(require_bearer_token)],
)
async def ask_stream(payload: AskRequest, request: Request) -> StreamingResponse:
    rag_engine = getattr(request.app.state, "rag_engine", None)
    if rag_engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retrieval service is not available.",
        )

    if not service.documents:
        try:
            await service.ingest()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    async def events():
        streamed_tokens: list[str] = []
        try:
            await asyncio.to_thread(rag_engine.index, service.documents)
            allowed_record_ids = getattr(
                request.app.state,
                "allowed_record_ids",
                None,
            )
            async for event in rag_engine.stream_ask(
                payload.question,
                record_type=payload.record_type,
                source=payload.source,
                allowed_record_ids=allowed_record_ids,
                conversation_id=payload.conversation_id,
            ):
                if event.kind == "token":
                    streamed_tokens.append(str(event.value))
                else:
                    if not isinstance(event.value, AskResponse):
                        raise TypeError(
                            "RAG stream completed without an AskResponse."
                        )
                    safe_response = sanitize_payload(
                        event.value.model_dump(mode="json")
                    )
                    if streamed_tokens:
                        yield (
                            "event: token\ndata: "
                            + json.dumps(
                                sanitize_untrusted_text(
                                    "".join(streamed_tokens)
                                )
                            )
                            + "\n\n"
                        )
                    yield (
                        "event: done\ndata: "
                        + json.dumps(safe_response)
                        + "\n\n"
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("The grounded answer stream failed")
            if streamed_tokens:
                yield (
                    "event: token\ndata: "
                    + json.dumps(
                        sanitize_untrusted_text("".join(streamed_tokens))
                    )
                    + "\n\n"
                )
            yield (
                "event: error\ndata: "
                + json.dumps(
                    {
                        "detail": (
                            "The grounded answer stream failed. "
                            "Retry your message."
                        )
                    }
                )
                + "\n\n"
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post(
    "/agent/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    tags=["chat"],
    dependencies=[Depends(require_bearer_token)],
)
async def agent_stream(payload: AskRequest, request: Request) -> StreamingResponse:
    agent_engine = getattr(request.app.state, "agent_engine", None)
    if agent_engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent service is not available.",
        )

    if not service.documents:
        try:
            await service.ingest()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    async def events():
        run_id = str(uuid4())
        started_at = perf_counter()
        decisions_by_step: dict[int, AgentDecision] = {}
        run_status = "error"
        try:
            await asyncio.to_thread(
                request.app.state.rag_engine.index,
                service.documents,
            )
            allowed_record_ids = getattr(
                request.app.state,
                "allowed_record_ids",
                None,
            )
            async for event in agent_engine.stream(
                payload.question,
                allowed_record_ids=allowed_record_ids,
                thread_id=payload.conversation_id,
                resume_from_checkpoint=payload.resume,
                resume_from_interrupt=payload.resume_interrupt,
                approval=payload.approval,
            ):
                if event.kind == "trace" and isinstance(
                    event.value,
                    AgentDecision,
                ):
                    decisions_by_step[event.value.step] = event.value
                elif event.kind == "done" and isinstance(
                    event.value,
                    AgentResponse,
                ):
                    run_status = event.value.status
                    if event.value.decision_log:
                        decisions_by_step = {
                            decision.step: decision
                            for decision in event.value.decision_log
                        }
                safe_value = json.dumps(
                    sanitize_payload(event.value.model_dump(mode="json"))
                )
                if event.kind == "trace":
                    yield (
                        "event: trace\ndata: "
                        + safe_value
                        + "\n\n"
                    )
                elif event.kind == "graph":
                    yield (
                        "event: graph\ndata: "
                        + safe_value
                        + "\n\n"
                    )
                elif event.kind == "approval":
                    yield (
                        "event: approval\ndata: "
                        + safe_value
                        + "\n\n"
                    )
                else:
                    yield (
                        "event: done\ndata: "
                        + safe_value
                        + "\n\n"
                    )
        except asyncio.CancelledError:
            run_status = "cancelled"
            raise
        except Exception:
            logger.exception("The Atlas agent stream failed")
            yield (
                "event: error\ndata: "
                + json.dumps(
                    {
                        "detail": (
                            "The Atlas agent stream failed. "
                            "Retry your message."
                        )
                    }
                )
                + "\n\n"
            )
        finally:
            try:
                await asyncio.to_thread(
                    request.app.state.telemetry_store.record_agent_run,
                    run_id=run_id,
                    latency_ms=(perf_counter() - started_at) * 1000,
                    prompt_tokens=sum(
                        decision.prompt_tokens
                        for decision in decisions_by_step.values()
                    ),
                    completion_tokens=sum(
                        decision.completion_tokens
                        for decision in decisions_by_step.values()
                    ),
                    cost_usd=max(
                        (
                            decision.estimated_cost_usd
                            for decision in decisions_by_step.values()
                        ),
                        default=0.0,
                    ),
                    status=run_status,
                )
            except Exception:
                logger.exception("Could not persist Atlas agent telemetry")

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _external_write(action: dict) -> str:
    path = Path(os.getenv("ATLAS_EXTERNAL_WRITE_LOG", "data/external_writes.jsonl"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(action, sort_keys=True) + "\n")
    return f"Wrote approved action to {path}"


@app.post(
    "/ask/memory/clear",
    tags=["chat"],
    dependencies=[Depends(require_bearer_token)],
)
async def clear_memory(payload: ClearMemoryRequest, request: Request) -> dict:
    rag_engine = getattr(request.app.state, "rag_engine", None)
    if rag_engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retrieval service is not available.",
        )
    rag_engine.clear_memory(payload.conversation_id)
    return {"cleared": True}


app.include_router(auth_router)
app.include_router(summarize_router, dependencies=[Depends(require_bearer_token)])
