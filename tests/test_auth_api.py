from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import auth as auth_module
from app.api import deps as deps_module
from app.core import security


class FakeUser:
    def __init__(self, id, email, hashed_password=None):
        self.id = id
        self.email = email
        self.hashed_password = hashed_password
        self.created_at = datetime.utcnow()


class FakeUserRepository:
    _by_email: dict[str, FakeUser] = {}

    def __init__(self, db):
        pass

    def get_by_email(self, email):
        return self._by_email.get(email)

    def get_by_id(self, user_id):
        for user in self._by_email.values():
            if user.id == user_id:
                return user
        return None

    def create(self, email, hashed_password):
        user = FakeUser(id=len(self._by_email) + 1, email=email, hashed_password=hashed_password)
        self._by_email[email] = user
        return user


class FakeRefreshTokenRepository:
    def __init__(self, db):
        pass

    created = []
    revoked_hashes = []
    valid_hash = None
    valid_user_id = None

    def create(self, user_id, token_hash, expires_at):
        self.created.append((user_id, token_hash, expires_at))
        FakeRefreshTokenRepository.valid_hash = token_hash
        FakeRefreshTokenRepository.valid_user_id = user_id
        return SimpleNamespace(user_id=user_id, token_hash=token_hash, expires_at=expires_at, revoked_at=None)

    def get_valid_by_hash(self, token_hash):
        if token_hash == FakeRefreshTokenRepository.valid_hash:
            return SimpleNamespace(
                user_id=FakeRefreshTokenRepository.valid_user_id,
                token_hash=token_hash,
                revoked_at=None,
            )
        return None

    def revoke(self, token):
        FakeRefreshTokenRepository.revoked_hashes.append(token.token_hash)
        FakeRefreshTokenRepository.valid_hash = None

    def revoke_by_hash(self, token_hash):
        FakeRefreshTokenRepository.revoked_hashes.append(token_hash)
        FakeRefreshTokenRepository.valid_hash = None
        return True


@pytest.fixture(autouse=True)
def _reset_fakes(monkeypatch):
    FakeUserRepository._by_email = {}
    FakeRefreshTokenRepository.created = []
    FakeRefreshTokenRepository.revoked_hashes = []
    FakeRefreshTokenRepository.valid_hash = None
    FakeRefreshTokenRepository.valid_user_id = None
    monkeypatch.setattr(auth_module, "UserRepository", FakeUserRepository)
    monkeypatch.setattr(auth_module, "RefreshTokenRepository", FakeRefreshTokenRepository)
    monkeypatch.setattr(deps_module, "UserRepository", FakeUserRepository)


class FakeResponse:
    def __init__(self):
        self.cookies = {}
        self.deleted_cookies = []

    def set_cookie(self, key, value, **kwargs):
        self.cookies[key] = value

    def delete_cookie(self, key, **kwargs):
        self.deleted_cookies.append(key)


@pytest.mark.asyncio
async def test_register_hashes_password_and_never_stores_it_plain() -> None:
    payload = auth_module.UserRegister(email="new@example.com", password="supersecret1")

    user = await auth_module.register(payload, db=object())

    stored = FakeUserRepository._by_email["new@example.com"]
    assert stored.hashed_password != "supersecret1"
    assert security.verify_password("supersecret1", stored.hashed_password)
    assert user.email == "new@example.com"


@pytest.mark.asyncio
async def test_register_rejects_duplicate_email() -> None:
    FakeUserRepository._by_email["taken@example.com"] = FakeUser(id=1, email="taken@example.com")
    payload = auth_module.UserRegister(email="taken@example.com", password="supersecret1")

    with pytest.raises(HTTPException) as exc_info:
        await auth_module.register(payload, db=object())

    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_login_succeeds_and_sets_refresh_cookie() -> None:
    hashed = security.hash_password("correct-password")
    FakeUserRepository._by_email["user@example.com"] = FakeUser(id=5, email="user@example.com", hashed_password=hashed)
    response = FakeResponse()
    payload = auth_module.UserLogin(email="user@example.com", password="correct-password")

    token_response = await auth_module.login(payload, response, db=object())

    assert token_response.token_type == "bearer"
    assert auth_module.settings.REFRESH_COOKIE_NAME in response.cookies


