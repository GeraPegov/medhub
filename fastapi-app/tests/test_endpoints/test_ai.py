from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient
from starlette.middleware.sessions import SessionMiddleware

from app.application.services.ai_service import AiService
from app.presentation.api.endpoints import ai
from app.presentation.dependencies.ai import get_ai_service


def make_app(service) -> FastAPI:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-session-secret")
    app.include_router(ai.router)
    app.dependency_overrides[get_ai_service] = lambda: service

    @app.get("/_session")
    async def set_session(request: Request):
        request.session["csrf_token"] = "valid"
        return {}

    return app


class FakeAiService:
    def __init__(self):
        self.questions: list[str] = []

    async def ask(self, question: str) -> str:
        self.questions.append(question)
        return "answer"


@asynccontextmanager
async def open_client(service):
    transport = ASGITransport(app=make_app(service))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/_session")
        yield client


@pytest.mark.asyncio
async def test_ask_returns_answer_from_service():
    service = FakeAiService()
    async with open_client(service) as client:
        response = await client.post(
            "/ai/ask",
            json={"question": "  как спать?  "},
            headers={"X-CSRF-Token": "valid"},
        )

    assert response.status_code == 200
    assert response.json() == {"answer": "answer"}
    assert service.questions == ["как спать?"]


@pytest.mark.asyncio
async def test_ask_rejects_invalid_csrf_token():
    service = FakeAiService()
    async with open_client(service) as client:
        response = await client.post(
            "/ai/ask",
            json={"question": "как спать?"},
            headers={"X-CSRF-Token": "invalid"},
        )

    assert response.status_code == 403
    assert service.questions == []


@pytest.mark.asyncio
async def test_ask_requires_csrf_header():
    service = FakeAiService()
    async with open_client(service) as client:
        response = await client.post("/ai/ask", json={"question": "как спать?"})

    assert response.status_code == 422
    assert service.questions == []


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["a", "x" * 501])
async def test_ask_validates_question_length(question):
    service = FakeAiService()
    async with open_client(service) as client:
        response = await client.post(
            "/ai/ask",
            json={"question": question},
            headers={"X-CSRF-Token": "valid"},
        )

    assert response.status_code == 422
    assert service.questions == []


@pytest.mark.asyncio
async def test_stub_service_returns_text():
    answer = await AiService().ask("вопрос")

    assert "вопрос" in answer
