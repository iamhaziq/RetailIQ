import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DEFAULT_URL = f"sqlite:///{Path(__file__).resolve().parents[1] / 'retailiq.db'}"


class Base(DeclarativeBase):
    pass


engine = create_engine(os.getenv("DATABASE_URL", DEFAULT_URL))
SessionLocal = sessionmaker(engine)


def get_session():
    with SessionLocal() as session:
        yield session
