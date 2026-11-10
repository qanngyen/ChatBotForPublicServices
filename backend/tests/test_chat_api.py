from unittest.mock import patch

from app import create_app


def make_client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health():
    r = make_client().get("/api/health")
    assert r.status_code == 200 and r.get_json()["status"] == "ok"


def test_chat_rejects_empty_message():
    r = make_client().post("/api/chat", json={"message": ""})
    assert r.status_code == 400


def test_chat_streams_reply():
    with patch("services.llm_service.stream_completion", return_value=iter(["Xin ", "chào"])):
        r = make_client().post("/api/chat", json={"message": "hi"})
        body = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Xin " in body and "[DONE]" in body
