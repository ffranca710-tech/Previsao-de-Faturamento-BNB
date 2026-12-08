from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# O .env fica na pasta da instalação (ao lado do docker-compose.yml). Sem Docker, a API costuma
# ser iniciada de dentro de backend/: lemos o .env da raiz e, se houver, o da pasta atual
# (o da pasta atual vale por cima). Variáveis de ambiente valem por cima dos dois.
_RAIZ = Path(__file__).resolve().parents[2]
ARQUIVOS_ENV = (_RAIZ / ".env", Path(".env"))


def onde_esta_env() -> str | None:
    achados = [str(p.resolve()) for p in ARQUIVOS_ENV if p.is_file()]
    return " + ".join(dict.fromkeys(achados)) or None


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ARQUIVOS_ENV, env_file_encoding="utf-8", env_prefix="DRP_", extra="ignore")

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

    @field_validator("admin_email", mode="after")
    @classmethod
    def _email_limpo(cls, v: str | None) -> str | None:
        return v.strip().lower() or None if v else None

    @field_validator("admin_senha", mode="after")
    @classmethod
    def _senha_sem_fim_de_linha(cls, v: str | None) -> str | None:
        # .env salvo no Windows pode trazer "\r" no fim da linha; ele nunca faz parte da senha.
        return v.rstrip("\r\n") or None if v else None


@lru_cache
def config() -> Config:
    return Config()
