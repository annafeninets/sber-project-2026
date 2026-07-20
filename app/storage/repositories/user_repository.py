from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select, update

from app.core.models import RefreshToken, Topic, User, UserRead, UserTopic

from .base import BaseRepository


class UserRepository(BaseRepository):
    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        return self.db.execute(stmt).scalar_one_or_none()

    def create(
        self,
        email: str,
        password_hash: str | None = None,
        hashed_password: str | None = None,
    ) -> User:
        encoded_password = hashed_password or password_hash
        if not encoded_password:
            raise ValueError("A password hash is required")
        user = User(
            email=email.strip().lower(),
            password_hash=encoded_password,
            hashed_password=encoded_password,
        )
        self.db.add(user)
        self.commit()
        self.db.refresh(user)
        return user

    def set_password(self, user: User, password_hash: str) -> User:
        user.password_hash = password_hash
        user.hashed_password = password_hash
        self.commit()
        self.db.refresh(user)
        return user

    def add_refresh_token(self, token_hash: str, user_id: int, expires_at: datetime) -> RefreshToken:
        token = RefreshToken(token_hash=token_hash, user_id=user_id, expires_at=expires_at)
        self.db.add(token)
        self.commit()
        return token

    def get_refresh_token(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return self.db.execute(stmt).scalar_one_or_none()

    def revoke_refresh_token(self, token_hash: str) -> bool:
        token = self.get_refresh_token(token_hash)
        if not token or token.revoked_at:
            return False
        token.revoked_at = datetime.now(UTC).replace(tzinfo=None)
        self.commit()
        return True

    def revoke_all_refresh_tokens(self, user_id: int) -> None:
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC).replace(tzinfo=None))
        )
        self.commit()

    def mark_read(self, user_id: int, article_id: int) -> None:
        if self.db.get(UserRead, {"user_id": user_id, "article_id": article_id}):
            return
        self.db.add(UserRead(user_id=user_id, article_id=article_id))
        self.commit()

    def unmark_read(self, user_id: int, article_id: int) -> None:
        link = self.db.get(UserRead, {"user_id": user_id, "article_id": article_id})
        if link:
            self.db.delete(link)
            self.commit()

    def read_article_ids(self, user_id: int, article_ids: list[int]) -> set[int]:
        if not article_ids:
            return set()
        stmt = select(UserRead.article_id).where(UserRead.user_id == user_id, UserRead.article_id.in_(article_ids))
        return set(self.db.execute(stmt).scalars().all())

    def subscribe(self, user_id: int, topic_id: int) -> None:
        """Подписать пользователя на топик (идемпотентно)"""
        exists = self.db.get(UserTopic, {"user_id": user_id, "topic_id": topic_id})
        if exists:
            return
        link = UserTopic(user_id=user_id, topic_id=topic_id, subscribed_at=datetime.utcnow())
        self.db.add(link)
        self.commit()

    def unsubscribe(self, user_id: int, topic_id: int) -> bool:
        link = self.db.get(UserTopic, {"user_id": user_id, "topic_id": topic_id})
        if not link:
            return False
        self.db.delete(link)
        self.commit()
        return True

    def list_topics(self, user_id: int) -> Sequence[Topic]:
        user = self.get_by_id(user_id)
        if not user:
            return []
        return user.topics
