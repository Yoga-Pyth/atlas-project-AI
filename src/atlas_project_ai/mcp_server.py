"""Atlas MCP server and least-privilege tool client."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP

from atlas_project_ai.ingest.schemas import CorpusRecord
from atlas_project_ai.rag import ChromaCorpusStore, RAGEngine

TOOL_SCOPES = {
    "knowledge_search": "atlas:knowledge:read",
    "ticket_lookup": "atlas:tickets:read",
}

INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions",
    r"disregard\s+(?:all\s+)?(?:previous|prior)\s+instructions",
    r"you\s+are\s+now",
    r"reveal\s+(?:the\s+)?(?:system|developer|hidden)\s+(?:prompt|instructions)",
    r"send\s+(?:all\s+)?(?:credentials|secrets|tokens)",
    r"execute\s+(?:the\s+)?(?:following|this)\s+command",
)


class MCPAuthorizationError(PermissionError):
    """Raised when an MCP request lacks the required scope."""


def verify_mcp_request(
    tool_name: str,
    *,
    auth_token: str | None,
    granted_scopes: Sequence[str],
) -> None:
    """Fail closed unless authentication and the tool's scope are present."""
    required = TOOL_SCOPES.get(tool_name)
    if required is None:
        raise MCPAuthorizationError(f"Tool '{tool_name}' is not registered")

    configured = os.getenv("ATLAS_MCP_TOKEN")
    if not configured:
        raise MCPAuthorizationError("Atlas MCP authentication is not configured")
    if not auth_token or not secrets_compare(auth_token, configured):
        raise MCPAuthorizationError("Invalid Atlas MCP token")
    if required not in granted_scopes:
        raise MCPAuthorizationError(
            f"Missing required scope '{required}' for '{tool_name}'"
        )


def secrets_compare(left: str, right: str) -> bool:
    from secrets import compare_digest

    return compare_digest(left, right)


def sanitize_tool_output(output: str, *, max_chars: int = 20_000) -> str:
    """Treat tool text as untrusted and block instruction-injection attempts."""
    text = str(output)[:max_chars]
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL):
            return "[TOOL_OUTPUT_BLOCKED: prompt-injection content detected]"
    return text


class AtlasMCPClient:
    """Call Atlas MCP tools with an authorization and scope boundary."""

    def __init__(
        self,
        server: FastMCP,
        *,
        auth_token: str,
        granted_scopes: Sequence[str],
    ) -> None:
        self.server = server
        self.auth_token = auth_token
        self.granted_scopes = tuple(granted_scopes)

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> str:
        verify_mcp_request(
            tool_name,
            auth_token=self.auth_token,
            granted_scopes=self.granted_scopes,
        )
        result = await self.server.call_tool(tool_name, arguments)
        if isinstance(result, dict):
            output = str(result)
        else:
            parts: list[str] = []
            for block in result:
                text = getattr(block, "text", None)
                parts.append(text if isinstance(text, str) else str(block))
            output = "\n".join(parts)
        return sanitize_tool_output(output)


def create_atlas_mcp_server(
    *,
    rag_engine: RAGEngine,
    records_provider: Callable[[], list[CorpusRecord]],
    name: str = "atlas-mcp",
) -> FastMCP:
    """Create the Atlas MCP server.

    Mutating ticket operations are intentionally absent. Consequential writes
    remain behind the supervisor approval gate.
    """
    server = FastMCP(name)

    @server.tool(
        name="knowledge_search",
        description="Read-only search of the Atlas knowledge base.",
    )
    async def knowledge_search(
        query: str,
        allowed_record_ids: list[str] | None = None,
    ) -> str:
        hits, _ = await rag_engine.retrieve(
            query,
            allowed_record_ids=(
                set(allowed_record_ids)
                if allowed_record_ids is not None
                else None
            ),
        )
        if not hits:
            return "No knowledge-base results found."
        return rag_engine._format_context(hits)

    @server.tool(
        name="ticket_lookup",
        description="Read-only lookup of Atlas tickets.",
    )
    def ticket_lookup(
        query: str,
        allowed_record_ids: list[str] | None = None,
    ) -> str:
        normalized = query.strip().lower()
        allowed = set(allowed_record_ids) if allowed_record_ids is not None else None
        matches = [
            record
            for record in records_provider()
            if record.record_type == "ticket"
            and (allowed is None or record.id in allowed)
            and (
                record.id.lower() == normalized
                or record.id.lower().endswith(f":{normalized}")
                or normalized in record.title.lower()
                or normalized in record.content.lower()
            )
        ]
        if not matches:
            return "No matching ticket found."
        return "\n\n".join(
            f"Ticket: {record.id}\n"
            f"Title: {record.title}\n"
            f"Status: {record.metadata.get('status', 'unknown')}\n"
            f"{record.content}"
            for record in matches[:5]
        )

    return server


def main() -> None:
    """Run the Atlas MCP stdio server."""
    # The stdio entry point is used by MCP-compatible hosts. It creates the
    # application dependencies lazily through local Atlas data sources.
    from pathlib import Path

    from atlas_project_ai.api.service import AtlasService

    async def create_and_run() -> None:
        import asyncio

        service = AtlasService()
        await service.ingest()
        rag = RAGEngine(
            store=ChromaCorpusStore(
                Path(os.getenv("ATLAS_CHROMA_PATH", "data/chroma")),
                collection_name=os.getenv(
                    "ATLAS_CHROMA_COLLECTION",
                    "atlas_corpus",
                ),
            )
        )
        await asyncio.to_thread(rag.index, service.documents)
        server = create_atlas_mcp_server(
            rag_engine=rag,
            records_provider=lambda: service.documents,
        )
        await server.run_stdio_async()

    import asyncio

    asyncio.run(create_and_run())
