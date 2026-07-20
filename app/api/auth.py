"""
Полноценная пользовательская аутентификация.

  - POST /auth/register — email+пароль, пароль хэшируется bcrypt (passlib).
  - POST /auth/login — проверка пароля, выдача access-токена (JWT, короткий
    срок жизни) в теле ответа и refresh-токена в httpOnly-cookie.
  - POST /auth/refresh — обмен валидного refresh-токена (из cookie) на новую
    пару токенов; старый refresh-токен инвалидируется (ротация).
  - POST /auth/logout — отзыв refresh-токена текущей сессии.
  - GET /auth/me — данные текущего аутентифицированного пользователя.

Refresh-токен хранится в БД только в виде SHA256-хэша (app.core.security.
hash_token) — это даёт настоящее понятие "сессии": её можно отозвать
(logout).
"""

from datetime import datetime

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response

from app.api.deps import get_current_user, get_db
from app.config.settings import settings
from app.core.models import User
from app.core.schemas import TokenResponse, UserLogin, UserRegister, UserResponse
from app.core.security import (
    REFRESH_TOKEN_TYPE,
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_user_id_from_payload,
    hash_password,
    hash_token,
    verify_password,
)
from app.storage.repositories.refresh_token_repository import RefreshTokenRepository
from app.storage.repositories.user_repository import UserRepository

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_refresh_token: str, expires_at: datetime) -> None:
    max_age = max(int((expires_at - datetime.utcnow()).total_seconds()), 0)
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/api/auth",
        domain=settings.COOKIE_DOMAIN or None,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path="/api/auth",
        domain=settings.COOKIE_DOMAIN or None,
    )


def _issue_token_pair(response: Response, user_id: int, db) -> TokenResponse:
    access_token = create_access_token(user_id)
    raw_refresh_token, _jti, expires_at = create_refresh_token(user_id)
    RefreshTokenRepository(db).create(
        user_id=user_id,
        token_hash=hash_token(raw_refresh_token),
        expires_at=expires_at,
    )
    _set_refresh_cookie(response, raw_refresh_token, expires_at)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(payload: UserRegister, db=Depends(get_db)):
    """Создать нового пользователя с паролем. 409, если email уже занят."""
    user_repo = UserRepository(db)
    if user_repo.get_by_email(payload.email):
        raise HTTPException(status_code=409, detail="Email already registered")

    user = user_repo.create(email=payload.email, hashed_password=hash_password(payload.password))
    return user


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, response: Response, db=Depends(get_db)):
    """Проверить email+пароль и выдать пару access/refresh токенов."""
    user_repo = UserRepository(db)
    user = user_repo.get_by_email(payload.email)

    if not user or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        # Намеренно один и тот же текст ошибки для "нет такого email" и
        # "неверный пароль" — иначе эндпоинт превращается в способ проверить,
        # какие email вообще зарегистрированы в системе.
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return _issue_token_pair(response, user.id, db)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    db=Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=settings.REFRESH_COOKIE_NAME),
):
    """
    Обменять refresh-токен на новую пару токенов.
    Старый refresh-токен отзывается сразу же (ротация).
    """
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Missing refresh token")

    try:
        payload = decode_token(refresh_token, expected_type=REFRESH_TOKEN_TYPE)
        user_id = get_user_id_from_payload(payload)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    token_repo = RefreshTokenRepository(db)
    stored = token_repo.get_valid_by_hash(hash_token(refresh_token))
    if not stored or stored.user_id != user_id:
        raise HTTPException(status_code=401, detail="Refresh token has been revoked or expired")

    token_repo.revoke(stored)
    return _issue_token_pair(response, user_id, db)


@router.post("/logout", status_code=204)
async def logout(
    response: Response,
    db=Depends(get_db),
    refresh_token: str | None = Cookie(default=None, alias=settings.REFRESH_COOKIE_NAME),
):
    """Отозвать текущую сессию (refresh-токен) и очистить cookie."""
    if refresh_token:
        RefreshTokenRepository(db).revoke_by_hash(hash_token(refresh_token))
    _clear_refresh_cookie(response)
    return Response(status_code=204)


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    """Данные текущего аутентифицированного пользователя (по access-токену)."""
    return current_user


@router.post("/logout-all", status_code=204)
async def logout_all(
    response: Response,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Отозвать ВСЕ активные сессии (refresh-токены) текущего пользователя —
    например, если он подозревает, что его токен утёк, или просто хочет
    выйти со всех устройств сразу. Отдельно от /logout (который отзывает
    только текущую сессию по cookie).
    """
    RefreshTokenRepository(db).revoke_all_for_user(current_user.id)
    _clear_refresh_cookie(response)
    return Response(status_code=204)
