from collections.abc import Generator

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.models import User
from app.core.security import ACCESS_TOKEN_TYPE, TokenError, decode_token, get_user_id_from_payload
from app.storage.postgres import SessionLocal
from app.storage.repositories.user_repository import UserRepository


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

_bearer_scheme = HTTPBearer(auto_error=False)

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db=Depends(get_db),
) -> User:
    """
    Зависимость, различающая пользователей друг от друга. Требует заголовок Authorization: Bearer <access_token>,
    декодирует и валидирует JWT, и подгружает соответствующего User из БД.
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer access token")

    try:
        payload = decode_token(credentials.credentials, expected_type=ACCESS_TOKEN_TYPE)
        user_id = get_user_id_from_payload(payload)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = UserRepository(db).get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


def require_self(user_id: int, current_user: User = Depends(get_current_user)) -> User:
    """
    Гарантирует, что аутентифицированный пользователь обращается к своим же
    данным.
    """
    if current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Not allowed to access another user's data")
    return current_user
