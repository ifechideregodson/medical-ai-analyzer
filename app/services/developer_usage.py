from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func

from app.config import settings
from app.services.api_keys import Base, SessionLocal, engine
from app.services.developer_platform import DeveloperAPIKey, DeveloperWorkspace

logger = logging.getLogger(__name__)


class DeveloperAPIUsage(Base):
    __tablename__ = "developer_api_usage"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("developer_workspaces.id"), nullable=False, index=True)
    api_key_id = Column(Integer, ForeignKey("developer_api_keys.id"), nullable=False, index=True)
    endpoint = Column(String(120), nullable=False)
    image_type = Column(String(32), nullable=True)
    status_code = Column(Integer, nullable=False)
    latency_ms = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _month_start(value: datetime | None = None) -> datetime:
    current = value or _utcnow()
    return current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _key_digest(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def reserve_developer_api_usage(raw_key: str) -> int | None:
    """Atomically reserve a request slot before inference; zero quota means unlimited."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        key = db.query(DeveloperAPIKey).filter(
            DeveloperAPIKey.key_hash == _key_digest(raw_key),
            DeveloperAPIKey.is_active.is_(True),
            DeveloperAPIKey.revoked_at.is_(None),
        ).first()
        if key is None:
            return None

        # The workspace row lock serializes quota reservations across its API keys.
        db.query(DeveloperWorkspace).filter(
            DeveloperWorkspace.id == key.workspace_id
        ).with_for_update().first()

        limit = settings.developer_monthly_request_limit
        if limit > 0:
            used = db.query(func.count(DeveloperAPIUsage.id)).filter(
                DeveloperAPIUsage.workspace_id == key.workspace_id,
                DeveloperAPIUsage.created_at >= _month_start(),
            ).scalar() or 0
            if used >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Monthly workspace request quota exceeded ({limit} requests).",
                    headers={"Retry-After": "3600"},
                )

        reservation = DeveloperAPIUsage(
            workspace_id=key.workspace_id,
            api_key_id=key.id,
            endpoint="/api/v1/predict",
            status_code=0,
            latency_ms=0,
            created_at=_utcnow(),
        )
        db.add(reservation)
        db.commit()
        db.refresh(reservation)
        return reservation.id


def record_developer_api_usage(
    raw_key: str,
    endpoint: str,
    image_type: str | None,
    status_code: int,
    latency_ms: int,
    usage_id: int | None = None,
) -> None:
    """Record metadata only. Never persist credentials, images, or clinical payloads."""
    try:
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            key = db.query(DeveloperAPIKey).filter(
                DeveloperAPIKey.key_hash == _key_digest(raw_key),
            ).first()
            if key is None:
                return
            event = db.get(DeveloperAPIUsage, usage_id) if usage_id is not None else None
            if event is None or event.api_key_id != key.id or event.workspace_id != key.workspace_id:
                event = DeveloperAPIUsage(
                    workspace_id=key.workspace_id,
                    api_key_id=key.id,
                    endpoint=endpoint[:120],
                    created_at=_utcnow(),
                )
                db.add(event)
            event.endpoint = endpoint[:120]
            event.image_type = image_type[:32] if image_type else None
            event.status_code = status_code
            event.latency_ms = max(0, latency_ms)
            db.commit()
    except Exception:
        # Telemetry must not turn an otherwise valid inference into an API failure.
        logger.exception("Unable to persist developer API usage event")


def get_developer_usage(auth: dict) -> dict:
    Base.metadata.create_all(bind=engine)
    now = _utcnow()
    month_start = _month_start(now)
    last_30_days = now - timedelta(days=30)
    with SessionLocal() as db:
        base_query = db.query(DeveloperAPIUsage).filter(
            DeveloperAPIUsage.workspace_id == auth["workspace_id"]
        )
        month_total = base_query.filter(
            DeveloperAPIUsage.created_at >= month_start
        ).count()
        recent_total = base_query.filter(
            DeveloperAPIUsage.created_at >= last_30_days
        ).count()
        by_key_rows = db.query(
            DeveloperAPIKey.id,
            DeveloperAPIKey.name,
            func.count(DeveloperAPIUsage.id),
        ).outerjoin(
            DeveloperAPIUsage,
            (DeveloperAPIUsage.api_key_id == DeveloperAPIKey.id)
            & (DeveloperAPIUsage.created_at >= month_start),
        ).filter(
            DeveloperAPIKey.workspace_id == auth["workspace_id"]
        ).group_by(
            DeveloperAPIKey.id, DeveloperAPIKey.name
        ).all()

    limit = settings.developer_monthly_request_limit
    return {
        "period": "calendar_month",
        "month_to_date_requests": month_total,
        "last_30_days_requests": recent_total,
        "monthly_request_limit": limit if limit > 0 else None,
        "remaining_requests": max(0, limit - month_total) if limit > 0 else None,
        "by_api_key": [
            {"key_id": row[0], "key_name": row[1], "requests": row[2]}
            for row in by_key_rows
        ],
        "note": "Request metadata only; no patient images or clinical payloads are stored.",
    }
