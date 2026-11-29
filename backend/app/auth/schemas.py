"""Request and response models for sign-up and sign-in."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

Password = Annotated[
    str, StringConstraints(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: EmailStr
    password: Password


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str


class AuthOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class TokenOut(BaseModel):
    """The plain OAuth2 reply that the API docs 'Authorize' button expects."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
