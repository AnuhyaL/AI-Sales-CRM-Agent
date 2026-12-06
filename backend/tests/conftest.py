import os
import tempfile

# Isolated, deterministic test environment (must be set before importing the app)
_tmp = tempfile.mkdtemp(prefix="crm-test-")
# Set TEST_DATABASE_URL to run the suite against PostgreSQL instead of a temp SQLite file
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db".replace("\\", "/")
os.environ.update({
    "LLM_PROVIDER": "none",
    "EMBEDDING_PROVIDER": "hash",
    "UPLOAD_DIR": f"{_tmp}/uploads",
    "AI_RATE_LIMIT": "1000",
    "JWT_SECRET": "test-secret-key-that-is-at-least-32-bytes",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password, rate_limiter  # noqa: E402

USERS = {
    "admin": ("admin@test.io", "Admin User", "AdminPass1"),
    "sales": ("sales@test.io", "Sales Rep", "SalesPass1"),
}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    rate_limiter.reset()
    with SessionLocal() as db:
        for role, (email, name, pwd) in USERS.items():
            db.add(User(email=email, full_name=name, role=role, hashed_password=hash_password(pwd)))
        db.commit()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _login(client, role):
    email, _, pwd = USERS[role]
    r = client.post("/api/auth/login", json={"email": email, "password": pwd})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return _login(client, "admin")


@pytest.fixture
def sales(client):
    return _login(client, "sales")
