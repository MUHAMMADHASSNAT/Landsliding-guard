"""Alert delivery: web push, email, Telegram; SMS only through an optional plug-in.

Every channel is off until its settings are filled in .env. Delivery results
(count sent / error per channel) are stored on the Alert row; nothing is faked.
"""
from __future__ import annotations

import importlib
import json
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from .models import Alert, Subscription
from .settings import settings

ORDER = {"yellow": 1, "orange": 2, "red": 3}
DISCLAIMER_EN = "Student research tool, not an official warning. Follow PDMA, NHA and local authorities."
DISCLAIMER_UR = "یہ طلبہ کا تحقیقی ٹول ہے، سرکاری وارننگ نہیں۔ پی ڈی ایم اے، این ایچ اے اور مقامی انتظامیہ کی ہدایات پر عمل کریں۔"


def _text(alert: Alert, lang: str) -> tuple[str, str]:
    if lang == "ur" and alert.title_ur:
        return alert.title_ur, f"{alert.body_ur}\n\n{DISCLAIMER_UR}"
    return alert.title_en, f"{alert.body_en}\n\n{DISCLAIMER_EN}"


def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
        s.starttls()
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)


def send_telegram(chat_id: str, text: str) -> None:
    r = httpx.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                   json={"chat_id": chat_id, "text": text}, timeout=20)
    r.raise_for_status()


def send_webpush(sub_json: str, title: str, body: str) -> None:
    from pywebpush import webpush  # optional dependency (pip install pywebpush)

    webpush(subscription_info=json.loads(sub_json), data=json.dumps({"title": title, "body": body}),
            vapid_private_key=settings.vapid_private_key, vapid_claims={"sub": settings.vapid_subject})


def load_sms_plugin():
    """settings.sms_plugin = 'package.module:ClassName'; the class needs .send(phone, text)."""
    if not settings.sms_plugin:
        return None
    mod, cls = settings.sms_plugin.split(":")
    return getattr(importlib.import_module(mod), cls)()


def channel_status() -> dict:
    return {"email": bool(settings.smtp_host and settings.smtp_from),
            "telegram": bool(settings.telegram_bot_token),
            "webpush": bool(settings.vapid_private_key and settings.vapid_public_key),
            "sms": bool(settings.sms_plugin)}


def deliver(db: Session, alert: Alert) -> dict:
    on = channel_status()
    result: dict = {}
    sms = None
    subs = db.query(Subscription).all()
    for s in subs:
        if ORDER.get(alert.level, 0) < ORDER.get(s.min_level, 2):
            continue
        ch = s.channel
        r = result.setdefault(ch, {"sent": 0, "failed": 0, "skipped": 0, "errors": []})
        if not on.get(ch):
            r["skipped"] += 1
            continue
        title, body = _text(alert, s.lang)
        try:
            if ch == "email":
                send_email(s.target, f"[LandslideGuard] {title}", body)
            elif ch == "telegram":
                send_telegram(s.target, f"{title}\n\n{body}")
            elif ch == "webpush":
                send_webpush(s.target, title, body)
            elif ch == "sms":
                sms = sms or load_sms_plugin()
                sms.send(s.target, f"{title}. {body}"[:300])
            r["sent"] += 1
        except Exception as e:  # noqa: BLE001
            r["failed"] += 1
            if len(r["errors"]) < 3:
                r["errors"].append(f"{type(e).__name__}: {str(e)[:120]}")
    return result
