import json

import httpx
import pytest

from services import llm_service


def mock_server(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(llm_service.httpx, "Client", lambda **kwargs: real_client(
        transport=httpx.MockTransport(handler), **kwargs
    ))


def test_local_server_stream(app, monkeypatch):
    def handler(request):
        assert str(request.url) == "http://model.test/v1/chat/completions"
        assert "authorization" not in request.headers
        payload = json.loads(request.content)
        assert payload["model"] == "test-local-model"
        assert payload["stream"] is True
        assert payload["messages"] == [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "question"},
        ]
        return httpx.Response(200, text=(
            ': keepalive\n\n'
            'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"Xin "}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"chào"}}]}\n\n'
            'data: {"choices":[],"usage":{}}\n\n'
            'data: [DONE]\n\n'
        ))

    mock_server(monkeypatch, handler)
    with app.app_context():
        result = list(llm_service.stream_completion("system", [{"role": "user", "content": "question"}]))
    assert result == ["Xin ", "chào"]


def test_server_http_error(app, monkeypatch):
    mock_server(monkeypatch, lambda request: httpx.Response(503))
    with app.app_context(), pytest.raises(httpx.HTTPStatusError):
        list(llm_service.stream_completion("system", []))


def test_missing_model(app):
    app.config["LLM_MODEL"] = ""
    with app.app_context(), pytest.raises(RuntimeError, match="LLM_MODEL"):
        list(llm_service.stream_completion("system", []))


def test_truncated_stream(app, monkeypatch):
    mock_server(monkeypatch, lambda request: httpx.Response(200, text=""))
    with app.app_context(), pytest.raises(RuntimeError, match="DONE"):
        list(llm_service.stream_completion("system", []))


def test_auth_and_server_event_error(app, monkeypatch):
    app.config["LLM_API_KEY"] = "test-token"

    def handler(request):
        assert request.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(200, text='data: {"error":{"message":"failed"}}\n\n')

    mock_server(monkeypatch, handler)
    with app.app_context(), pytest.raises(RuntimeError, match="Server model"):
        list(llm_service.stream_completion("system", []))
