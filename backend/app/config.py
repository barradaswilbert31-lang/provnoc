from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 30
    enable_simulation: bool = False
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")


settings = Settings()