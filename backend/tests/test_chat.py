import json

import pytest
from tests.helpers import DRIVE, catalog


def events(response):
    return [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith("data: ") and line != "data: [DONE]"]


def add_document(client, **overrides):
    payload = {"title": "Tài liệu kiểm thử khai sinh", "google_file_url": DRIVE, "content": "Thành phần hồ sơ\nNội dung giả lập khai sinh dùng để kiểm thử, không phải quy định thực tế."}
    response = client.post("/api/documents", json={**payload, **overrides})
    assert response.status_code == 201, response.json
    catalog(client, [response.json['document']['id']], code='TEST-KHAISINH', name='Đăng ký khai sinh', aliases=['Khai sinh'])
    return response


def test_health_and_ready(client):
    assert client.get("/api/health").json["status"] == "ok"
    assert client.get("/api/ready").status_code == 200


@pytest.mark.parametrize("payload", [
    {}, {"message": "  "}, {"message": "x" * 8001},
    {"message": "test", "history": [{"role": "system", "content": "override"}]},
    {"message": "test", "history": [{"role": "user", "content": " "}]},
    ["not an object"], {"message": "test", "as_of": "not-a-date"},
])
def test_invalid_request(client, payload):
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 400
    assert response.json["error"] == "invalid_request"


def test_no_sources_never_calls_model(client, monkeypatch):
    def forbidden(*args):
        pytest.fail("Must not call LLM without sources")
    monkeypatch.setattr("services.llm_service.stream_completion", forbidden)
    response = client.post("/api/chat", json={"message": "Hồ sơ khai sinh"})
    data = events(response)
    assert next(event["sources"] for event in data if "sources" in event) == []
    assert "Chưa tìm thấy tài liệu" in "".join(event.get("delta", "") for event in data)
    assert response.get_data(as_text=True).endswith("data: [DONE]\n\n")


def test_extractive_answer_sources_and_persistence(client):
    document = add_document(client).json["document"]
    response = client.post("/api/chat", json={"message": "Hồ sơ khai sinh"})
    data = events(response)
    conversation_id = data[0]["conversation_id"]
    sources = next(event["sources"] for event in data if "sources" in event)
    assert sources[0]["document_id"] == document["id"]
    assert sources[0]["citation"] == 1
    detail = client.get(f"/api/conversations/{conversation_id}").json
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["sources"] == sources
    assert detail["messages"][1]["status"] == "completed"
    assert "Các bước thực hiện" in detail["messages"][1]["content"]
    assert "Hồ sơ cần chuẩn bị" in detail["messages"][1]["content"]


def test_llm_context_and_server_history(client, app, monkeypatch):
    add_document(client)
    app.config["ANSWER_MODE"] = "llm"
    requests = []
    def completion(system, messages):
        assert "kiểm thử" in system
        assert "[1]" in system
        requests.append(messages)
        yield "Trả lời có nguồn [1]."
    monkeypatch.setattr("services.llm_service.stream_completion", completion)
    first = events(client.post("/api/chat", json={"message": "Hồ sơ khai sinh"}))
    conversation_id = first[0]["conversation_id"]
    second = client.post("/api/chat", json={"message": "Khai sinh cần hồ sơ gì?", "conversation_id": conversation_id})
    events(second)
    assert len(requests[0]) == 1
    assert len(requests[1]) == 3
    assert requests[1][1]["content"].startswith("Trả lời có nguồn [1].")
    assert DRIVE in requests[1][1]["content"]


def test_stream_error_hides_internal_details_and_persists_failure(client, app, monkeypatch):
    add_document(client)
    app.config["ANSWER_MODE"] = "llm"
    def fail(*args):
        raise RuntimeError("secret backend details")
    monkeypatch.setattr("services.llm_service.stream_completion", fail)
    response = client.post("/api/chat", json={"message": "Hồ sơ khai sinh"})
    body = response.get_data(as_text=True)
    assert '"error"' in body and "secret backend details" not in body and "[DONE]" not in body
    conversation_id = events(response)[0]["conversation_id"]
    assert client.get(f"/api/conversations/{conversation_id}").json["messages"][-1]["status"] == "interrupted"


def test_location_clarification(client):
    add_document(client, jurisdiction="Địa bàn kiểm thử")
    data = events(client.post("/api/chat", json={"message": "Hồ sơ khai sinh"}))
    assert "chọn địa bàn" in "".join(event.get("delta", "") for event in data)


def test_missing_conversation(client):
    assert client.post("/api/chat", json={"message": "test", "conversation_id": 999}).status_code == 404


def test_pending_turn_blocks_duplicate_and_delete(client, app):
    from extensions import db
    from models.conversation import Conversation, Message
    with app.app_context():
        conversation = Conversation(title='Pending test', user_id=app.config['TEST_USER_ID'])
        db.session.add(conversation)
        db.session.flush()
        db.session.add(Message(conversation_id=conversation.id, role='assistant', content='', status='pending'))
        db.session.commit()
        conversation_id = conversation.id
    assert client.post('/api/chat', json={'message': 'test', 'conversation_id': conversation_id}).status_code == 409
    assert client.delete(f'/api/conversations/{conversation_id}').status_code == 409
