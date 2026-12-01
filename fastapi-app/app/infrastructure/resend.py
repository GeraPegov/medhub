import httpx

from app.domain.interfaces.resend import IResend
from app.infrastructure.config import settings


class Resend(IResend):
    async def send_code(self, email: str, code: str) -> None:

        api_sender_key = settings.RESEND_API_KEY
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {api_sender_key}"},
                json={
                    "from": settings.MAIL_FROM,
                    "to": [email],
                    "subject": "Подтвержение регистрации",
                    "text": f"ваш код регистрации: {code}",
                },
            )
            response.raise_for_status()
