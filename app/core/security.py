"""
Примитивы полноценной пользовательской аутентификации: хэширование паролей и
выпуск/проверка JWT access- и refresh-токенов.

Раньше в системе не было ничего из этого — User состоял только из id+email, а
единственной защитой был общий сервисный API_KEY, не различающий пользователей
между собой. Этот модуль — основа для того, чтобы различать пользователей:
пароль хранится только в виде bcrypt-хэша, access-токен подтверждает личность
пользователя на короткий срок, refresh-токен (с записью в БД, см.
app.core.models.RefreshToken) позволяет получать новые access-токены и может
быть отозван (logout / logout-all) независимо от истечения его собственного
срока действия.
"""

import hashlib
import uuid
from datetime import datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.config.settings import settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"


class TokenError(Exception):
    """JWT отсутствует, повреждён, просрочен или не того типа, который ожидался."""


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _pwd_context.verify(password, hashed_password)
    except ValueError:
        return False


def hash_token(raw_token: str) -> str:
    """
    SHA256 сырого refresh-токена — то, что реально хранится в таблице
    refresh_tokens. Сам JWT в БД никогда не попадает: утечка БД без утечки
    самого токена не должна давать возможность аутентифицироваться.
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int) -> str:
    now = datetime.utcnow()
    payload = {
        "sub": str(user_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: int) -> tuple[str, str, datetime]:
    """
    Создаёт refresh JWT. Возвращает (сырой_токен, jti, expires_at) —
    вызывающий код должен сохранить hash_token(сырой_токен) и expires_at в
    таблице refresh_tokens, чтобы токен можно было впоследствии найти/отозвать.
    """
    now = datetime.utcnow()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "type": REFRESH_TOKEN_TYPE,
        "jti": jti,
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_at


def decode_token(token: str, expected_type: str) -> dict:
    """Декодирует и валидирует JWT (подпись, срок действия, ожидаемый type claim)."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token") from exc

    if payload.get("type") != expected_type:
        raise TokenError(f"Expected a '{expected_type}' token, got '{payload.get('type')}'")

    return payload


def get_user_id_from_payload(payload: dict) -> int:
    try:
        return int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise TokenError("Token payload is missing a valid subject") from exc