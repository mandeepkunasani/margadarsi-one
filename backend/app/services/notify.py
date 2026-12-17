"""Notification delivery. In-app is always delivered. External channels are attempted only when their
provider credentials are configured, and each channel's real outcome is recorded — never assumed."""
import logging
import smtplib
from email.message import EmailMessage
from typing import Iterable

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, User
from .infra import hub

log = logging.getLogger("margadarsi.notify")


def channel_status() -> dict:
    return {
        "in_app": "active",
        "email": "configured" if settings.SMTP_HOST and settings.SMTP_FROM else "not_configured",
        "sms": "configured" if settings.SMS_PROVIDER and settings.SMS_API_KEY else "not_configured",
        "whatsapp": "configured" if settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_ID else "not_configured",
        "push": "not_configured (requires the Android/iOS apps + FCM/APNs keys)",
    }


def _send_email(to: str, subject: str, body: str) -> str:
    if not (settings.SMTP_HOST and settings.SMTP_FROM):
        return "not_configured"
    if not to:
        return "no_address"
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, to, subject
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as s:
            s.starttls()
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
        return "sent"
    except Exception as e:  # record the real failure
        return f"failed: {e.__class__.__name__}"


def _send_whatsapp(phone: str, body: str) -> str:
    if not (settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_ID):
        return "not_configured"
    if not phone:
        return "no_address"
    try:
        num = phone if phone.startswith("91") or phone.startswith("+") else "91" + phone
        r = httpx.post(f"https://graph.facebook.com/v20.0/{settings.WHATSAPP_PHONE_ID}/messages",
                       headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
                       json={"messaging_product": "whatsapp", "to": num.lstrip("+"), "type": "text",
                             "text": {"body": body[:1000]}}, timeout=10)
        return "sent" if r.status_code < 300 else f"failed: HTTP {r.status_code}"
    except Exception as e:
        return f"failed: {e.__class__.__name__}"


def _send_sms(phone: str, body: str) -> str:
    if not (settings.SMS_PROVIDER and settings.SMS_API_KEY):
        return "not_configured"
    # A DLT-registered template and provider adapter are required in India before SMS can be sent.
    return "failed: sms adapter for provider '%s' must be completed with DLT template ids" % settings.SMS_PROVIDER


def deliver_otp(destination: str, code: str, purpose: str) -> str:
    text = f"Your Margadarsi One {purpose} code is {code}. It expires in 10 minutes."
    if "@" in destination:
        return _send_email(destination, "Margadarsi One verification code", text)
    return _send_sms(destination, text)


def notify(db: Session, user_ids: Iterable[int], title: str, body: str = "", category: str = "general",
           link: str = "", channels: tuple[str, ...] = ("email", "sms", "whatsapp"), loop=None) -> list[Notification]:
    out = []
    for uid in set(i for i in user_ids if i):
        user = db.get(User, uid)
        if not user or user.status != "active":
            continue
        prefs = user.notification_prefs or {}
        if category in (prefs.get("muted") or []):
            continue
        cat_prefs = prefs.get(category, {})
        delivery = {"in_app": "delivered"}
        for ch in channels:
            if cat_prefs.get(ch) is False:
                delivery[ch] = "disabled_by_user"
            elif ch == "email":
                delivery[ch] = _send_email(user.email or "", title, body)
            elif ch == "whatsapp":
                delivery[ch] = _send_whatsapp(user.phone or "", f"{title}\n{body}")
            elif ch == "sms":
                delivery[ch] = _send_sms(user.phone or "", f"{title}: {body}")
        n = Notification(user_id=uid, title=title[:200], body=body, category=category, link=link, delivery=delivery)
        db.add(n)
        out.append(n)
    db.flush()
    for n in out:
        hub.publish_threadsafe({"type": "notification", "user_id": n.user_id, "title": n.title, "body": n.body,
                                "category": n.category, "id": n.id}, loop)
    return out
