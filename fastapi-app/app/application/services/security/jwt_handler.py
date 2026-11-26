from datetime import UTC, datetime, timedelta

from jose import JWTError, jwt

from app.infrastructure.config import settings


class JWTHandler:
    def create_token(self, user_id: int) -> str:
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
            user_id = int(payload.get("sub"))
            return user_id
        except JWTError:
            return None
