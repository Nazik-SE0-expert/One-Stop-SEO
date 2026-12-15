from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..migrations import ensure_personal_org
from ..models import Membership, Organization, Project, User
from ..schemas import RegisterIn, TokenOut, UserOut
from ..security import create_access_token, get_current_user, hash_password, log_action, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    ensure_personal_org(db, user)  # every account starts with its own organisation (owner)
    db.commit()
    log_action(db, "register", user_id=user.id)
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == form.username.lower())).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    log_action(db, "login", user_id=user.id)
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.delete("/me", status_code=204)
def delete_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Privacy requirement (report 3.7): users can delete their account and all project data."""
    from .projects import delete_project_data
    for m in db.scalars(select(Membership).where(Membership.user_id == user.id)).all():
        others = db.scalars(select(Membership).where(Membership.org_id == m.org_id, Membership.user_id != user.id)).all()
        if not others:  # sole member: the organisation and all its projects go
            for p in db.scalars(select(Project).where(Project.org_id == m.org_id)).all():
                delete_project_data(db, p.id)
            db.delete(m)
            db.flush()
            db.delete(db.get(Organization, m.org_id))
            continue
        if m.role == "owner" and not any(o.role == "owner" for o in others):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "Make another member an owner of your organisation before deleting your account")
        db.delete(m)
    for p in db.scalars(select(Project).where(Project.user_id == user.id, Project.org_id.is_(None))).all():
        delete_project_data(db, p.id)
    db.flush()
    db.delete(user)
    db.commit()
