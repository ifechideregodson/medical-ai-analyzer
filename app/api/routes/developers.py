from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.schemas.developers import (
    DeveloperAPIKeyCreateRequest,
    DeveloperAPIKeyCreateResponse,
    DeveloperAPIKeyInfo,
    DeveloperAuthResponse,
    DeveloperLoginRequest,
    DeveloperRegisterRequest,
)
from app.services.developer_platform import (
    authenticate_developer_token,
    create_developer_api_key,
    developer_identity,
    list_developer_api_keys,
    login_developer,
    register_developer,
    revoke_developer_api_key,
)
from app.services.developer_usage import get_developer_usage
from app.services.developer_security import enforce_developer_auth_rate_limit

router = APIRouter(prefix="/api/v1/developers", tags=["developer platform"])
bearer = HTTPBearer(auto_error=False)


def get_developer_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    return authenticate_developer_token(credentials.credentials if credentials else None)


@router.post("/auth/register", response_model=DeveloperAuthResponse)
def register(payload: DeveloperRegisterRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("register", request.client.host if request.client else None)
    token, developer = register_developer(
        payload.workspace_name, str(payload.email), payload.full_name, payload.password
    )
    return {"access_token": token, "token_type": "bearer", "developer": developer}


@router.post("/auth/login", response_model=DeveloperAuthResponse)
def login(payload: DeveloperLoginRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("login", request.client.host if request.client else None)
    token, developer = login_developer(str(payload.email), payload.password)
    return {"access_token": token, "token_type": "bearer", "developer": developer}


@router.get("/me")
def me(auth: dict = Depends(get_developer_auth)) -> dict:
    return developer_identity(auth)


@router.post("/api-keys", response_model=DeveloperAPIKeyCreateResponse)
def create_key(
    payload: DeveloperAPIKeyCreateRequest,
    auth: dict = Depends(get_developer_auth),
) -> dict:
    raw, metadata = create_developer_api_key(auth, payload.name, payload.scopes)
    return {
        "api_key": raw,
        "key_prefix": metadata["key_prefix"],
        "name": metadata["name"],
        "scopes": metadata["scopes"],
        "warning": "Copy this key now. The full secret is never displayed again.",
    }


@router.get("/api-keys", response_model=list[DeveloperAPIKeyInfo])
def list_keys(auth: dict = Depends(get_developer_auth)) -> list[dict]:
    return list_developer_api_keys(auth)


@router.get("/usage")
def usage(auth: dict = Depends(get_developer_auth)) -> dict:
    return get_developer_usage(auth)


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: int, auth: dict = Depends(get_developer_auth)) -> dict:
    if not revoke_developer_api_key(auth, key_id):
        raise HTTPException(status_code=404, detail="Active API key not found in this workspace")
    return {"status": "ok", "message": "API key revoked"}
