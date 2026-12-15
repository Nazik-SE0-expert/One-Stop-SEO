"""Execution service: applies a change ONLY after a human approved it (report Section 5.5).

  * Generated-site page fields: previous value is backed up, the change applied, then validated.
    Failed validation rolls the change back automatically.
  * External websites: no CMS integration exists yet, so approved changes are marked 'manual_required'.
  * Email campaigns: sent via SMTP if configured, only to consenting, subscribed contacts, with an
    unsubscribe line. Otherwise 'manual_required'.
  * WhatsApp campaigns: no WhatsApp Business API integration yet -> 'manual_required'.
"""
import smtplib
from email.message import EmailMessage

from sqlalchemy import select

from ..agents.marketing import eligible_contacts
from ..agents.website import validate_page_change
from ..config import settings
from ..models import Approval, Contact, GeneratedPage, Project


def execute(db, approval: Approval) -> None:
    project = db.get(Project, approval.project_id)
    if approval.action_type == "update_page_field":
        _apply_page_field(db, project, approval)
    elif approval.action_type == "wordpress_update":
        _apply_wordpress(db, approval)
    elif approval.action_type == "send_outreach":
        _send_outreach(db, project, approval)
    elif approval.action_type == "update_external_page":
        approval.execution_status = "manual_required"
        approval.execution_detail = ("No CMS integration is connected, so this change was not applied "
                                     "automatically. Apply it in your website editor.")
    elif approval.action_type == "approve_content":
        label = (approval.payload or {}).get("label", {})
        approval.execution_status = "applied"
        approval.execution_detail = (f"Draft approved. It stays labelled '{label.get('text', 'AI-generated')}'. "
                                     "Publish it on your website yourself; no CMS is connected.")
    elif approval.action_type == "send_campaign":
        if approval.payload.get("channel") == "email":
            _send_email_campaign(db, project, approval)
        else:
            approval.execution_status = "manual_required"
            approval.execution_detail = ("No WhatsApp Business API integration is configured. The approved message "
                                         "was not sent. Submit the template to WhatsApp and send it from an "
                                         "authorised provider.")
    else:
        approval.execution_status, approval.execution_detail = "failed", f"Unknown action {approval.action_type}"
    db.commit()


def _apply_page_field(db, project, approval: Approval) -> None:
    pages = db.scalars(select(GeneratedPage).where(GeneratedPage.project_id == project.id)).all()
    page = next((p for p in pages if p.slug == approval.target), None)
    if not page or approval.field not in ("title", "meta_description", "h1"):
        approval.execution_status, approval.execution_detail = "failed", "Target page or field no longer exists."
        return
    approval.backup_value = getattr(page, approval.field)
    setattr(page, approval.field, approval.proposed_value)
    db.flush()
    ok, detail = validate_page_change(project, page, approval.field, approval.proposed_value, pages)
    if ok:
        approval.execution_status, approval.execution_detail = "applied", detail
    else:
        setattr(page, approval.field, approval.backup_value)
        approval.execution_status = "rolled_back"
        approval.execution_detail = f"Validation failed, previous value restored. {detail}"


def _apply_wordpress(db, approval: Approval) -> None:
    import json
    from . import wordpress
    try:
        client = wordpress.client_for(db, approval.project_id)
        try:
            res = wordpress.apply_change(client, approval.payload or {}, approval.proposed_value)
        finally:
            client.close()
    except (wordpress.WPError, ValueError, KeyError) as e:
        approval.execution_status, approval.execution_detail = "failed", str(e)[:500]
        return
    approval.execution_status, approval.execution_detail = res["status"], res["detail"]
    approval.backup_value = json.dumps(res["backup"]) if res["backup"] else ""


