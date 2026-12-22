"""Small versioned schema migrations (portable: SQLite for dev, PostgreSQL in production).

`Base.metadata.create_all` creates new tables but never changes existing ones, so column changes and data
back-fills live here. Each step runs once; applied versions are recorded in `schema_migrations`.
Add new steps at the end of MIGRATIONS and never edit or reorder an applied one.
"""
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .models import Membership, Organization, Project, SchemaMigration, User


def _add_column(engine: Engine, table: str, column: str, ddl_type: str) -> None:
    cols = {c["name"] for c in inspect(engine).get_columns(table)}
    if column not in cols:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))


def _m1_project_org_column(engine: Engine, db: Session) -> None:
    _add_column(engine, "projects", "org_id", "INTEGER REFERENCES organizations(id)")


def _m2_personal_orgs(engine: Engine, db: Session) -> None:
    """Every existing user gets a personal organisation (owner); their projects move into it."""
    for user in db.scalars(select(User)).all():
        ensure_personal_org(db, user)
    db.commit()


def _m3_task_library_columns(engine: Engine, db: Session) -> None:
    _add_column(engine, "tasks", "title", "VARCHAR(300) DEFAULT ''")
    _add_column(engine, "tasks", "kept", "BOOLEAN DEFAULT FALSE")
    _add_column(engine, "tasks", "progress", "JSON")


def _m4_client_hunter_lead_columns(engine: Engine, db: Session) -> None:
    for col, ddl in [("campaign_id", "INTEGER"), ("city", "VARCHAR(160) DEFAULT ''"), ("rating", "FLOAT"),
                     ("reviews", "INTEGER"), ("maps_url", "VARCHAR(500) DEFAULT ''"), ("hours", "TEXT DEFAULT ''"),
                     ("on_google_maps", "BOOLEAN"), ("lead_score", "INTEGER"), ("temperature", "VARCHAR(10) DEFAULT ''"),
                     ("score_detail", "JSON"), ("analysis", "TEXT DEFAULT ''"), ("analysis_label", "VARCHAR(20) DEFAULT ''"),
                     ("wa_number", "VARCHAR(30) DEFAULT ''"), ("wa_optin", "BOOLEAN DEFAULT FALSE"),
                     ("wa_optin_source", "VARCHAR(300) DEFAULT ''"), ("interest", "VARCHAR(20) DEFAULT 'unknown'"),
                     ("qualified", "BOOLEAN DEFAULT FALSE"), ("last_contacted_at", "TIMESTAMP"), ("last_reply_at", "TIMESTAMP")]:
        _add_column(engine, "leads", col, ddl)


def _m6_approval_target_length(engine: Engine, db: Session) -> None:
    if engine.dialect.name == "postgresql":  # SQLite does not enforce VARCHAR lengths: nothing to change there
        db.execute(text("ALTER TABLE approvals ALTER COLUMN target TYPE VARCHAR(2000)"))
        db.flush()


def _m5_saved_keyword_columns(engine: Engine, db: Session) -> None:
    for col, ddl in [("list_id", "INTEGER REFERENCES keyword_lists(id)"), ("role", "VARCHAR(20) DEFAULT ''"),
                     ("cpc", "FLOAT"), ("meta", "JSON")]:
        _add_column(engine, "saved_keywords", col, ddl)


MIGRATIONS = [
    (1, "projects.org_id column", _m1_project_org_column),
    (2, "personal organisation per user + project back-fill", _m2_personal_orgs),
    (3, "tasks.title / kept / progress (Research Library, checkpoints)", _m3_task_library_columns),
    (4, "leads: Client Hunter columns (map facts, lead score, WhatsApp opt-in)", _m4_client_hunter_lead_columns),
    (5, "saved_keywords: list, role, CPC, data provenance (Keyword Research v2)", _m5_saved_keyword_columns),
    (6, "approvals.target up to 2000 characters (PostgreSQL enforces lengths)", _m6_approval_target_length),
]


def ensure_personal_org(db: Session, user: User) -> Organization:
    """Return the user's first organisation, creating a personal one if they have none.
    Projects the user created without an organisation are moved into it."""
    m = db.scalars(select(Membership).where(Membership.user_id == user.id).order_by(Membership.id)).first()
    if m:
        org = db.get(Organization, m.org_id)
    else:
        org = Organization(name=f"{user.name or 'My'} workspace"[:200], created_by=user.id)
        db.add(org)
        db.flush()
        db.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
    for p in db.scalars(select(Project).where(Project.user_id == user.id, Project.org_id.is_(None))).all():
        p.org_id = org.id
    db.flush()
    return org


def run_migrations(engine: Engine) -> list[int]:
    """Apply pending migrations; returns the versions applied now."""
    applied_now = []
    with Session(engine) as db:
        done = set(db.scalars(select(SchemaMigration.version)).all())
        for version, name, fn in MIGRATIONS:
            if version in done:
                continue
            fn(engine, db)
            db.add(SchemaMigration(version=version, name=name))
            db.commit()
            applied_now.append(version)
    return applied_now
