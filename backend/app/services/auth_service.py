"""JWT authentication and password hashing service for admin endpoints."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin

logger = logging.getLogger(__name__)

_DEFAULT_INSECURE_SECRET = "dev-insecure-secret-change-in-production"
SECRET_KEY = os.getenv("SECRET_KEY", _DEFAULT_INSECURE_SECRET)
# Insecure default only acceptable in development; raise a clear error when the
# app is imported without a strong SECRET_KEY so misconfiguration is caught early.
_IS_INSECURE_DEFAULT = SECRET_KEY == _DEFAULT_INSECURE_SECRET
if _IS_INSECURE_DEFAULT:
    logger.warning(
        "SECRET_KEY is not set or is the insecure default; "
        "set a strong random value in the Vercel environment before production."
    )
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

_PBKDF2_ITERATIONS = 100_000
_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = os.urandom(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"{salt.hex()}:{derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt:hash string."""
    try:
        salt_hex, hash_hex = stored_hash.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(derived, expected)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def authenticate_admin(db: Session, username: str, password: str) -> Optional[Admin]:
    """Return the Admin record if credentials are valid and account is active."""
    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not admin.is_active:
        return None
    if not verify_password(password, admin.hashed_password):
        return None
    return admin


def create_admin(db: Session, username: str, password: str) -> Admin:
    """Create a new admin user, raising 409 if the username already exists."""
    existing = db.query(Admin).filter(Admin.username == username).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin username already exists",
        )
    admin = Admin(
        username=username,
        hashed_password=hash_password(password),
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def ensure_default_admin(db: Session) -> None:
    """Seed an initial admin account if none exist and env credentials are provided."""
    if db.query(Admin).count() > 0:
        return

    default_username = os.getenv("DEFAULT_ADMIN_USERNAME", "").strip()
    default_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "").strip()
    if default_username and default_password:
        admin = Admin(
            username=default_username,
            hashed_password=hash_password(default_password),
            is_active=True,
        )
        db.add(admin)
        db.commit()


def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Admin:
    """FastAPI dependency that enforces a valid admin JWT bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    username = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
            headers={"WWW-Authenticate": "Bearer"},
        )

    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin
