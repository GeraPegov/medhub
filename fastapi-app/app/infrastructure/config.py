from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent.parent.parent


class Settings(BaseSettings):
    SECRET_KEY: str
    SECRET_KEY_MIDDLEWARE: str
    SECRET_KEY_GO: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    ADMIN_DB_URL: str
    TEST_DB_URL: str
    PROD_DB_URL: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    HOST_REDIS: str
    PORT_REDIS: int
    ADMIN_API_URL: str
    ADMIN_PORT: str
    MAIN_PORT: str
    TEST_DB_URL_FOR_ADMIN_SERVICES: str
    RESEND_API_KEY: str
    MAIL_FROM: str
    SECRET_KEY_BY_CHECKING_TICKET: str
    API_SECRET_CLOUD_LUNA: str
    URL_CLOUD_RU: str
    API_SECRET_CLOUD_QWEN: str
    QDRANT_URL: str
    QDRANT_API_KEY: str


    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")


settings = Settings()
