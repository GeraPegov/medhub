import secrets

from app.domain.interfaces.resend import IResend


class MailService:
    def __init__(self, resend: IResend):
        self.resend = resend

    async def create_code_for_send(self) -> str:
        return f"{secrets.randbelow(1_000_000):06d}"

    async def send_code(self, email: str) -> str:
        code = await self.create_code_for_send()
        await self.resend.send_code(email, code)
        return code
