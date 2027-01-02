"""JWT authentication endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Literal
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.config import settings
from backend.login_limiter import login_limiter
from backend.models.database import get_db
from backend.models.user import User
from backend.media_auth import issue_media_ticket

router = APIRouter(prefix="/api/auth", tags=["Auth"])

import bcrypt

def _hash_password(password: str) -> str:
    """Hash password using bcrypt directly."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def _verify_password(password: str, hashed: str) -> bool:
    """Verify password against bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
oauth2_optional = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login",
    auto_error=False,
)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool = False


class UserInfo(BaseModel):
    id: int
    username: str
    role: str
    must_change_password: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class MediaTicketRequest(BaseModel):
    scope: Literal["video_stream", "snapshot", "websocket"]
    resource: str


_MEDIA_RESOURCE_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,128}$")


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.token_expire_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm="HS256")


def _password_change_required_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Password change required",
    )


def _get_user_from_token(
    token: str,
    db: Session,
    *,
    allow_pending_password_change: bool = False,
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.username == username).first()
    if user is None or not getattr(user, "is_active", True):
        raise credentials_exception
    token_version = payload.get("ver", 0)
    if token_version != getattr(user, "token_version", 0):
        raise credentials_exception
    if (
        getattr(user, "must_change_password", False)
        and not allow_pending_password_change
    ):
        raise _password_change_required_exception()
    return user


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode JWT token and return the current user."""
    return _get_user_from_token(token, db)


def is_session_valid(
    db: Session,
    user_id: int,
    expected_token_version: int,
) -> bool:
    """Re-check a live session against the current user row."""
    user = db.get(User, user_id)
    return bool(
        user is not None
        and getattr(user, "is_active", False)
        and not getattr(user, "must_change_password", False)
        and int(getattr(user, "token_version", 0) or 0)
        == int(expected_token_version or 0)
    )


async def _close_user_websockets(user_id: int, reason: str) -> None:
    """Close active WebSockets for one user, if the manager is initialized."""
    from backend.api.ws import manager

    await manager.close_user(user_id, reason=reason)


def get_current_user_allow_password_change(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate a pending-password user for bootstrap-only endpoints."""
    return _get_user_from_token(
        token,
        db,
        allow_pending_password_change=True,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """Authenticate with username/password, returns JWT token."""
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}|{form_data.username.strip().lower()}"
    retry_after = login_limiter.retry_after(rate_key)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not _verify_password(form_data.password, user.hashed_password):
        login_limiter.record_failure(rate_key)
        try:
            record_audit(
                db,
                actor=form_data.username,
                action="auth.login_failed",
                target=form_data.username,
                request=request,
            )
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user",
        )

    login_limiter.reset(rate_key)
    must_change_password = bool(
        getattr(user, "must_change_password", False)
    )
    token = create_access_token(data={
        "sub": user.username,
        "role": user.role,
        "ver": int(getattr(user, "token_version", 0)),
    })
    record_audit(
        db,
        actor=user.username,
        action="auth.login",
        target=user.username,
        request=request,
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        must_change_password=must_change_password,
    )


@router.get("/me", response_model=UserInfo)
def get_me(
    current_user: User = Depends(get_current_user_allow_password_change),
):
    """Return current authenticated user info."""
    return UserInfo(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        must_change_password=bool(
            getattr(current_user, "must_change_password", False)
        ),
    )


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user_allow_password_change),
    db: Session = Depends(get_db),
):
    """Change the current password and clear the bootstrap requirement."""
    if not _verify_password(
        request.current_password,
        current_user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if request.new_password == request.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from current password",
        )
    if len(request.new_password) < settings.password_min_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "New password must be at least "
                f"{settings.password_min_length} characters"
            ),
        )
    if request.new_password == "admin123":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The demo password cannot be used in production",
        )

    current_user.hashed_password = _hash_password(request.new_password)
    current_user.must_change_password = False
    current_user.token_version = (
        int(getattr(current_user, "token_version", 0)) + 1
    )
    record_audit(
        db,
        actor=current_user.username,
        action="auth.password_change",
        target=current_user.username,
        request=http_request,
    )
    db.commit()
    await _close_user_websockets(
        current_user.id,
        "Password changed; sign in again",
    )
    return {"status": "password_changed"}


@router.post("/media-ticket")
def create_media_ticket(
    request: MediaTicketRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Issue an opaque short-lived ticket for browser media transports."""
    resource = request.resource.strip()
    if not _MEDIA_RESOURCE_RE.fullmatch(resource):
        raise HTTPException(status_code=400, detail="Invalid media resource")
    ticket, expires_at = issue_media_ticket(
        db,
        current_user,
        scope=request.scope,
        resource=resource,
    )
    record_audit(
        db,
        actor=current_user.username,
        action="auth.media_ticket",
        target=resource,
        detail={"scope": request.scope},
        request=http_request,
    )
    db.commit()
    return {
        "ticket": ticket,
        "scope": request.scope,
        "resource": resource,
        "expires_at": datetime.fromtimestamp(
            expires_at,
            tz=timezone.utc,
        ).isoformat(),
    }


# --- Role enforcement ---

ROLES = {"admin", "operator", "viewer"}

# Operator and viewer cannot touch these even with a write method.
_ADMIN_ONLY_PREFIXES = (
    "/api/auth/users",
    "/api/alerts/rules",
    "/api/bindings",
    "/api/integrations/dead-letters",
    "/api/audit",
    "/api/maintenance",
)


def require_role(*allowed: str):
    """Dependency factory: require one of the given roles."""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role",
            )
        return user

    return dependency


