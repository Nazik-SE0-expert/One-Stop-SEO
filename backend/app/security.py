from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, Membership, Organization, Project, User

request_method: ContextVar[str] = ContextVar("request_method", default="GET")
READ_METHODS = {"GET", "HEAD", "OPTIONS"}
WRITE_ROLES = {"owner", "admin", "member"}
MANAGE_ROLES = {"owner", "admin"}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "exp": expires}, settings.secret_key, algorithm="HS256")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session",
                                 headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if not user:
        raise unauthorized
    return user


def membership(db: Session, user_id: int, org_id: int | None) -> Membership | None:
    if org_id is None:
        return None
    return db.scalars(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)).first()


def user_org_ids(db: Session, user: User) -> list[int]:
    return list(db.scalars(select(Membership.org_id).where(Membership.user_id == user.id)).all())


def get_owned_project(project_id: int, user: User, db: Session, write: bool | None = None) -> Project:
    """Tenant isolation (report Section 4.10): a project is visible only to members of its organisation.
    Foreign projects return 404 so ids are not revealed. Client viewers are read-only: any write request
    (POST/PUT/PATCH/DELETE, detected from the current request unless `write` is given) returns 403."""
    project = db.get(Project, project_id)
    m = membership(db, user.id, project.org_id) if project else None
    if not project or not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if write is None:
        write = request_method.get() not in READ_METHODS
    if write and m.role not in WRITE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role in this organisation is read-only")
    return project


def resolve_org(db: Session, user: User, org_id: int | None, manage: bool = False) -> Organization:
    """The organisation a request acts in: the one asked for (must be a member), else the user's first one."""
    from .migrations import ensure_personal_org
    if org_id is None:
        org = ensure_personal_org(db, user)
        db.commit()
        org_id = org.id
    m = membership(db, user.id, org_id)
    if not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation not found")
    needed = MANAGE_ROLES if manage else (WRITE_ROLES if request_method.get() not in READ_METHODS else None)
    if needed and m.role not in needed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role in this organisation does not allow this")
    return db.get(Organization, org_id)


def current_org_id(x_org_id: int | None = Header(default=None)) -> int | None:
    """Optional `X-Org-Id` header picks the organisation when a user belongs to several."""
    return x_org_id


def log_action(db: Session, action: str, detail: str = "", user_id: int | None = None,
               project_id: int | None = None) -> None:
    db.add(AuditLog(user_id=user_id, project_id=project_id, action=action, detail=detail))
    db.commit()


# ---------- secrets at rest (integration passwords/tokens) ----------
def _fernet():
    import base64
    import hashlib
    from cryptography.fernet import Fernet
    key = settings.token_encryption_key.strip()
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(("one-stop-seo:" + settings.secret_key).encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_secret(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt_secret(token: str) -> str:
    from cryptography.fernet import InvalidToken
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as e:
        raise ValueError("Stored secret cannot be decrypted (the encryption key changed). Reconnect the integration.") from e
