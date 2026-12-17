import hashlib
import hmac
import os
import secrets
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from database import get_db
from models import User, UserSession

COOKIE_NAME = "session"
ITERATIONS = 600_000


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return salt.hex() + "$" + digest.hex()


def verify_password(password, stored):
    salt_hex, digest_hex = stored.split("$")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def create_session(db, user):
    token = secrets.token_hex(32)
    db.add(UserSession(token=token, user_id=user.id))
    db.commit()
    return token


def delete_session(db, token):
    db.query(UserSession).filter(UserSession.token == token).delete()
    db.commit()


def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    session = db.get(UserSession, token)
    return session.user if session else None


def require_user(user: User | None = Depends(get_current_user)):
    if user is None:
        raise HTTPException(status_code=401, detail="Требуется вход в аккаунт")
    return user


def require_admin(user: User = Depends(require_user)):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Недостаточно прав")
    return user
