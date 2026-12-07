from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.validacao.documentos import cpf_valido, formatar_cpf, formatar_documento

UFS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
       "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioCriar(BaseModel):
    nome: str = Field(min_length=2, max_length=200)
    email: EmailStr
    senha: str = Field(min_length=10)
    papel: str = Field(pattern="^(admin|contador|revisor)$")


class UsuarioSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    email: str
    papel: str
    ativo: bool


class ProfissionalEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=200)
    conselho: str = Field(pattern="^(CRC|CRA|CORECON|CREA)$")
    registro: str = Field(min_length=3, max_length=40)
    uf: str

    @field_validator("uf")
    @classmethod
    def _uf(cls, v: str) -> str:
        v = v.upper()
        if v not in UFS:
            raise ValueError("UF inválida.")
        return v


class ProfissionalSaida(ProfissionalEntrada):
    model_config = ConfigDict(from_attributes=True)
    id: int
    texto_modelo: str


class RepresentanteEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=200)
    cpf: str

    @field_validator("cpf")
    @classmethod
    def _cpf(cls, v: str) -> str:
        if not cpf_valido(v):
            raise ValueError("CPF inválido.")
        return formatar_cpf(v)


class RepresentanteSaida(RepresentanteEntrada):
    model_config = ConfigDict(from_attributes=True)
    ordem: int


class EmpresaEntrada(BaseModel):
    razao_social: str = Field(min_length=2, max_length=300)
    documento: str
    municipio: str = Field(min_length=2, max_length=120)
    uf: str
    cnae_principal: str | None = Field(default=None, pattern=r"^\d{4}-\d/\d{2}$")
    representantes: list[RepresentanteEntrada] = Field(default_factory=list, max_length=5)
    motivo: str | None = Field(default=None, description="Motivo da alteração, gravado no histórico")

    @field_validator("documento")
    @classmethod
    def _doc(cls, v: str) -> str:
        return formatar_documento(v)

    @field_validator("uf")
    @classmethod
    def _uf(cls, v: str) -> str:
        v = v.upper()
        if v not in UFS:
            raise ValueError("UF inválida.")
        return v


class EmpresaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    razao_social: str
    documento: str
    tipo_documento: str
    municipio: str
    uf: str
    municipio_uf: str
    cnae_principal: str | None
    representantes: list[RepresentanteSaida]


class HistoricoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    entidade: str
    entidade_id: str
    acao: str
    campo: str | None
    valor_anterior: str | None
    valor_novo: str | None
    usuario_id: int | None
    motivo: str | None
    data_hora: datetime
