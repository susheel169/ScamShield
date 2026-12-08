from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select

from app import schemas as s
from app.api.deps import AccountUser, DB
from app.core import security as sec
from app.models import User
from app.services import accounts

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/csrf", response_model=s.CsrfToken)
def csrf(req: Request, res: Response):
    """Get a browser-bound token for the next mutation. Supply it in X-CSRF-Token."""
    return {"token": sec.csrf_token(req, res)}


@router.post("/register", status_code=201, response_model=s.Account)
def register(data: s.Registration, req: Request, res: Response, db: DB):
    """Create a standard account and rotate the browser session."""
    accounts.rate_limit(db, "register", accounts.peer(req), data.email)
    user = accounts.create_account(db, data)
    accounts.issue_session(db, user, req, res)
    return accounts.view_account(db, user)


@router.post("/login", response_model=s.Account)
def login(data: s.Login, req: Request, res: Response, db: DB):
    accounts.rate_limit(db, "login", accounts.peer(req), data.email)
    user = db.scalar(select(User).where(User.email == data.email).with_for_update())
    valid = sec.verify_password(user.password_hash if user else None, data.password)
    if not valid or not user or not user.active:
        accounts.audit(db, "authentication.failed")
        db.commit()
        raise HTTPException(401, "Email or password is incorrect.")
    if sec.hasher.check_needs_rehash(user.password_hash):
        user.password_hash = sec.hash_password(data.password)
    accounts.audit(db, "account.signed_in", user.id)
    accounts.issue_session(db, user, req, res)
    return accounts.view_account(db, user)


@router.get("/me", response_model=s.Account)
def me(user: AccountUser, db: DB):
    return accounts.view_account(db, user)


@router.post("/logout", status_code=204)
def logout(req: Request, res: Response, user: AccountUser, db: DB):
    accounts.revoke_cookie_session(db, req)
    accounts.audit(db, "account.signed_out", user.id)
    db.commit()
    sec.clear_cookie(res, "session")
    sec.clear_cookie(res, "gate")


@router.post("/password", status_code=204)
def change_password(data: s.ChangePassword, req: Request, res: Response, user: AccountUser, db: DB):
    """Changing a password signs out all browser sessions."""
    accounts.rate_limit(db, "password", accounts.peer(req), str(user.id))
    user = accounts.current_user(db, req, lock=True)
    db.refresh(user)
    if not sec.verify_password(user.password_hash, data.current_password):
        accounts.audit(db, "password.change_denied", user.id)
        db.commit()
        raise HTTPException(400, "Unable to change the password with those details.")
    if data.current_password == data.new_password:
        raise HTTPException(422, "Choose a different new password.")
    user.password_hash = sec.hash_password(data.new_password)
    accounts.revoke_all(db, user.id)
    accounts.audit(db, "password.changed", user.id)
    db.commit()
    sec.clear_cookie(res, "session")
    sec.clear_cookie(res, "gate")
