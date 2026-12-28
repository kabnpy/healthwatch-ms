from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.api.deps import get_db
from app.core import db as core_db
from app.core.config import settings
from app.main import app
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers

# Never probe, reset or fall back to the configured application database.
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
core_db.engine = test_engine


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    SQLModel.metadata.create_all(test_engine)
    try:
        with Session(test_engine) as session:
            core_db.init_db(session)
            yield session
    finally:
        test_engine.dispose()


@pytest.fixture(scope="module")
def client(db: Session) -> Generator[TestClient]:
    def _override_get_db() -> Generator[Session]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )


@pytest.fixture
def stub_pdf_rasterizer(monkeypatch):
    from app.services.document_renderer import DocumentRenderer

    class StubPdfRasterizer:
        def render(self, html_content: str) -> bytes:
            assert html_content
            return (
                b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
                + (b"0" * 100)
                + b"\n%%EOF\n"
            )

    monkeypatch.setattr(DocumentRenderer, "pdf_rasterizer", StubPdfRasterizer())
