from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 30
    enable_simulation: bool = False
    snmp_community: str | None = None
    snmp_port: int = Field(161, ge=1, le=65535)
    snmp_timeout: float = Field(1.0, gt=0, le=10)
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    scheduler_enabled: bool = False      # desligado por padrão: ninguém coleta sem pedir
    scheduler_mode: str = "coleta"        # "coleta" (rede real) ou "simulacao" (laboratório)
    scheduler_interval: int = 60          # segundos entre o início de um ciclo e o do próximo
    retention_days: int = 30              # 0 desliga a limpeza automática

    @field_validator("snmp_community")
    @classmethod
    def comunidade_forte(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v.lower() in {"public", "private"} or len(v) < 12:
            raise ValueError("SNMP_COMMUNITY precisa ter 12 caracteres ou mais e não pode ser "
                             "'public' nem 'private'")
        return v


settings = Settings()