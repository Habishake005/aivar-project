import os
from pathlib import Path

TEST_DATABASE_PATH = Path("data/test_action_guardrail.db")
if TEST_DATABASE_PATH.exists():
    TEST_DATABASE_PATH.unlink()
os.environ["DATABASE_URL"] = "sqlite:///./data/test_action_guardrail.db"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["OPENAI_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient
import pytest

from app.api.main import app
from app.db.models import AuditLog, PendingApproval
from app.db.session import SessionLocal, init_db

init_db()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database():
    with SessionLocal() as db:
        db.query(PendingApproval).delete()
        db.query(AuditLog).delete()
        db.commit()
    yield


@pytest.fixture
def db_session():
    with SessionLocal() as db:
        yield db
