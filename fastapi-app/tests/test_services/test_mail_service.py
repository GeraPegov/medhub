import re
from unittest.mock import AsyncMock

import pytest

from app.application.services.mail_service import MailService


@pytest.fixture
def resend() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(resend: AsyncMock) -> MailService:
    return MailService(resend)


@pytest.mark.asyncio
async def test_send_code_sends_generated_code_and_returns_it(
    service: MailService, resend: AsyncMock
):
    code = await service.send_code("reader@example.com")

    assert re.fullmatch(r"\d{6}", code)
    resend.send_code.assert_awaited_once_with("reader@example.com", code)


@pytest.mark.asyncio
async def test_codes_are_always_six_digits_including_leading_zeros(
    service: MailService, monkeypatch
):
    monkeypatch.setattr(
        "app.application.services.mail_service.secrets.randbelow", lambda n: 42
    )

    assert await service.create_code_for_send() == "000042"


@pytest.mark.asyncio
async def test_send_code_does_not_return_code_when_sending_fails(
    service: MailService, resend: AsyncMock
):
    resend.send_code.side_effect = RuntimeError("resend is down")

    with pytest.raises(RuntimeError):
        await service.send_code("reader@example.com")
