"""Authentication routes: register, login, and current user."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings
from ...core.exceptions import AppException
from ...core.security import create_access_token, hash_password, verify_password
from ...db.session import get_db_session
from ...repositories.domain import UserRepository
from ..deps import get_app_settings, get_current_user_id

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    email: str
    display_name: str


class UserMeResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    account_status: str


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    repo = UserRepository(session)
    existing = await repo.get_by_email(payload.email)
    if existing is not None:
        raise AppException(
            "An account with this email already exists.",
            error_code="EMAIL_ALREADY_REGISTERED",
            status_code=409,
        )
    pw_hash = hash_password(payload.password)
    user = await repo.create(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=pw_hash,
    )
    token = create_access_token(
        user_id=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key.get_secret_value(),
        expires_minutes=settings.jwt_expire_minutes,
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    repo = UserRepository(session)
    user = await repo.get_by_email(payload.email)
    if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise AppException(
            "Invalid email or password.",
            error_code="INVALID_CREDENTIALS",
            status_code=401,
        )
    token = create_access_token(
        user_id=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key.get_secret_value(),
        expires_minutes=settings.jwt_expire_minutes,
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
    )


@router.get("/me", response_model=UserMeResponse)
async def get_me(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> UserMeResponse:
    repo = UserRepository(session)
    user = await repo.get_by_id(user_id)
    if user is None:
        raise AppException("User not found.", error_code="RESOURCE_NOT_FOUND", status_code=404)
    return UserMeResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_status=user.account_status,
    )
