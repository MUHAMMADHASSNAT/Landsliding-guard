from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import audit, check_password, current_user, hash_password, limiter, make_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role}


@router.post("/register", dependencies=[Depends(limiter("register", 5, 3600))])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(409, "email already registered")
    u = User(email=body.email.lower(), name=body.name.strip(), password_hash=hash_password(body.password),
             role="citizen")
    db.add(u)
    db.flush()
    audit(db, u, "register", u.email, request=request)
    db.commit()
    return {"token": make_token(u), "user": user_out(u)}


@router.post("/login", dependencies=[Depends(limiter("login", 10, 300))])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == body.email.lower()).first()
    if not u or not u.active or not check_password(body.password, u.password_hash):
        audit(db, None, "login_failed", body.email.lower(), request=request)
        db.commit()
        raise HTTPException(401, "wrong email or password")
    audit(db, u, "login", u.email, request=request)
    db.commit()
    return {"token": make_token(u), "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)
