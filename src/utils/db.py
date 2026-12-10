from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from src.utils.settings import settings


Base = declarative_base()
engine = create_engine(url=settings.DB_CONNECTION)
LocalSession = sessionmaker(bind=engine)


def get_db() -> Iterator[Session]:
    with LocalSession() as session:
        yield session
