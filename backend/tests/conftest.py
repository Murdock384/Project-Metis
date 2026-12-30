import os
import tempfile

# Settings are read at import time, so point them at a throwaway database
# before anything from `app` is imported.
_tmp = tempfile.mkdtemp(prefix="metis-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.replace(os.sep, '/')}/test.db"
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["USER_TIMEZONE"] = "Europe/Warsaw"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
