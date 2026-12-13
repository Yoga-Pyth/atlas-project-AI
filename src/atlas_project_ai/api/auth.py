"""Bearer-token authentication for protected API routes."""

import os
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(auto_error=False)
router = APIRouter(tags=["authentication"])


def require_bearer_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> None:
    expected_token = os.getenv("ATLAS_AUTH_TOKEN")
    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Bearer-token authentication is not configured.",
        )

    supplied_token = credentials.credentials if credentials else ""
    if not secrets.compare_digest(
        supplied_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.post("/auth/validate", dependencies=[Depends(require_bearer_token)])
async def validate_bearer_token() -> dict[str, bool]:
    """Validate a bearer token before granting access to the client."""
    return {"authenticated": True}
