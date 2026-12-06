"""Dashboard user accounts: password hashing, session tokens, role checks, and
which containers a user is allowed to see.

Two roles:
  super - manages organisations/apps/users, sees every container, and is the
          only role that receives and decides approval requests.
  user  - sees only the organisations they've been granted, with those
          organisations' containers, logs and incidents.

Sessions are opaque random bearer tokens; only their sha256 is stored, so a
leaked database doesn't hand out live sessions.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import App, AppContainer, User, UserOrg, UserSession, get_db, utcnow

logger = logging.getLogger(__name__)

ROLE_SUPER = "super"
ROLE_USER = "user"
ROLES = {ROLE_SUPER, ROLE_USER}

_PBKDF2_ITERATIONS = 260_000

ContainerKey = tuple[str, str]  # (agent_id, container_name)


# ---------- Passwords ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), expected)


# ---------- Sessions ----------

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            expires_at=utcnow() + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    return token


def delete_session(db: Session, token: str) -> None:
    session = db.scalar(select(UserSession).where(UserSession.token_hash == _token_hash(token)))
    if session is not None:
        db.delete(session)
        db.commit()


def _bearer(authorization: str) -> str:
    scheme, _, token = authorization.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def current_token(authorization: str = Header(default="")) -> str:
    token = _bearer(authorization)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
    return token


def current_user(token: str = Depends(current_token), db: Session = Depends(get_db)) -> User:
    session = db.scalar(select(UserSession).where(UserSession.token_hash == _token_hash(token)))
    if session is None or session.expires_at < utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session expired, sign in again")
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account no longer exists")
    return user


def require_super(user: User = Depends(current_user)) -> User:
    if user.role != ROLE_SUPER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "super user only")
    return user


# ---------- Access scoping ----------

def accessible_org_ids(db: Session, user: User) -> set[int] | None:
    """None means unrestricted (super user)."""
    if user.role == ROLE_SUPER:
        return None
    return set(db.scalars(select(UserOrg.org_id).where(UserOrg.user_id == user.id)))


def accessible_containers(db: Session, user: User) -> set[ContainerKey] | None:
    """Containers this user may see. None means unrestricted (super user)."""
    if user.role == ROLE_SUPER:
        return None
    rows = db.execute(
        select(AppContainer.agent_id, AppContainer.container_name)
        .join(App, App.id == AppContainer.app_id)
        .join(UserOrg, UserOrg.org_id == App.org_id)
        .where(UserOrg.user_id == user.id)
    ).all()
    return {(r[0], r[1]) for r in rows}


def require_container_access(db: Session, user: User, agent_id: str, container_name: str) -> None:
    allowed = accessible_containers(db, user)
    if allowed is not None and (agent_id, container_name) not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "you don't have access to this container")


# ---------- Bootstrap ----------

def ensure_initial_super_user(db: Session) -> None:
    """Make sure someone can sign in on a fresh install."""
    if db.scalar(select(User).where(User.role == ROLE_SUPER)) is not None:
        return
    password = settings.admin_password
    generated = not password
    if generated:
        password = secrets.token_urlsafe(12)
    db.add(User(username=settings.admin_username, password_hash=hash_password(password), role=ROLE_SUPER))
    db.commit()
    if generated:
        logger.warning(
            "created super user '%s' with generated password: %s  (set ADMIN_PASSWORD in hub/.env to choose one)",
            settings.admin_username,
            password,
        )
    else:
        logger.info("created super user '%s' from ADMIN_USERNAME/ADMIN_PASSWORD", settings.admin_username)
