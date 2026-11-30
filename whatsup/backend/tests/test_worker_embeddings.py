import pytest

from worker import tasks


class FakeResponse:
    status_code = 200

    def __init__(self, embedding):
        self.embedding = embedding

    def json(self):
        return {"data": [{"embedding": self.embedding}]}


class FakeClient:
    response_embedding = []
    request_url = None
    request_json = None

    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, url, json):
        type(self).request_url = url
        type(self).request_json = json
        return FakeResponse(type(self).response_embedding)


@pytest.mark.asyncio
@pytest.mark.parametrize("task_prefix", ["search_document", "search_query"])
async def test_get_message_embedding_uses_openai_endpoint_and_returns_valid_vector(
    monkeypatch, task_prefix
):
    FakeClient.response_embedding = [0.1] * 768
    monkeypatch.setattr(tasks.settings, "embedding_dim", 768)
    monkeypatch.setattr(tasks.httpx, "AsyncClient", FakeClient)

    embedding = await tasks.get_message_embedding(
        "hello",
        "http://embed:8000",
        task_prefix=task_prefix,
    )

    assert embedding == [0.1] * 768
    assert FakeClient.request_url == "http://embed:8000/v1/embeddings"
    assert FakeClient.request_json == {"input": f"{task_prefix}: hello"}


@pytest.mark.asyncio
async def test_get_message_embedding_rejects_wrong_dimension(monkeypatch):
    FakeClient.response_embedding = [0.1] * 1024
    monkeypatch.setattr(tasks.settings, "embedding_dim", 768)
    monkeypatch.setattr(tasks.httpx, "AsyncClient", FakeClient)

    embedding = await tasks.get_message_embedding("hello", "http://embed:8000")

    assert embedding is None
