"""The demo UI is served by the API process with no separate build step."""

from __future__ import annotations

from app.main import FRONTEND_READY


def test_ui_serves_index_and_assets(client):
    page = client.get("/ui/")
    assert page.status_code == 200
    assert "AgentX" in page.text
    assert 'id="run"' in page.text
    assert 'id="answer"' in page.text

    css = client.get("/ui/styles.css")
    assert css.status_code == 200
    assert "--accent" in css.text

    js = client.get("/ui/app.js")
    assert js.status_code == 200
    assert "fetch" in js.text


def test_root_serves_built_frontend_or_falls_back(client):
    response = client.get("/", follow_redirects=False)
    if FRONTEND_READY:
        assert response.status_code == 200
        assert "AgentX" in response.text
        assert "/_next/" in response.text
    else:
        assert response.status_code in (302, 307)
        assert response.headers["location"] == "/ui/"
