import json

import httpx
import pytest

from app.infrastructure import resend as resend_module
from app.infrastructure.config import settings
from app.infrastructure.resend import Resend


def patch_transport(monkeypatch, handler):
    real_client = httpx.AsyncClient

    def client_factory(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(resend_module.httpx, "AsyncClient", client_factory)


@pytest.mark.asyncio
async def test_send_code_posts_email_with_key_and_sender_from_settings(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "email-id"})

    patch_transport(monkeypatch, handler)

    await Resend().send_code("reader@example.com", "123456")

    assert seen["url"] == "https://api.resend.com/emails"
    assert seen["auth"] == f"Bearer {settings.RESEND_API_KEY}"
    assert seen["body"]["from"] == settings.MAIL_FROM
    assert seen["body"]["to"] == ["reader@example.com"]
    assert "123456" in seen["body"]["text"]


@pytest.mark.asyncio
async def test_send_code_raises_when_provider_rejects_request(monkeypatch):
    patch_transport(monkeypatch, lambda request: httpx.Response(422, json={}))

    with pytest.raises(httpx.HTTPStatusError):
        await Resend().send_code("bad", "123456")
