from sqlalchemy import BigInteger, Column, ForeignKey, Integer, String, UniqueConstraint
from src.utils.db import Base


class UserModel(Base):
    __tablename__ = "user_table"
    __table_args__ = (
        UniqueConstraint("google_sub", name="uq_user_table_google_sub"),
        UniqueConstraint("password_reset_digest", name="uq_user_table_password_reset_digest"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    username = Column(String, nullable=False, unique=True, index=True)
    hashed_password = Column(String)
    email = Column(String, unique=True, index=True)
    google_sub = Column(String)
    auth_version = Column(Integer, nullable=False, server_default="0")
    password_reset_digest = Column(String(64))
    password_reset_expires_at = Column(BigInteger)

    @property
    def google_linked(self) -> bool:
        return self.google_sub is not None

    @property
    def has_password(self) -> bool:
        return self.hashed_password is not None


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("user_table.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(BigInteger, nullable=False)
    auth_version = Column(Integer, nullable=False, server_default="0")
