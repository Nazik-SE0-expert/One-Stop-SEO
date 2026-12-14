"""WhatsApp and Email Marketing agents. They only draft; sending requires consent, an integration and approval."""
from sqlalchemy import select

from ..models import Approval, Contact
from ..services import llm
from .base import Agent, AgentContext, AgentSkipped


def eligible_contacts(db, project_id: int, channel: str, tags: list[str] | None = None) -> list[Contact]:
    q = select(Contact).where(Contact.project_id == project_id, Contact.unsubscribed.is_(False))
    if channel == "email":
        q = q.where(Contact.email_consent.is_(True), Contact.email != "")
    else:
        q = q.where(Contact.whatsapp_consent.is_(True), Contact.phone != "")
    contacts = db.scalars(q).all()
    if tags:
        contacts = [c for c in contacts if set(tags) & set(c.tags or [])]
    return contacts


class MarketingAgent(Agent):
    def __init__(self, channel: str):
        self.channel = channel
        self.name = "Email Agent" if channel == "email" else "WhatsApp Agent"
        self.description = (
            "Drafts email campaigns with subject lines and follow-ups for consenting contacts; sends through SMTP "
            "only after you approve." if channel == "email" else
            "Drafts WhatsApp Business template messages with an opt-out line for consenting contacts; you approve "
            "before anything is sent.")

    def run(self, ctx: AgentContext) -> dict:
        objective = ctx.inputs.get("objective")
        if not objective:
            raise AgentSkipped("No campaign objective given.")
        tags = ctx.inputs.get("tags") or []
        audience = eligible_contacts(ctx.db, ctx.project.id, self.channel, tags)
        if self.channel == "email":
            schema = ('{"campaign_name": "...", "subject_lines": ["..."], "preview_text": "...", "body": "...", '
                      '"follow_ups": [{"send_after_days": 3, "subject": "...", "body": "..."}], '
                      '"suggested_send_time": "...", "notes": "..."}')
            rules = ("Write a marketing email. Plain, honest language; include a clear call to action. Do not "
                     "include an unsubscribe line (the platform adds it). Up to 2 follow-ups. Use {{name}} for the "
                     "recipient's name.")
            required = {"subject_lines": list, "body": str}
        else:
            schema = ('{"campaign_name": "...", "template_category": "marketing|utility", "message": "...", '
                      '"follow_ups": [{"send_after_days": 2, "message": "..."}], "suggested_send_time": "...", '
                      '"notes": "..."}')
            rules = ("Write a WhatsApp Business template message (under 600 characters), friendly and direct, with "
                     "an opt-out line such as 'Reply STOP to unsubscribe'. Use {{1}} for the recipient's name. "
                     "Note that marketing templates must be approved by WhatsApp before use.")
            required = {"message": str}
        draft = llm.complete_json(
            role=self.name,
            task=f"{rules} Campaign objective: {objective}. Use only the business facts given.",
            inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "objective": objective,
                                       "audience_description": ctx.inputs.get("audience", ""),
                                       "audience_size": len(audience)}),
            schema_hint=schema, required=required,
        )
        ctx.save_result(f"{self.channel}_campaign_draft", "ai", draft, source=llm.model_name())
        summary = (draft.get("subject_lines") or [""])[0] if self.channel == "email" else draft.get("message", "")[:200]
        ctx.db.add(Approval(
            project_id=ctx.project.id, task_id=ctx.workflow_task.id, action_type="send_campaign",
            target=f"{self.channel}: {len(audience)} consenting contact(s)", field=self.channel,
            current_value="", proposed_value=summary,
            reason=f"Campaign for objective: {objective}",
            payload={"channel": self.channel, "draft": draft, "contact_ids": [c.id for c in audience],
                     "tags": tags}))
        ctx.db.commit()
        ctx.shared["approvals_created"] = ctx.shared.get("approvals_created", 0) + 1
        return {"channel": self.channel, "eligible_contacts": len(audience)}
