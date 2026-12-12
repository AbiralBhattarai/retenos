import pytest
from starlette.testclient import TestClient

from retenos.web import create_app

TOKEN = "test-token"


@pytest.fixture
def client(app):
    return TestClient(create_app(app, token=TOKEN), base_url="http://127.0.0.1:8765")


@pytest.fixture
def seeded(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    app.save_flashcards(doc_id, [{"front": "Q1?", "back": "A1"}, {"front": "Q2?", "back": "A2"}])
    app.save_summary(doc_id, "# Title\n\n<script>x</script> **bold**", "1", "2")
    return doc_id


def test_index_embeds_token_and_rejects_other_hosts(client, app):
    page = client.get("/")
    assert page.status_code == 200 and TOKEN in page.text
    evil = TestClient(create_app(app, token=TOKEN), base_url="http://evil.example")
    assert evil.get("/api/documents").status_code == 400
    assert client.get("/static/app.js").status_code == 200


def test_reads_documents_cards_and_safe_summaries(client, seeded):
    docs = client.get("/api/documents").json()
    assert docs[0]["cards"] == 2 and docs[0]["difficulty"]["label"] == "new"
    doc = client.get(f"/api/documents/{seeded}").json()
    assert doc["difficulty"]["cards"]["new"] == 2
    summaries = client.get(f"/api/documents/{seeded}/summaries").json()
    assert "<strong>bold</strong>" in summaries[0]["html"]
    assert "<script>" not in summaries[0]["html"]
    assert client.get("/api/due", params={"doc_id": seeded}).json()["due_total"] == 2


def test_writes_require_token(client, seeded):
    card_id = client.get("/api/cards", params={"doc_id": seeded}).json()[0]["id"]
    assert client.post(f"/api/cards/{card_id}/review", json={"grade": "good"}).status_code == 403
    ok = client.post(
        f"/api/cards/{card_id}/review", json={"grade": "good"}, headers={"x-retenos-token": TOKEN}
    )
    assert ok.status_code == 200 and ok.json()["difficulty_label"] != "new"
    bad = client.post(
        f"/api/cards/{card_id}/review", json={"grade": "nah"}, headers={"x-retenos-token": TOKEN}
    )
    assert bad.status_code == 400 and "Grade" in bad.json()["error"]
    edited = client.patch(
        f"/api/cards/{card_id}", json={"back": "New"}, headers={"x-retenos-token": TOKEN}
    )
    assert edited.json()["back"] == "New"
    gone = client.delete(f"/api/cards/{card_id}", headers={"x-retenos-token": TOKEN})
    assert gone.status_code == 200
    assert (
        client.delete(f"/api/cards/{card_id}", headers={"x-retenos-token": TOKEN}).status_code
        == 404
    )


def test_export_download(client, seeded):
    res = client.get(f"/api/documents/{seeded}/export/html")
    assert res.status_code == 200 and "retenos-deck" in res.text
    assert "attachment" in res.headers["content-disposition"]
    assert client.get(f"/api/documents/{seeded}/export/zip").status_code == 400


def test_launcher_starts_and_reuses_server(app):
    from retenos.web import launcher

    url = launcher.ensure_ui(app, open_browser=False)
    assert url.startswith("http://127.0.0.1:")
    assert launcher.ensure_ui(app, open_browser=False) == url
    port = int(url.rsplit(":", 1)[1].strip("/"))
    assert launcher._probe(port) == "self"
