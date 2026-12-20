from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import COOKIE, current_user, hash_password, make_token, verify_password
from ..config import settings
from ..db import get_db
from ..models import User

router = APIRouter(prefix="/api/auth")


class Login(BaseModel):
    username: str
    password: str


class NewPassword(BaseModel):
    current_password: str
    new_password: str


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.get(User, body.username.strip())
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong user name or password.")
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, make_token(db, user.username), httponly=True, samesite="lax", secure=secure,
                        max_age=settings.session_hours * 3600, path="/")
    return {"username": user.username, "is_admin": user.is_admin}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"username": user.username, "is_admin": user.is_admin}


@router.post("/change-password")
def change_password(body: NewPassword, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "The current password is wrong.")
    if len(body.new_password) < 8:
        raise HTTPException(400, "Use at least 8 characters for the new password.")
    user.password_hash = hash_password(body.new_password)
    db.merge(user)
    db.commit()
    return {"ok": True}
