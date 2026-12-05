import os

# database.py bina DATABASE_URL ke chalta hi nahi. Tests ke liye hum asli database nahi,
# memory wala chhota SQLite istemal karte hain, is liye yeh farzi address kaafi hai.
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from main import app, get_db
from models import Destination


@pytest.fixture
def db_session():
    """Har test ko apna naya, khali database milta hai (sirf Naran ke saath)."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    session.add(
        Destination(name="Naran", slug="naran", description="Test", latitude=34.9, longitude=73.6)
    )
    session.commit()
    yield session
    session.close()


@pytest.fixture
def client(db_session):
    """Asli database ki jagah test wala database use karwata hai."""

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
