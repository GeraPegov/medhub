from datetime import UTC, datetime, timedelta

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.domain.interfaces.security_service import ISecurityService
from app.infrastructure.config import settings


class SecurityService(ISecurityService):
    """Хеширование паролей (Argon2) и JWT-токены доступа."""

    def __init__(self):
        self.pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

    def create_access_token(self, user_id: int) -> str:
        # python-jose трактует naive datetime как UTC, поэтому время задаётся явно в UTC.
        expire = datetime.now(UTC) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )
        payload = {"sub": str(user_id), "exp": expire}
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    def verify_token(self, token: str) -> int | None:
        try:
            payload = jwt.decode(
                token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
            )
            return int(payload.get("sub"))
        except (JWTError, TypeError, ValueError):
            return None

    def hash_password(self, password: str) -> str:
        return self.pwd_context.hash(password)

    def verify_password(self, plain_password: str, hashed: str) -> bool:
        return self.pwd_context.verify(plain_password, hashed)
