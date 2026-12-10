from pydantic import HttpUrl, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DB_CONNECTION: str
    SECRET_KEY: str
    ALGORITHM: str
    EXP_TIME: PositiveInt

    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = ""
    REDIS_URL: str = ""
    SESSION_COOKIE_SECURE: bool = True
    GOOGLE_CLIENT_ID: str = ""
    APP_BASE_URL: HttpUrl | None = None


settings = Settings()
