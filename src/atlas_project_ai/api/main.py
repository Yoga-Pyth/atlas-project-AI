"""Atlas Copilot asynchronous HTTP API."""
import os
from fastapi import FastAPI, HTTPException, Query, status
from dotenv import load_dotenv
from atlas_project_ai.api.schemas import DocumentsResponse, HealthResponse, IngestRequest, IngestResponse
from atlas_project_ai.api.service import AtlasService
from atlas_project_ai.api.summarize import router as summarize_router

load_dotenv()
service = AtlasService(
    max_concurrency=int(os.getenv("ATLAS_API_MAX_CONCURRENCY", "2")),
    max_attempts=int(os.getenv("ATLAS_SERVICE_MAX_ATTEMPTS", "2")),
    retry_delay=float(os.getenv("ATLAS_SERVICE_RETRY_DELAY", "0.5")),
)
app = FastAPI(
    title="Atlas Copilot API",
    description="Async service for ingesting and browsing the Atlas Copilot corpus.",
    version="0.4.0",
)

@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health():
    return HealthResponse(status="ok", service="atlas-copilot", version=app.version)

@app.post("/ingest", response_model=IngestResponse, tags=["ingestion"])
async def ingest(payload: IngestRequest):
    try:
        result = await service.ingest()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return IngestResponse(
        success=result.quality.passed,
        records_loaded=len(result.records),
        errors_count=len(result.errors),
        quality_passed=result.quality.passed,
        source_counts=result.quality.source_counts,
        errors=result.errors,
        completed_at=service.last_ingest_at,
    )

@app.get("/documents", response_model=DocumentsResponse, tags=["documents"])
async def documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    record_type: str | None = Query(default=None, pattern="^(document|ticket|api_record)$"),
):
    total, selected = service.get_documents(limit, offset, record_type)
    return DocumentsResponse(total=total, limit=limit, offset=offset, documents=selected)

app.include_router(summarize_router)
