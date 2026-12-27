from __future__ import annotations

import hashlib
import logging
import secrets
from functools import lru_cache
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Session

from app.services.developer_email import send_developer_email

logger = logging.getLogger(__name__)

from app.config import settings
from app.services.api_keys import Base, SessionLocal, engine


class DeveloperAccount(Base):
    __tablename__ = "developer_accounts"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    session_version = Column(Integer, nullable=False, default=0)


class DeveloperAuthToken(Base):
    __tablename__ = "developer_auth_tokens"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("developer_accounts.id"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    purpose = Column(String(32), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)


class DeveloperWorkspace(Base):
    __tablename__ = "developer_workspaces"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("developer_accounts.id"), nullable=False, unique=True, index=True)
    name = Column(String(180), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)


class DeveloperAPIKey(Base):
    __tablename__ = "developer_api_keys"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("developer_workspaces.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    scopes = Column(JSON, nullable=False, default=list)
    key_prefix = Column(String(32), nullable=False, unique=True)
    key_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)


def now() -> datetime:
    return datetime.now(timezone.utc)


@lru_cache(maxsize=1)
def init_developer_store() -> None:
    Base.metadata.create_all(bind=engine)


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return f"{salt.hex()}:{digest.hex()}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, expected = encoded.split(":", 1)
        actual = _password_hash(password, bytes.fromhex(salt_hex)).split(":", 1)[1]
        return secrets.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _key_hash(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _public_account(account: DeveloperAccount, workspace: DeveloperWorkspace) -> dict:
    return {
        "id": account.id,
        "email": account.email,
        "full_name": account.full_name,
        "workspace": {"id": workspace.id, "name": workspace.name},
        "created_at": account.created_at.isoformat(),
        "email_verified": bool(account.email_verified),
    }


def _issue_token(account: DeveloperAccount, workspace: DeveloperWorkspace) -> str:
    expires = now() + timedelta(hours=12)
    payload = {
        "sub": str(account.id),
        "workspace_id": workspace.id,
        "aud": "medical-ai-developer",
        "exp": expires,
        "session_version": account.session_version or 0,
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def authenticate_developer_token(token: str | None) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Developer sign-in required")
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"],
            audience="medical-ai-developer",
        )
        account_id = int(payload["sub"])
        workspace_id = int(payload["workspace_id"])
        session_version = int(payload.get("session_version", 0))
    except (JWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired developer session") from exc

    init_developer_store()
    with SessionLocal() as db:
        account = db.get(DeveloperAccount, account_id)
        workspace = db.get(DeveloperWorkspace, workspace_id)
        if not account or not workspace or workspace.owner_id != account.id or not account.is_active or not workspace.is_active or (account.session_version or 0) != session_version:
            raise HTTPException(status_code=401, detail="Developer account or workspace is inactive")
    return {"developer_id": account_id, "workspace_id": workspace_id}


def _create_auth_token(db, account: DeveloperAccount, purpose: str, lifetime_minutes: int) -> str:
    db.query(DeveloperAuthToken).filter(
        DeveloperAuthToken.account_id == account.id,
        DeveloperAuthToken.purpose == purpose,
        DeveloperAuthToken.used_at.is_(None),
    ).update({DeveloperAuthToken.used_at: now()})
    raw = secrets.token_urlsafe(36)
    db.add(DeveloperAuthToken(
        account_id=account.id,
        token_hash=_key_hash(raw),
        purpose=purpose,
        created_at=now(),
        expires_at=now() + timedelta(minutes=lifetime_minutes),
    ))
    db.flush()
    return raw


def _consume_auth_token(db, raw: str, purpose: str) -> DeveloperAuthToken | None:
    if not raw or len(raw) > 256:
        return None
    record = db.query(DeveloperAuthToken).filter(
        DeveloperAuthToken.token_hash == _key_hash(raw),
        DeveloperAuthToken.purpose == purpose,
        DeveloperAuthToken.used_at.is_(None),
    ).with_for_update().first()
    if not record:
        return None
    expires = record.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now():
        record.used_at = now()
        return None
    record.used_at = now()
    return record


def _portal_link(path: str, token: str) -> str:
    return f"{settings.developer_portal_url.rstrip('/')}{path}?token={token}"


def register_developer(workspace_name: str, email: str, full_name: str, password: str) -> dict:
    init_developer_store()
    email = email.strip().lower()
    workspace_name = workspace_name.strip()
    full_name = full_name.strip()
    if not workspace_name or not full_name or not email:
        raise HTTPException(status_code=400, detail="Workspace name, full name and email are required")

    with SessionLocal() as db:
        existing = db.query(DeveloperAccount).filter(DeveloperAccount.email == email).first()
        if existing:
            return {"message": "If this address can be registered, a verification email will be sent."}
        account = DeveloperAccount(
            email=email, full_name=full_name, password_hash=_password_hash(password),
            created_at=now(), is_active=True, email_verified=False,
        )
        db.add(account)
        db.flush()
        workspace = DeveloperWorkspace(
            owner_id=account.id, name=workspace_name, created_at=now(), is_active=True,
        )
        db.add(workspace)
        raw = _create_auth_token(db, account, "verify_email", settings.developer_verification_token_minutes)
        db.commit()

    try:
        send_developer_email(
            email, "Verify your MedAI developer account", "Verify your email address",
            "Confirm your email to activate your MedAI developer workspace.", "Verify email",
            _portal_link("/developers/verify-email", raw),
        )
    except HTTPException:
        logger.exception("Developer verification email delivery failed")
    return {"message": "If this address can be registered, a verification email will be sent."}


def verify_developer_email(raw_token: str) -> bool:
    init_developer_store()
    with SessionLocal() as db:
        token = _consume_auth_token(db, raw_token, "verify_email")
        if not token:
            db.commit()
            return False
        account = db.get(DeveloperAccount, token.account_id)
        if not account or not account.is_active:
            db.commit()
            return False
        account.email_verified = True
        db.commit()
        return True


def resend_developer_verification(email: str) -> None:
    init_developer_store()
    with SessionLocal() as db:
        account = db.query(DeveloperAccount).filter(
            DeveloperAccount.email == email.strip().lower(),
            DeveloperAccount.is_active.is_(True),
            DeveloperAccount.email_verified.is_(False),
        ).first()
        if not account:
            return
        raw = _create_auth_token(db, account, "verify_email", settings.developer_verification_token_minutes)
        address = account.email
        db.commit()
    try:
        send_developer_email(
            address, "Verify your MedAI developer account", "Verify your email address",
            "Confirm your email to activate your MedAI developer workspace.", "Verify email",
            _portal_link("/developers/verify-email", raw),
        )
    except HTTPException:
        logger.exception("Developer verification resend failed")


def request_developer_password_reset(email: str) -> None:
    init_developer_store()
    with SessionLocal() as db:
        account = db.query(DeveloperAccount).filter(
            DeveloperAccount.email == email.strip().lower(),
            DeveloperAccount.is_active.is_(True),
            DeveloperAccount.email_verified.is_(True),
        ).first()
        if not account:
            return
        raw = _create_auth_token(db, account, "reset_password", settings.developer_password_reset_token_minutes)
        address = account.email
        db.commit()
    try:
        send_developer_email(
            address, "Reset your MedAI developer password", "Reset your password",
            "A password reset was requested for your developer account. This link expires shortly and can only be used once.",
            "Reset password", _portal_link("/developers/reset-password", raw),
        )
    except HTTPException:
        # Keep the public response identical for known and unknown addresses.
        logger.exception("Developer password reset email delivery failed")


def reset_developer_password(raw_token: str, new_password: str) -> bool:
    init_developer_store()
    with SessionLocal() as db:
        token = _consume_auth_token(db, raw_token, "reset_password")
        if not token:
            db.commit()
            return False
        account = db.get(DeveloperAccount, token.account_id)
        if not account or not account.is_active or not account.email_verified:
            db.commit()
            return False
        account.password_hash = _password_hash(new_password)
        account.session_version = (account.session_version or 0) + 1
        db.query(DeveloperAuthToken).filter(
            DeveloperAuthToken.account_id == account.id,
            DeveloperAuthToken.purpose == "reset_password",
            DeveloperAuthToken.used_at.is_(None),
        ).update({DeveloperAuthToken.used_at: now()})
        db.commit()
        return True


def login_developer(email: str, password: str) -> tuple[str, dict]:
    init_developer_store()
    with SessionLocal() as db:
        account = db.query(DeveloperAccount).filter(
            DeveloperAccount.email == email.strip().lower(),
            DeveloperAccount.is_active.is_(True),
        ).first()
        if not account or not _verify_password(password, account.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        if not account.email_verified:
            raise HTTPException(status_code=403, detail="Please verify your email before signing in")
        workspace = db.query(DeveloperWorkspace).filter(
            DeveloperWorkspace.owner_id == account.id,
            DeveloperWorkspace.is_active.is_(True),
        ).first()
        if not workspace:
            raise HTTPException(status_code=403, detail="Developer workspace is inactive")
        return _issue_token(account, workspace), _public_account(account, workspace)

def developer_identity(auth: dict) -> dict:
    init_developer_store()
    with SessionLocal() as db:
        account = db.get(DeveloperAccount, auth["developer_id"])
        workspace = db.get(DeveloperWorkspace, auth["workspace_id"])
        if not account or not workspace or workspace.owner_id != account.id or not account.is_active or not workspace.is_active:
            raise HTTPException(status_code=401, detail="Developer account or workspace is inactive")
        return _public_account(account, workspace)


ALLOWED_DEVELOPER_KEY_SCOPES = {"inference:predict"}


def create_developer_api_key(auth: dict, name: str, scopes: list[str] | None = None) -> tuple[str, dict]:
    init_developer_store()
    requested_scopes = sorted(set(["inference:predict"] if scopes is None else scopes))
    unknown_scopes = set(requested_scopes) - ALLOWED_DEVELOPER_KEY_SCOPES
    if not requested_scopes or unknown_scopes:
        raise HTTPException(status_code=400, detail=f"Unsupported or empty API key scopes: {sorted(unknown_scopes)}")
    raw = f"{settings.api_key_prefix}_dev_{secrets.token_urlsafe(32)}"
    record = DeveloperAPIKey(
        workspace_id=auth["workspace_id"],
        name=name.strip(),
        scopes=requested_scopes,
        key_prefix=raw[:24],
        key_hash=_key_hash(raw),
        created_at=now(),
        is_active=True,
    )
    with SessionLocal() as db:
        db.add(record)
        db.commit()
        db.refresh(record)
        return raw, serialize_developer_key(record)


def serialize_developer_key(record: DeveloperAPIKey) -> dict:
    return {
        "id": record.id,
        "name": record.name,
        "scopes": list(record.scopes or []),
        "key_prefix": record.key_prefix,
        "created_at": record.created_at.isoformat(),
        "last_used_at": record.last_used_at.isoformat() if record.last_used_at else None,
        "revoked_at": record.revoked_at.isoformat() if record.revoked_at else None,
        "is_active": bool(record.is_active),
    }


def list_developer_api_keys(auth: dict) -> list[dict]:
    init_developer_store()
    with SessionLocal() as db:
        rows = db.query(DeveloperAPIKey).filter(
            DeveloperAPIKey.workspace_id == auth["workspace_id"]
        ).order_by(DeveloperAPIKey.id.desc()).all()
        return [serialize_developer_key(row) for row in rows]


def revoke_developer_api_key(auth: dict, key_id: int) -> bool:
    init_developer_store()
    with SessionLocal() as db:
        record = db.get(DeveloperAPIKey, key_id)
        if not record or record.workspace_id != auth["workspace_id"] or not record.is_active:
            return False
        record.is_active = False
        record.revoked_at = now()
        db.commit()
        return True


def authenticate_developer_api_key(raw_key: str | None) -> bool:
    if not raw_key:
        return False
    init_developer_store()
    with SessionLocal() as db:
        record = db.query(DeveloperAPIKey).filter(
            DeveloperAPIKey.key_hash == _key_hash(raw_key),
            DeveloperAPIKey.is_active.is_(True),
            DeveloperAPIKey.revoked_at.is_(None),
        ).first()
        if not record:
            return False
        record.last_used_at = now()
        db.commit()
        return True


def developer_api_key_has_scope(raw_key: str, required_scope: str) -> bool | None:
    """Return True/False for developer keys, None for non-developer credentials."""
    if not raw_key:
        return None
    init_developer_store()
    with SessionLocal() as db:
        record = db.query(DeveloperAPIKey).filter(
            DeveloperAPIKey.key_hash == _key_hash(raw_key),
            DeveloperAPIKey.is_active.is_(True),
            DeveloperAPIKey.revoked_at.is_(None),
        ).first()
        if not record:
            return None
        return required_scope in (record.scopes or [])
