"""Organisations (tenants) and team members.

Roles: owner (everything, incl. owners), admin (members + projects), member (projects), client_viewer (read-only).
A person must already have an account to be added; they are added by email (no email is sent).
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ROLES, Membership, Organization, Project, User
from ..security import get_current_user, log_action, membership, resolve_org

router = APIRouter(prefix="/api/orgs", tags=["organisations"])


class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class MemberIn(BaseModel):
    email: EmailStr
    role: str = "member"


class RoleIn(BaseModel):
    role: str


def _check_role(role: str) -> str:
    if role not in ROLES:
        raise HTTPException(422, f"Role must be one of: {', '.join(ROLES)}")
    return role


def _org_out(db: Session, org: Organization, role: str) -> dict:
    return {"id": org.id, "name": org.name, "role": role, "created_at": org.created_at.isoformat(),
            "members": db.scalar(select(func.count()).select_from(Membership).where(Membership.org_id == org.id)),
            "projects": db.scalar(select(func.count()).select_from(Project).where(Project.org_id == org.id))}


def _owners(db: Session, org_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Membership)
                     .where(Membership.org_id == org_id, Membership.role == "owner"))


@router.get("")
def list_orgs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resolve_org(db, user, None)  # makes sure a personal organisation exists
    rows = db.execute(select(Organization, Membership.role).join(Membership, Membership.org_id == Organization.id)
                      .where(Membership.user_id == user.id).order_by(Organization.id)).all()
    return [_org_out(db, org, role) for org, role in rows]


@router.post("", status_code=201)
def create_org(body: OrgIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = Organization(name=body.name.strip(), created_by=user.id)
    db.add(org)
    db.flush()
    db.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
    db.commit()
    log_action(db, "create_org", f"{org.id}: {org.name}", user.id)
    return _org_out(db, org, "owner")


@router.patch("/{org_id}")
def rename_org(org_id: int, body: OrgIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = resolve_org(db, user, org_id, manage=True)
    org.name = body.name.strip()
    db.commit()
    log_action(db, "rename_org", f"{org.id}: {org.name}", user.id)
    return _org_out(db, org, membership(db, user.id, org.id).role)


@router.get("/{org_id}/members")
def list_members(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resolve_org(db, user, org_id)
    rows = db.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                      .where(Membership.org_id == org_id).order_by(Membership.id)).all()
    return [{"user_id": u.id, "name": u.name, "email": u.email, "role": m.role, "since": m.created_at.isoformat()}
            for m, u in rows]


@router.post("/{org_id}/members", status_code=201)
def add_member(org_id: int, body: MemberIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resolve_org(db, user, org_id, manage=True)
    role = _check_role(body.role)
    if role == "owner" and membership(db, user.id, org_id).role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can add another owner")
    other = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if not other:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "No account uses this email yet. Ask them to sign up first, then add them.")
    if membership(db, other.id, org_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "This person is already a member")
    db.add(Membership(org_id=org_id, user_id=other.id, role=role))
    db.commit()
    log_action(db, "add_member", f"org {org_id}: user {other.id} as {role}", user.id)
    return {"user_id": other.id, "name": other.name, "email": other.email, "role": role}


def _target(db: Session, user: User, org_id: int, user_id: int) -> Membership:
    resolve_org(db, user, org_id, manage=True)
    target = membership(db, user_id, org_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if target.role == "owner" and membership(db, user.id, org_id).role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can change or remove an owner")
    return target


@router.patch("/{org_id}/members/{user_id}")
def change_role(org_id: int, user_id: int, body: RoleIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    target = _target(db, user, org_id, user_id)
    role = _check_role(body.role)
    if role == "owner" and membership(db, user.id, org_id).role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can make someone an owner")
    if target.role == "owner" and role != "owner" and _owners(db, org_id) == 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "An organisation needs at least one owner")
    target.role = role
    db.commit()
    log_action(db, "change_role", f"org {org_id}: user {user_id} -> {role}", user.id)
    return {"user_id": user_id, "role": role}


@router.delete("/{org_id}/members/{user_id}", status_code=204)
def remove_member(org_id: int, user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = _target(db, user, org_id, user_id)
    if target.role == "owner" and _owners(db, org_id) == 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "An organisation needs at least one owner")
    db.delete(target)
    db.commit()
    log_action(db, "remove_member", f"org {org_id}: user {user_id}", user.id)
