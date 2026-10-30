from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .agente import validar_url
from .sondas import comunidade_valida, credencial_snmp


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 30
    enable_simulation: bool = False
    snmp_community: str | None = None
    snmp_port: int = Field(161, ge=1, le=65535)
    snmp_timeout: float = Field(1.0, gt=0, le=10)
    snmp_version: Literal["2c", "3"] = "2c"
    snmp_user: str | None = None                       # SNMPv3 (nível authNoPriv)
    snmp_auth_protocol: Literal["SHA", "SHA-256"] = "SHA-256"
    snmp_auth_password: SecretStr | None = None
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    scheduler_enabled: bool = False      # desligado por padrão: ninguém coleta sem pedir
    scheduler_mode: str = "coleta"        # "coleta" (rede real) ou "simulacao" (laboratório)
    scheduler_interval: int = 60          # segundos entre o início de um ciclo e o do próximo
    retention_days: int = 30              # 0 desliga a limpeza automática
    # backup do banco feito pelo agendador (também há o comando python -m app.cli backup)
    backup_enabled: bool = False
    backup_dir: str = str(Path(__file__).resolve().parents[2] / "backups")   # fora do git
    backup_keep: int = 7                  # quantos arquivos guardar (os mais antigos são apagados)
    backup_interval_hours: int = 24
    backup_test_restore: bool = True      # restaura cada backup num banco temporário e confere
    zabbix_url: str | None = None         # importação de topologia pelo Zabbix (somente leitura)
    zabbix_token: SecretStr | None = None
    zabbix_group: str | None = None       # vazio: todos os hosts que o token enxerga
    zabbix_ca_file: str | None = None     # certificado próprio do Zabbix, se não for de autoridade pública

    @field_validator("zabbix_url")
    @classmethod
    def zabbix_https(cls, v: str | None) -> str | None:
        if not v:
            return None
        validar_url(v)   # https://, ou http:// só para localhost
        return v

    @property
    def zabbix_configurado(self) -> bool:
        return bool(self.zabbix_url and self.zabbix_token and self.zabbix_token.get_secret_value())

    @field_validator("snmp_community")
    @classmethod
    def comunidade_forte(cls, v: str | None) -> str | None:
        return comunidade_valida(v)

    @model_validator(mode="after")
    def snmp_coerente(self):
        self.credencial_snmp   # recusa na partida um SNMPv3 sem usuário ou com senha curta
        return self

    @property
    def credencial_snmp(self):
        """Comunidade (v2c), usuário SNMPv3 ou None (SNMP desligado)."""
        senha = self.snmp_auth_password.get_secret_value() if self.snmp_auth_password else None
        return credencial_snmp(self.snmp_version, self.snmp_community, self.snmp_user,
                               self.snmp_auth_protocol, senha)


settings = Settings()