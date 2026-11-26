import time

from jose import jwt

from app.application.services.security.jwt_handler import JWTHandler
from app.infrastructure.config import settings


def test_token_expires_after_configured_minutes_regardless_of_server_timezone():
    token = JWTHandler().create_token(42)

    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])

    expected_ttl = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert abs((claims["exp"] - time.time()) - expected_ttl) < 5


def test_verify_token_returns_user_id():
    handler = JWTHandler()

    assert handler.verify_token(handler.create_token(42)) == 42


def test_verify_token_rejects_garbage():
    assert JWTHandler().verify_token("not-a-token") is None
