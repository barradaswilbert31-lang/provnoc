from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    enable_simulation: bool = False
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")


settings = Settings()