"""Sign-up and sign-in routes."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.envelope import ApiResponse, ok
from app.auth.deps import CurrentUser, DbSession
from app.auth.models import User
from app.auth.schemas import AuthOut, Credentials, TokenOut, UserOut
from app.auth.security import create_access_token, hash_password, verify_password
from app.config import Settings, get_settings

LOGIN_FAILED = "Wrong email or password."
# A reserved domain that can never receive mail, so a demo address is never a real person.
DEMO_EMAIL_DOMAIN = "demo.invalid"

router = APIRouter(prefix="/api/auth", tags=["auth"])

AppSettings = Annotated[Settings, Depends(get_settings)]


def _token_for(user: User, settings: Settings) -> str:
    return create_access_token(
        user.id, secret=settings.jwt_secret or "", minutes=settings.access_token_minutes
    )


def _authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    # The hash is always checked, so the reply takes equally long for an unknown email.
    if not verify_password(password, user.password_hash if user else None) or user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=LOGIN_FAILED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post("/register", response_model=ApiResponse[AuthOut], status_code=status.HTTP_201_CREATED)
def register(
    payload: Credentials, session: DbSession, settings: AppSettings
) -> ApiResponse[AuthOut]:
    """Create an account and sign in. Each account sees only its own orders."""
    user = User(email=payload.email.lower(), password_hash=hash_password(payload.password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="An account with this email exists."
        ) from exc
    return ok(AuthOut(access_token=_token_for(user, settings), user=UserOut.model_validate(user)))


@router.post("/login", response_model=ApiResponse[AuthOut])
def login(payload: Credentials, session: DbSession, settings: AppSettings) -> ApiResponse[AuthOut]:
    """Sign in with email and password. Send the token as `Authorization: Bearer <token>`."""
    user = _authenticate(session, payload.email, payload.password)
    return ok(AuthOut(access_token=_token_for(user, settings), user=UserOut.model_validate(user)))


@router.post("/token", response_model=TokenOut, include_in_schema=False)
def docs_token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: DbSession,
    settings: AppSettings,
) -> TokenOut:
    """Form login for the API docs 'Authorize' button. The username is the email."""
    user = _authenticate(session, form.username, form.password)
    return TokenOut(access_token=_token_for(user, settings))


@router.post("/demo", response_model=ApiResponse[AuthOut], status_code=status.HTTP_201_CREATED)
def demo(session: DbSession, settings: AppSettings) -> ApiResponse[AuthOut]:
    """Start a demo session without signing up.

    Each call creates a new, separate demo user with its own empty order list. The account has
    a random password that nobody knows, so it can only be used through the returned token.
    """
    user = User(
        email=f"demo-{secrets.token_hex(6)}@{DEMO_EMAIL_DOMAIN}",
        password_hash=hash_password(secrets.token_urlsafe(32)),
    )
    session.add(user)
    session.flush()
    return ok(AuthOut(access_token=_token_for(user, settings), user=UserOut.model_validate(user)))


@router.get("/me", response_model=ApiResponse[UserOut])
def me(user: CurrentUser) -> ApiResponse[UserOut]:
    return ok(UserOut.model_validate(user))
