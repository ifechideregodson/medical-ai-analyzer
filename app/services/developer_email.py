from __future__ import annotations

from html import escape

import requests
from fastapi import HTTPException

from app.config import settings


def send_developer_email(to_email: str, subject: str, heading: str, message: str, action_label: str, action_url: str) -> None:
    if not settings.resend_api_key or not settings.resend_from_email:
        raise HTTPException(
            status_code=503,
            detail="Email delivery is not configured yet. Please try again later.",
            headers={"Retry-After": "60"},
        )

    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:560px;margin:32px auto;padding:28px;color:#172033">
      <p style="font-weight:700;letter-spacing:2px;color:#315b86">MEDAI DEVELOPER PLATFORM</p>
      <h1 style="font-size:24px">{escape(heading)}</h1>
      <p style="line-height:1.6">{escape(message)}</p>
      <p style="margin:28px 0"><a href="{escape(action_url, quote=True)}" style="background:#173b61;color:#fff;padding:13px 20px;border-radius:8px;text-decoration:none">{escape(action_label)}</a></p>
      <p style="font-size:12px;color:#667085">If you did not request this, you can safely ignore this email.</p>
    </div>
    """
    try:
        response = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.resend_from_email,
                "to": [to_email],
                "subject": subject,
                "html": html,
            },
            timeout=10,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=503,
            detail="Email delivery is temporarily unavailable. Please try again later.",
            headers={"Retry-After": "60"},
        ) from exc
