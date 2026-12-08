from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import require_csrf
from app.db import get_db
from app.models import User
from app.services.accounts import current_user, has_permission

DB = Annotated[Session, Depends(get_db)]


def browser_write(req: Request):
    if req.method not in {"GET", "HEAD", "OPTIONS"}:
        require_csrf(req)


def get_user(req: Request, db: DB) -> User:
    return current_user(db, req, lock=req.method not in {"GET", "HEAD", "OPTIONS"})


AccountUser = Annotated[User, Depends(get_user)]


def admin_permission(code: str):
    def check(user: AccountUser, db: DB) -> User:
        if not has_permission(db, user, code):
            raise HTTPException(403, "Administrator access is required.")
        return user

    return check
