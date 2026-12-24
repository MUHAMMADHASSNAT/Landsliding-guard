"""Passwords (bcrypt), JWT bearer tokens, role checks, rate limiting, audit log."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditLog, User
from .settings import settings

ALGO = "HS256"
bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.token_minutes)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, settings.secret_key, algorithm=ALGO)


def current_user_optional(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                          db: Session = Depends(get_db)) -> User | None:
    if not cred:
        return None
    try:
        data = jwt.decode(cred.credentials, settings.secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token")
    user = db.get(User, int(data["sub"]))
    if not user or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user disabled")
    return user


def current_user(user: User | None = Depends(current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "login required")
    return user


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"needs role: {' or '.join(roles)}")
        return user
    return dep


class RateLimiter:
    """Sliding-window limiter keyed by client IP + bucket (in memory, one process).
    For several API workers, move this to Redis."""

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()
        self.enabled = True

    def __call__(self, bucket: str, limit: int, per_seconds: int):
        def dep(request: Request) -> None:
            if not self.enabled:
                return
            ip = request.client.host if request.client else "?"
            key = f"{bucket}:{ip}"
            t = time.monotonic()
            with self.lock:
                q = self.hits[key]
                while q and t - q[0] > per_seconds:
                    q.popleft()
                if len(q) >= limit:
                    raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many requests, please wait")
                q.append(t)
        return dep

    def reset(self) -> None:
        with self.lock:
            self.hits.clear()


limiter = RateLimiter()


def audit(db: Session, user: User | None, action: str, target: str = "", detail: dict | None = None,
          request: Request | None = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, target=target, detail=detail or {},
                    ip=(request.client.host if request and request.client else "")))
