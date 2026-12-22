"""Alerts: in-app (always), email and Telegram (optional). Grouped, threshold by priority, never sent twice."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from .findings import PRIORITY_RANK
from .models import Finding, Setting, now

DEFAULTS = {"email_min_priority": "P1", "telegram_min_priority": "P1", "in_app_min_priority": "P1",
            "mode": "immediate", "max_per_message": 8, "paused": False}


def get_settings(db: Session) -> dict:
    row = db.get(Setting, "notifications")
    return {**DEFAULTS, **(row.value if row else {})}


def save_settings(db: Session, value: dict) -> dict:
    clean = {k: value[k] for k in DEFAULTS if k in value}
    for k in ("email_min_priority", "telegram_min_priority", "in_app_min_priority"):
        if k in clean and clean[k] not in PRIORITY_RANK and clean[k] != "off":
            raise ValueError(f"{k} must be P0-P3 or off")
    if "mode" in clean and clean["mode"] not in ("immediate", "hourly", "daily"):
        raise ValueError("mode must be immediate, hourly or daily")
    row = db.get(Setting, "notifications") or Setting(key="notifications", value={})
    row.value = {**get_settings(db), **clean}
    db.add(row)
    db.commit()
    return row.value


def channels() -> dict:
    return {"in_app": True, "email": bool(settings.smtp_host and settings.smtp_from and settings.ceo_alert_email),
            "telegram": bool(settings.telegram_bot_token and settings.telegram_chat_id)}


def _line(f: Finding) -> str:
    return f"[{f.priority}] {f.title} ({f.category}, confidence {f.confidence}%)\n   → {f.recommendation[:240]}"


def _message(items: list[Finding]) -> tuple[str, str]:
    top = min(items, key=lambda f: PRIORITY_RANK[f.priority])
    subject = (f"AI SEO CEO {top.priority}: {top.title}" if len(items) == 1
               else f"AI SEO CEO: {len(items)} new findings (highest {top.priority})")
    body = "\n\n".join(_line(f) for f in items)
    body += f"\n\nOpen the AI CEO Command Center for evidence and sources: {settings.app_public_url}/ceo"
    return subject[:200], body


def _send_email(subject: str, body: str) -> str:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, settings.smtp_from, settings.ceo_alert_email
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as s:
            if settings.smtp_use_tls:
                s.starttls()
            if settings.smtp_username:
                s.login(settings.smtp_username, settings.smtp_password)
            s.send_message(msg)
        return "sent"
    except (smtplib.SMTPException, OSError) as e:
        return f"failed: {e}"[:200]


def _send_telegram(text: str) -> str:
    try:
        r = httpx.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                       json={"chat_id": settings.telegram_chat_id, "text": text[:3900], "disable_web_page_preview": True},
                       timeout=20)
        return "sent" if r.status_code == 200 else f"failed: HTTP {r.status_code}"
    except httpx.HTTPError as e:
        return f"failed: {type(e).__name__}"


def dispatch(db: Session, force: bool = False) -> dict:
    """Send pending alerts for findings that passed a channel's threshold and were not sent on it yet."""
    cfg = get_settings(db)
    ch = channels()
    out = {"email": 0, "telegram": 0, "results": []}
    if cfg["paused"] and not force:
        return out
    if cfg["mode"] != "immediate" and not force:
        last = (db.get(Setting, "notify_last_digest") or Setting(value={})).value.get("at")
        from datetime import datetime, timedelta
        gap = timedelta(hours=1 if cfg["mode"] == "hourly" else 24)
        if last and now() - datetime.fromisoformat(last) < gap:
            return out
    pending = db.query(Finding).filter(Finding.status.in_(["new", "saved"])).order_by(Finding.id).limit(500).all()
    for name, key in (("email", "email_min_priority"), ("telegram", "telegram_min_priority")):
        if not ch[name] or cfg[key] == "off":
            continue
        limit = PRIORITY_RANK[cfg[key]]
        items = [f for f in pending if PRIORITY_RANK[f.priority] <= limit and not (f.notified or {}).get(name)]
        if not items:
            continue
        items.sort(key=lambda f: PRIORITY_RANK[f.priority])
        batch = items[: int(cfg["max_per_message"])]
        subject, body = _message(batch)
        result = _send_email(subject, body) if name == "email" else _send_telegram(subject + "\n\n" + body)
        out["results"].append(f"{name}: {result}")
        if result == "sent":
            stamp = now().isoformat()
            for f in items:  # the rest are summarised as grouped; not sent again one by one
                f.notified = {**(f.notified or {}), name: stamp}
            out[name] = len(items)
    if cfg["mode"] != "immediate":
        row = db.get(Setting, "notify_last_digest") or Setting(key="notify_last_digest", value={})
        row.value = {"at": now().isoformat()}
        db.add(row)
    db.commit()
    return out


def unread(db: Session) -> dict:
    cfg = get_settings(db)
    lim = PRIORITY_RANK.get(cfg["in_app_min_priority"], 3)
    rows = db.query(Finding.priority).filter(Finding.status == "new").all()
    counts = {p: 0 for p in PRIORITY_RANK}
    for (p,) in rows:
        if PRIORITY_RANK[p] <= lim:
            counts[p] += 1
    return {"total": sum(counts.values()), "by_priority": counts}
