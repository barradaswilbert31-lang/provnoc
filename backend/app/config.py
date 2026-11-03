from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .agente import validar_url
from .sondas import comunidade_valida, credencial_snmp


def problemas_de_producao(s) -> list[str]:
    """O que impede a API de subir com AMBIENTE=producao (vazio: pode subir)."""
    problemas = []
    if s.enable_simulation:
        problemas.append("ENABLE_SIMULATION precisa ser false (as rotas de simulação derrubam equipamentos)")
    if s.scheduler_mode == "simulacao":
        problemas.append("SCHEDULER_MODE=simulacao não vale em produção: use coleta")
    if "troque" in s.jwt_secret.lower() or len(set(s.jwt_secret)) < 16:
        problemas.append("JWT_SECRET parece o valor de exemplo: gere uma chave aleatória "
                         "(python -c \"import secrets; print(secrets.token_urlsafe(48))\")")
    if s.app_url and not s.app_url.lower().startswith("https://"):
        problemas.append("APP_URL precisa começar com https://")
    if s.telegram_api_url != "https://api.telegram.org" and not s.telegram_api_url.startswith("https://"):
        problemas.append("TELEGRAM_API_URL precisa ser https:// em produção")
    return problemas


class Settings(BaseSettings):
    database_url: str
    # "producao" recusa na partida o que só serve em laboratório (ver problemas_de_producao)
    ambiente: Literal["desenvolvimento", "producao"] = "desenvolvimento"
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
    snmp_priv_protocol: Literal["AES"] = "AES"         # SNMPv3 authPriv: AES-128-CFB (RFC 3826)
    snmp_priv_password: SecretStr | None = None        # vazio: authNoPriv
    # GenieACS (TR-069) que a plataforma consulta direto, para os provedores com ACS "genieacs".
    # Fica no .env (e não numa tela) para nenhum provedor apontar a plataforma para um endereço
    # qualquer. Num provedor com coletor remoto, quem consulta o ACS é o coletor (ACS_URL dele).
    acs_url: str | None = None
    acs_usuario: str | None = None
    acs_senha: SecretStr | None = None
    acs_timeout: float = Field(5.0, gt=0, le=30)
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
    # notificações (enviadas pelo agendador): Telegram e/ou e-mail; sem nenhum, ficam só no histórico
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    telegram_api_url: str = "https://api.telegram.org"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True            # porta 465 usa TLS direto; as outras, STARTTLS
    notify_email_to: str | None = None    # um ou mais endereços, separados por vírgula
    app_url: str | None = None            # endereço da plataforma, para pôr links nos avisos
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

    @field_validator("telegram_api_url")
    @classmethod
    def telegram_https(cls, v: str) -> str:
        validar_url(v)   # o token vai na URL: só HTTPS (http:// só para localhost, nos testes)
        return v.rstrip("/")

    # o bot e o servidor de e-mail são da plataforma; o destino é de cada provedor
    # (TELEGRAM_CHAT_ID e NOTIFY_EMAIL_TO são o destino do provedor da plataforma)
    @property
    def telegram_bot_configurado(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_token.get_secret_value())

    @property
    def smtp_configurado(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def telegram_configurado(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_token.get_secret_value() and self.telegram_chat_id)

    @property
    def email_configurado(self) -> bool:
        return bool(self.smtp_host and self.smtp_from and self.notify_email_to)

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

    @model_validator(mode="after")
    def producao_segura(self):
        if self.ambiente == "producao":
            problemas = problemas_de_producao(self)
            if problemas:
                raise ValueError("AMBIENTE=producao: " + "; ".join(problemas))
        return self

    @property
    def credencial_snmp(self):
        """Comunidade (v2c), usuário SNMPv3 ou None (SNMP desligado)."""
        senha = self.snmp_auth_password.get_secret_value() if self.snmp_auth_password else None
        priv = self.snmp_priv_password.get_secret_value() if self.snmp_priv_password else None
        return credencial_snmp(self.snmp_version, self.snmp_community, self.snmp_user,
                               self.snmp_auth_protocol, senha, priv, self.snmp_priv_protocol)


settings = Settings()