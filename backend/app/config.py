from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DRP_", extra="ignore")

    database_url: str = "sqlite:///./drp.db"
    jwt_segredo: str = "troque-este-segredo-em-producao-antes-de-usar"
    jwt_minutos: int = 60
    admin_email: str | None = None
    admin_senha: str | None = None
    pasta_documentos: str = "./documentos"
    # Cópias de segurança (Etapa 6 da finalização). Horas = 0 desliga a cópia automática.
    pasta_backups: str = "./backups"
    backup_automatico_horas: int = 0
    backup_retencao: int = 14
    # IA (Etapa 6). A chave é lida pelo SDK da variável ANTHROPIC_API_KEY; sem ela a geração fica desligada.
    ia_modelo: str = "claude-opus-5-5"
    ia_esforco: str = "medium"
    pasta_frontend: str = str(Path(__file__).resolve().parents[2] / "frontend" / "dist")


@lru_cache
def config() -> Config:
    return Config()
