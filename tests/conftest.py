import os
import re
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "HEMIS_MODE": "mock",
    "DISABLE_SCHEDULER": "1",
    "SECRET_KEY": "test",
    "ADMIN_PASSWORD": "adminpass",
    "TELEGRAM_BOT_TOKEN": "",
    "UPLOAD_DIR": f"{_tmp}/uploads",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.sync import run_sync  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def synced():
    init_db()
    with SessionLocal() as db:
        entry = run_sync(db)
        assert entry.ok, entry.error
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def csrf_of(client: TestClient, path: str = "/login") -> str:
    html = client.get(path).text
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)
