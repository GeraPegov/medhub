import time

import pytest
from jose import jwt

from app.application.services.security.security_service import SecurityService
from app.infrastructure.config import settings


@pytest.fixture
def service() -> SecurityService:
    return SecurityService()


def test_token_expires_after_configured_minutes_regardless_of_server_timezone(
    service: SecurityService,
):
    token = service.create_access_token(42)

    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])

    expected_ttl = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert abs((claims["exp"] - time.time()) - expected_ttl) < 5


def test_verify_token_returns_user_id(service: SecurityService):
    assert service.verify_token(service.create_access_token(42)) == 42


@pytest.mark.parametrize("token", ["not-a-token", "", "a.b.c"])
def test_verify_token_rejects_garbage(service: SecurityService, token: str):
    assert service.verify_token(token) is None


def test_verify_token_rejects_token_signed_with_other_key(service: SecurityService):
    forged = jwt.encode({"sub": "42"}, "other-secret", algorithm=settings.ALGORITHM)

    assert service.verify_token(forged) is None


def test_verify_token_rejects_non_numeric_subject(service: SecurityService):
    token = jwt.encode(
        {"sub": "not-a-number"}, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )

    assert service.verify_token(token) is None


def test_hash_password_is_salted_argon2_and_never_the_plain_text(
    service: SecurityService,
):
    first = service.hash_password("Str0ngPassw0rd")
    second = service.hash_password("Str0ngPassw0rd")

    assert first != "Str0ngPassw0rd"
    assert first.startswith("$argon2")
    assert first != second


def test_verify_password_accepts_only_the_original_password(service: SecurityService):
    hashed = service.hash_password("Str0ngPassw0rd")

    assert service.verify_password("Str0ngPassw0rd", hashed) is True
    assert service.verify_password("wrong-password", hashed) is False
