from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from src.utils.settings import settings


Base = declarative_base()
engine = create_engine(url=settings.DB_CONNECTION, pool_pre_ping=True)
LocalSession = sessionmaker(bind=engine)


def enable_sqlite_foreign_keys(connection, _connection_record) -> None:
    connection.execute("PRAGMA foreign_keys=ON")


if engine.dialect.name == "sqlite":
    event.listen(engine, "connect", enable_sqlite_foreign_keys)


def get_db() -> Iterator[Session]:
    with LocalSession() as session:
        yield session
