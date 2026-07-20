from datetime import datetime

from sqlalchemy import select

from app.core.models import RefreshToken

from .base import BaseRepository


class RefreshTokenRepository(BaseRepository):
    """
    Хранит сессии пользователя (refresh-токены) — то, чего в системе не было
    вообще: раньше "сессия" не существовала как понятие, единственным
    представлением аутентификации была строка email в БД без пароля/токена.

    Токен всегда ищется/сохраняется по его SHA256-хэшу (см.
    app.core.security.hash_token) — сырой JWT в таблицу никогда не пишется.
    """

    def create(self, user_id: int, token_hash: str, expires_at: datetime) -> RefreshToken:
        record = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        self.db.add(record)
        self.commit()
        self.db.refresh(record)
        return record

    def get_valid_by_hash(self, token_hash: str) -> RefreshToken | None:
        """Возвращает токен, только если он существует, не отозван и не истёк."""
        stmt = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.utcnow(),
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def revoke(self, token: RefreshToken) -> None:
        if token.revoked_at is None:
            token.revoked_at = datetime.utcnow()
            self.commit()

    def revoke_by_hash(self, token_hash: str) -> bool:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        token = self.db.execute(stmt).scalar_one_or_none()
        if not token or token.revoked_at is not None:
            return False
        token.revoked_at = datetime.utcnow()
        self.commit()
        return True

    def revoke_all_for_user(self, user_id: int) -> int:
        """Отозвать все активные сессии пользователя (logout со всех устройств)."""
        stmt = select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        tokens = self.db.execute(stmt).scalars().all()
        now = datetime.utcnow()
        for token in tokens:
            token.revoked_at = now
        if tokens:
            self.commit()
        return len(tokens)