def _send_outreach(db, project, approval: Approval) -> None:
    """One approved e-mail to one lead. Re-checks 'do not contact' at send time; SMTP only if configured."""
    from datetime import datetime, timezone
    from ..models import Lead
    lead = db.get(Lead, (approval.payload or {}).get("lead_id") or 0)
    if not lead or lead.project_id != project.id:
        approval.execution_status, approval.execution_detail = "failed", "The lead no longer exists."
        return
    if lead.do_not_contact:
        approval.execution_status, approval.execution_detail = "failed", "This lead is marked 'do not contact'. Not sent."
        return
    subject = (approval.payload or {}).get("subject") or "Hello"
    body = approval.proposed_value
    if not (settings.smtp_host and settings.smtp_from) or not lead.email:
        approval.execution_status = "manual_required"
        approval.execution_detail = ("Approved but not sent: " + ("no e-mail address for this lead. " if not lead.email else "")
                                     + ("no SMTP is configured. " if not (settings.smtp_host and settings.smtp_from) else "")
                                     + "Copy the message and send it yourself, then move the lead to 'contacted'.")
        return
    sender = project.business_name or project.project_name
    msg = EmailMessage()
    msg["From"] = f"{sender} <{settings.smtp_from}>"
    msg["To"] = lead.email
    msg["Subject"] = subject
    msg["List-Unsubscribe"] = f"<mailto:{settings.smtp_from}?subject=unsubscribe>"
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        approval.execution_status, approval.execution_detail = "failed", f"Sending failed: {str(e)[:200]}"
        return
    approval.execution_status, approval.execution_detail = "applied", f"Sent to {lead.email}."
    if lead.stage == "new":
        lead.stage = "contacted"
    lead.updated_at = datetime.now(timezone.utc)


def _rollback_wordpress(db, approval: Approval) -> None:
    import json
    from . import wordpress
    if not approval.backup_value:
        raise ValueError("No backup was kept for this change.")
    try:
        client = wordpress.client_for(db, approval.project_id)
        try:
            detail = wordpress.rollback_change(client, approval.payload or {}, json.loads(approval.backup_value))
        finally:
            client.close()
    except wordpress.WPError as e:
        raise ValueError(str(e)) from e
    approval.execution_status, approval.execution_detail = "rolled_back", detail
    db.commit()


def rollback(db, approval: Approval) -> None:
    if approval.action_type == "wordpress_update" and approval.execution_status == "applied":
        return _rollback_wordpress(db, approval)
    if approval.action_type != "update_page_field" or approval.execution_status != "applied":
        raise ValueError("Only applied page changes can be rolled back.")
    page = db.scalars(select(GeneratedPage).where(GeneratedPage.project_id == approval.project_id,
                                                  GeneratedPage.slug == approval.target)).first()
    if not page:
        raise ValueError("Page no longer exists.")
    setattr(page, approval.field, approval.backup_value)
    approval.execution_status = "rolled_back"
    approval.execution_detail = "Rolled back by user to the previous value."
    db.commit()


def _send_email_campaign(db, project, approval: Approval) -> None:
    if not (settings.smtp_host and settings.smtp_from):
        approval.execution_status = "manual_required"
        approval.execution_detail = "No email service (SMTP) is configured. The approved campaign was not sent."
        return
    draft = approval.payload.get("draft", {})
    # Re-check consent at send time: contacts may have unsubscribed since the draft was made.
    allowed = {c.id for c in eligible_contacts(db, project.id, "email")}
    recipients = [db.get(Contact, cid) for cid in approval.payload.get("contact_ids", []) if cid in allowed]
    subject = (draft.get("subject_lines") or ["(no subject)"])[0]
    sent, errors = 0, []
    sender_name = project.business_name or project.project_name
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        for c in recipients:
            msg = EmailMessage()
            msg["From"] = f"{sender_name} <{settings.smtp_from}>"
            msg["To"] = c.email
            msg["Subject"] = subject
            msg["List-Unsubscribe"] = f"<mailto:{settings.smtp_from}?subject=unsubscribe>"
            body = draft.get("body", "").replace("{{name}}", c.name or "there")
            msg.set_content(f"{body}\n\n--\nYou receive this because you agreed to hear from {sender_name}. "
                            f"To unsubscribe, reply with 'unsubscribe'.")
            try:
                smtp.send_message(msg)
                sent += 1
            except smtplib.SMTPException as e:
                errors.append(f"{c.email}: {e}")
    approval.execution_status = "applied" if not errors else "failed"
    approval.execution_detail = f"Sent {sent} of {len(recipients)} email(s)." + (
        f" Errors: {'; '.join(errors[:5])}" if errors else "")