@pytest.mark.asyncio
async def test_login_rejects_wrong_password_without_revealing_which_field_is_wrong() -> None:
    hashed = security.hash_password("correct-password")
    FakeUserRepository._by_email["user@example.com"] = FakeUser(id=5, email="user@example.com", hashed_password=hashed)
    payload = auth_module.UserLogin(email="user@example.com", password="wrong-password")

    with pytest.raises(HTTPException) as exc_info:
        await auth_module.login(payload, FakeResponse(), db=object())

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_login_rejects_unknown_email_with_same_error_as_wrong_password() -> None:
    payload = auth_module.UserLogin(email="ghost@example.com", password="whatever123")

    with pytest.raises(HTTPException) as exc_info_unknown:
        await auth_module.login(payload, FakeResponse(), db=object())

    hashed = security.hash_password("correct-password")
    FakeUserRepository._by_email["user@example.com"] = FakeUser(id=5, email="user@example.com", hashed_password=hashed)
    bad_payload = auth_module.UserLogin(email="user@example.com", password="wrong-password")
    with pytest.raises(HTTPException) as exc_info_wrong:
        await auth_module.login(bad_payload, FakeResponse(), db=object())

    assert exc_info_unknown.value.detail == exc_info_wrong.value.detail
    assert exc_info_unknown.value.status_code == exc_info_wrong.value.status_code == 401


@pytest.mark.asyncio
async def test_refresh_rotates_token_and_rejects_reuse_of_old_one() -> None:
    hashed = security.hash_password("pw")
    FakeUserRepository._by_email["user@example.com"] = FakeUser(id=9, email="user@example.com", hashed_password=hashed)
    login_response = FakeResponse()
    await auth_module.login(
        auth_module.UserLogin(email="user@example.com", password="pw"), login_response, db=object()
    )
    old_raw_refresh_token = login_response.cookies[auth_module.settings.REFRESH_COOKIE_NAME]

    refresh_response = FakeResponse()
    await auth_module.refresh(refresh_response, db=object(), refresh_token=old_raw_refresh_token)

    # Старый refresh-токен был отозван при выдаче нового (ротация) — повторное
    # использование должно быть отклонено.
    with pytest.raises(HTTPException) as exc_info:
        await auth_module.refresh(FakeResponse(), db=object(), refresh_token=old_raw_refresh_token)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_refresh_without_cookie_is_rejected() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await auth_module.refresh(FakeResponse(), db=object(), refresh_token=None)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_rejects_missing_bearer_token() -> None:
    with pytest.raises(HTTPException) as exc_info:
        deps_module.get_current_user(credentials=None, db=object())

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_rejects_expired_token(monkeypatch) -> None:
    FakeUserRepository._by_email["user@example.com"] = FakeUser(id=3, email="user@example.com")

    def _raise_expired(token, expected_type):
        raise security.TokenError("Token has expired")

    # decode_token is imported by name into deps_module's namespace, so the
    # patch target has to be the bound name there, not app.core.security.
    monkeypatch.setattr(deps_module, "decode_token", _raise_expired)

    from fastapi.security import HTTPAuthorizationCredentials

    with pytest.raises(HTTPException) as exc_info:
        deps_module.get_current_user(
            credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="expired"),
            db=object(),
        )

    assert exc_info.value.status_code == 401


def test_require_self_allows_matching_user_and_blocks_others() -> None:
    owner = FakeUser(id=1, email="owner@example.com")
    other = FakeUser(id=2, email="other@example.com")

    assert deps_module.require_self(user_id=1, current_user=owner) is owner

    with pytest.raises(HTTPException) as exc_info:
        deps_module.require_self(user_id=1, current_user=other)

    assert exc_info.value.status_code == 403