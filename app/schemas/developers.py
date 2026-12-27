from pydantic import BaseModel, EmailStr, Field


class DeveloperRegisterRequest(BaseModel):
    workspace_name: str = Field(min_length=2, max_length=180)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=10, max_length=128)


class DeveloperLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class DeveloperAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    developer: dict


class DeveloperMessageResponse(BaseModel):
    message: str


class DeveloperEmailRequest(BaseModel):
    email: EmailStr


class DeveloperTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class DeveloperPasswordResetRequest(DeveloperTokenRequest):
    new_password: str = Field(min_length=10, max_length=128)


class DeveloperAPIKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["inference:predict"], min_length=1, max_length=8)


class DeveloperAPIKeyCreateResponse(BaseModel):
    api_key: str
    key_prefix: str
    name: str
    scopes: list[str]
    warning: str


class DeveloperAPIKeyInfo(BaseModel):
    id: int
    name: str
    scopes: list[str]
    key_prefix: str
    created_at: str
    last_used_at: str | None
    revoked_at: str | None
    is_active: bool
