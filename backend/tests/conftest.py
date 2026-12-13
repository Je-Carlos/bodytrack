import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def settings(tmp_path):
    # Banco e estáticos de teste sempre em tmp_path: nenhum teste toca o caminho real.
    return Settings(
        test_mode=False,
        db_path=str(tmp_path / "test.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )


@pytest.fixture()
def client(settings):
    with TestClient(create_app(settings)) as c:
        assert (
            c.post("/api/v1/auth/setup", json={"username": "jean", "display_name": "Jean", "password": "senha-de-teste-123"}).status_code
            == 201
        )
        yield c
