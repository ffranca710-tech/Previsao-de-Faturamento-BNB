from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DRP_", extra="ignore")

    database_url: str = "sqlite:///./drp.db"
    jwt_segredo: str = "troque-este-segredo-em-producao-antes-de-usar"
    jwt_minutos: int = 60
    admin_email: str | None = None
    admin_senha: str | None = None


@lru_cache
def config() -> Config:
    return Config()
