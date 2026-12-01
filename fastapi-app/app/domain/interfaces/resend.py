from abc import ABC, abstractmethod


class IResend(ABC):
    @abstractmethod
    async def send_code(self, email: str, code: str):
        pass
