"""The dependency that turns a bearer token into the signed-in user."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.security import read_access_token
from app.config import Settings, get_settings
from app.db import get_session

# auto_error=False: a missing token is reported below, in the same format as a bad one.
_bearer = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)

# scope="function": the transaction is committed before the response is sent, so a client
# that reads a record right after creating it always finds it.
DbSession = Annotated[Session, Depends(get_session, scope="function")]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sign in to use this endpoint.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Depends(_bearer)],
) -> User:
    if not token:
        raise _unauthorized()
    user_id = read_access_token(token, secret=settings.jwt_secret or "")
    user = session.get(User, user_id) if user_id else None
    if user is None:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
