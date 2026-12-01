from abc import ABC, abstractmethod


class ISecurityService(ABC):
    @abstractmethod
    def create_access_token(self, user_id: int) -> str:
        pass

    @abstractmethod
    def verify_token(self, token: str) -> int | None:
        pass

    @abstractmethod
    def hash_password(self, password: str) -> str:
        pass

    @abstractmethod
    def verify_password(self, plain_password: str, hashed: str) -> bool:
        pass