def enforce_access(
    request: Request,
    user: User = Depends(get_current_user),
) -> User:
    """Central role policy for protected routers.

    - admin: full access
    - operator: business writes, but not user/alert-rule/binding/audit config
    - viewer: GET/HEAD/OPTIONS only
    """
    if user.role == "admin":
        return user

    path = request.url.path
    if any(path.startswith(prefix) for prefix in _ADMIN_ONLY_PREFIXES):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role",
        )

    if user.role == "viewer":
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer role is read-only",
        )

    if user.role == "operator":
        return user

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Unknown role",
    )


# --- User management (admin only) ---

users_router = APIRouter(
    prefix="/api/auth/users",
    tags=["Users"],
    dependencies=[Depends(require_role("admin"))],
)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=12)
    role: Literal["admin", "operator", "viewer"] = "operator"


class UserUpdateRequest(BaseModel):
    role: Literal["admin", "operator", "viewer"] | None = None
    password: str | None = Field(default=None, min_length=12)
    is_active: bool | None = None


def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "is_active": bool(getattr(user, "is_active", True)),
        "must_change_password": bool(
            getattr(user, "must_change_password", False)
        ),
        "created_at": (
            user.created_at.isoformat() if user.created_at else None
        ),
    }


def _active_admin_count(db: Session) -> int:
    return (
        db.query(User)
        .filter(User.role == "admin", User.is_active.is_(True))
        .count()
    )


@users_router.get("")
@users_router.get("/")
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.id.asc()).all()
    return {"users": [_user_dict(user) for user in users]}


@users_router.post("")
@users_router.post("/")
def create_user(
    request: UserCreateRequest,
    http_request: Request,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == request.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")

    user = User(
        username=request.username,
        hashed_password=_hash_password(request.password),
        role=request.role,
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        actor=current_user.username,
        action="user.create",
        target=request.username,
        after=_user_dict(user),
        request=http_request,
    )
    db.commit()
    db.refresh(user)
    return _user_dict(user)


@users_router.patch("/{user_id}")
async def update_user(
    user_id: int,
    request: UserUpdateRequest,
    http_request: Request,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    removing_admin = (
        user.role == "admin"
        and (
            (request.role is not None and request.role != "admin")
            or request.is_active is False
        )
    )
    if removing_admin and _active_admin_count(db) <= 1:
        raise HTTPException(
            status_code=400,
            detail="Cannot remove the last active admin",
        )

    before = _user_dict(user)
    old_role = user.role
    old_active = bool(user.is_active)
    security_changed = False
    if request.role is not None:
        user.role = request.role
        security_changed = security_changed or request.role != old_role
    if request.is_active is not None:
        user.is_active = request.is_active
        security_changed = security_changed or bool(request.is_active) != old_active
    if request.password is not None:
        user.hashed_password = _hash_password(request.password)
        user.must_change_password = True
        security_changed = True
    if security_changed:
        user.token_version = int(getattr(user, "token_version", 0)) + 1

    record_audit(
        db,
        actor=current_user.username,
        action="user.update",
        target=user.username,
        before=before,
        after=_user_dict(user),
        request=http_request,
    )
    db.commit()
    db.refresh(user)
    if security_changed:
        await _close_user_websockets(
            user.id,
            "Session revoked by administrator",
        )
    return _user_dict(user)
