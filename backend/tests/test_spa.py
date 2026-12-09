import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def dist_dir(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text(
        "<!doctype html><title>BodyTrack</title>app-bodytrack", encoding="utf-8"
    )
    (d / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return d


@pytest.fixture()
def spa_client(tmp_path, dist_dir):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "t.db"),
        static_dir=str(dist_dir),
    )
    with TestClient(create_app(s)) as c:
        yield c


def test_root_serves_index(spa_client):
    r = spa_client.get("/", headers={"Accept": "text/html"})
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "app-bodytrack" in r.text


def test_deep_link_serves_index(spa_client):
    r = spa_client.get("/historico", headers={"Accept": "text/html"})
    assert r.status_code == 200
    assert "app-bodytrack" in r.text


def test_existing_asset_served(spa_client):
    r = spa_client.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log(1)" in r.text


def test_missing_asset_is_404_not_index(spa_client):
    # Pedido de asset não aceita HTML: deve ser 404, nunca o index.html.
    r = spa_client.get("/assets/missing.js")
    assert r.status_code == 404


def test_unknown_api_is_404_json(spa_client):
    r = spa_client.get("/api/v1/nao-existe")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


def test_api_alive_without_dist(client):
    # Fixture `client` do conftest aponta para um static_dir inexistente.
    r = client.get("/api/v1/status")
    assert r.status_code == 200
    assert client.get("/", headers={"Accept": "text/html"}).status_code == 404
