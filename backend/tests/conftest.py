import os
import tempfile
from pathlib import Path

# Must be set before the app is imported, so tests never touch metis.db or
# call Google.
_database = Path(tempfile.mkdtemp(prefix="metis-tests-")) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_database.as_posix()}"
os.environ["GOOGLE_MAPS_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient

from app.db.base import Base, engine
from app.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as test_client:
        yield test_client
