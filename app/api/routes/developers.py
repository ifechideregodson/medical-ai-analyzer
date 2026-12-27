from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.schemas.developers import (
    DeveloperAPIKeyCreateRequest,
    DeveloperAPIKeyCreateResponse,
    DeveloperAPIKeyInfo,
    DeveloperAuthResponse,
    DeveloperLoginRequest,
    DeveloperRegisterRequest,
    DeveloperMessageResponse,
    DeveloperEmailRequest,
    DeveloperTokenRequest,
    DeveloperPasswordResetRequest,
)
from app.services.developer_platform import (
    authenticate_developer_token,
    create_developer_api_key,
    developer_identity,
    list_developer_api_keys,
    login_developer,
    register_developer,
    revoke_developer_api_key,
    verify_developer_email,
    resend_developer_verification,
    request_developer_password_reset,
    reset_developer_password,
)
from app.services.developer_usage import get_developer_usage
from app.services.developer_security import enforce_developer_auth_rate_limit

router = APIRouter(prefix="/api/v1/developers", tags=["developer platform"])
bearer = HTTPBearer(auto_error=False)


def get_developer_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    return authenticate_developer_token(credentials.credentials if credentials else None)


@router.post("/auth/register", response_model=DeveloperMessageResponse, status_code=202)
def register(payload: DeveloperRegisterRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("register", request.client.host if request.client else None)
    return register_developer(
        payload.workspace_name, str(payload.email), payload.full_name, payload.password
    )


@router.post("/auth/login", response_model=DeveloperAuthResponse)
def login(payload: DeveloperLoginRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("login", request.client.host if request.client else None)
    token, developer = login_developer(str(payload.email), payload.password)
    return {"access_token": token, "token_type": "bearer", "developer": developer}


@router.post("/auth/verify-email", response_model=DeveloperMessageResponse)
def verify_email(payload: DeveloperTokenRequest) -> dict:
    if not verify_developer_email(payload.token):
        raise HTTPException(status_code=400, detail="Verification link is invalid or expired")
    return {"message": "Email verified. You can now sign in."}


@router.post("/auth/resend-verification", response_model=DeveloperMessageResponse)
def resend_verification(payload: DeveloperEmailRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("email_verification", request.client.host if request.client else None)
    resend_developer_verification(str(payload.email))
    return {"message": "If the account needs verification, an email will be sent."}


@router.post("/auth/forgot-password", response_model=DeveloperMessageResponse)
def forgot_password(payload: DeveloperEmailRequest, request: Request) -> dict:
    enforce_developer_auth_rate_limit("password_reset", request.client.host if request.client else None)
    request_developer_password_reset(str(payload.email))
    return {"message": "If an eligible account exists, password reset instructions will be sent."}


@router.post("/auth/reset-password", response_model=DeveloperMessageResponse)
def reset_password(payload: DeveloperPasswordResetRequest) -> dict:
    if not reset_developer_password(payload.token, payload.new_password):
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired")
    return {"message": "Password updated. You can now sign in."}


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
