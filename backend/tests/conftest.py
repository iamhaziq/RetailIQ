import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "data")]
# Tests never touch the real database.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

import pytest

from app.main import app
from app.models import User
from app.services.auth import current_user


@pytest.fixture(autouse=True, scope="session")
def signed_in_as_admin():
    """Most tests are about features, not login. test_auth.py removes this."""
    app.dependency_overrides[current_user] = lambda: User(user_id=1, username="test", role="admin")
    yield
    app.dependency_overrides.clear()
