"""Modelo de dados (ver docs/arquitetura.md, seção Banco de dados).

Valores monetários e quantidades: NUMERIC(15,2). Nunca float.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

Dinheiro = Numeric(15, 2, asdecimal=True)


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    papel: Mapped[str] = mapped_column(String(20), default="contador")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    __table_args__ = (CheckConstraint("papel in ('admin','contador','revisor')", name="ck_usuario_papel"),)


class Profissional(Base):
    __tablename__ = "profissional"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    conselho: Mapped[str] = mapped_column(String(20))          # CRC, CRA, CORECON, CREA
    registro: Mapped[str] = mapped_column(String(40))
    uf: Mapped[str] = mapped_column(String(2))

    @property
    def texto_modelo(self) -> str:
        """Texto da célula H14 no padrão do exemplo do BNB: 'NOME - CRC/UF NÚMERO'."""
        return f"{self.nome} - {self.conselho}/{self.uf} {self.registro}"


class Municipio(Base):
    __tablename__ = "municipio"
    codigo_ibge: Mapped[str] = mapped_column(String(7), primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), index=True)
    uf: Mapped[str] = mapped_column(String(2), index=True)


class Empresa(Base):
    __tablename__ = "empresa"
    id: Mapped[int] = mapped_column(primary_key=True)
    razao_social: Mapped[str] = mapped_column(String(300))
    documento: Mapped[str] = mapped_column(String(18), unique=True)      # formatado
    tipo_documento: Mapped[str] = mapped_column(String(4))               # CNPJ | CPF
    municipio: Mapped[str] = mapped_column(String(120))
    uf: Mapped[str] = mapped_column(String(2))
    codigo_municipio_ibge: Mapped[str | None] = mapped_column(String(7))
    cnae_principal: Mapped[str | None] = mapped_column(String(9))       # espelho do CNAE principal de `cnaes`
    nome_fantasia: Mapped[str | None] = mapped_column(String(200))
    observacoes: Mapped[str | None] = mapped_column(Text)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    criado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    representantes: Mapped[list[Representante]] = relationship(
        back_populates="empresa", cascade="all, delete-orphan", order_by="Representante.ordem")
    cnaes: Mapped[list[EmpresaCnae]] = relationship(
        back_populates="empresa", cascade="all, delete-orphan", order_by="EmpresaCnae.ordem")

    @property
    def cnaes_secundarios(self) -> list[str]:
        return [c.codigo for c in self.cnaes if c.tipo == "secundario"]

    @property
    def municipio_uf(self) -> str:
        return f"{self.municipio.upper()} - {self.uf.upper()}"


class Representante(Base):
    __tablename__ = "representante"
    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(200))
    cpf: Mapped[str] = mapped_column(String(14))
    ordem: Mapped[int] = mapped_column(Integer)
    empresa: Mapped[Empresa] = relationship(back_populates="representantes")
    __table_args__ = (CheckConstraint("ordem between 1 and 5", name="ck_representante_ordem"),
                      UniqueConstraint("empresa_id", "ordem"))


class EmpresaCnae(Base):
    """CNAEs da empresa: exatamente um principal (ordem 0) e até 99 secundários, como no CNPJ."""
    __tablename__ = "empresa_cnae"
    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id", ondelete="CASCADE"), index=True)
    codigo: Mapped[str] = mapped_column(ForeignKey("cnae_subclasse.codigo"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    ordem: Mapped[int] = mapped_column(Integer)
    empresa: Mapped[Empresa] = relationship(back_populates="cnaes")
    subclasse: Mapped[CnaeSubclasse] = relationship(lazy="joined")

    @property
    def descricao(self) -> str | None:
        return self.subclasse.descricao if self.subclasse else None

    @property
    def ativo(self) -> bool:
        return bool(self.subclasse.ativo) if self.subclasse else False
    __table_args__ = (CheckConstraint("tipo in ('principal','secundario')", name="ck_empresa_cnae_tipo"),
                      CheckConstraint("ordem between 0 and 99", name="ck_empresa_cnae_ordem"),
                      UniqueConstraint("empresa_id", "codigo"))


class Demonstrativo(Base):
    __tablename__ = "demonstrativo"
    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id"))
    profissional_id: Mapped[int | None] = mapped_column(ForeignKey("profissional.id"))
    status: Mapped[str] = mapped_column(String(20), default="rascunho")
    versao_atual: Mapped[int] = mapped_column(Integer, default=1)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    versoes: Mapped[list[DemonstrativoVersao]] = relationship(back_populates="demonstrativo",
                                                              order_by="DemonstrativoVersao.numero")
    empresa: Mapped[Empresa] = relationship()
    profissional: Mapped[Profissional | None] = relationship()
    __table_args__ = (CheckConstraint("status in ('rascunho','em_revisao','aprovado','emitido')",
                                      name="ck_demonstrativo_status"),)


class DemonstrativoVersao(Base):
    __tablename__ = "demonstrativo_versao"
    id: Mapped[int] = mapped_column(primary_key=True)
    demonstrativo_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo.id"))
    numero: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[str] = mapped_column(String(13), default="original")       # original | retificadora
    data_demonstrativo: Mapped[date | None] = mapped_column(Date)
    atividade: Mapped[str | None] = mapped_column(String(300))
    cnae: Mapped[str | None] = mapped_column(String(9))
    total_produtos: Mapped[Decimal | None] = mapped_column(Dinheiro)
    total_meses: Mapped[Decimal | None] = mapped_column(Dinheiro)
    motivo_diferenca: Mapped[str | None] = mapped_column(Text)
    hash_conteudo: Mapped[str | None] = mapped_column(String(64))
    criado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    demonstrativo: Mapped[Demonstrativo] = relationship(back_populates="versoes")
    itens: Mapped[list[ItemProduto]] = relationship(cascade="all, delete-orphan", order_by="ItemProduto.ordem")
    receitas: Mapped[list[ReceitaMensal]] = relationship(cascade="all, delete-orphan", order_by="ReceitaMensal.mes")
    textos: Mapped[list[TextoSecao]] = relationship(cascade="all, delete-orphan")
    cenarios: Mapped[list[CenarioProjecao]] = relationship(cascade="all, delete-orphan")
    informacoes: Mapped[list[InformacaoSecao]] = relationship(cascade="all, delete-orphan")
    premissas: Mapped[list[PremissaCenario]] = relationship(cascade="all, delete-orphan", order_by="PremissaCenario.id")
    __table_args__ = (UniqueConstraint("demonstrativo_id", "numero"),
                      CheckConstraint("tipo in ('original','retificadora')", name="ck_versao_tipo"))


class ItemProduto(Base):
    __tablename__ = "item_produto"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"))
    ordem: Mapped[int] = mapped_column(Integer)
    nome: Mapped[str] = mapped_column(String(200))
    quantidade_ano: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_unitario: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_total: Mapped[Decimal | None] = mapped_column(Dinheiro)
    capacidade_mensal: Mapped[Decimal | None] = mapped_column(Dinheiro)   # quantidade máxima por mês (opcional)
    __table_args__ = (CheckConstraint("ordem between 1 and 6", name="ck_item_ordem"),
                      UniqueConstraint("versao_id", "ordem"))


class ReceitaMensal(Base):
    __tablename__ = "receita_mensal"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"))
    mes: Mapped[int] = mapped_column(Integer)
    receita_prevista: Mapped[Decimal | None] = mapped_column(Dinheiro)
    mes_referencia: Mapped[date | None] = mapped_column(Date)
    __table_args__ = (CheckConstraint("mes between 1 and 12", name="ck_receita_mes"),
                      UniqueConstraint("versao_id", "mes"))


SECOES = ("comentario_receita", "canais_venda", "clientes", "experiencia", "origem_recursos")


class TextoSecao(Base):
    __tablename__ = "texto_secao"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"))
    secao: Mapped[str] = mapped_column(String(30))
    texto: Mapped[str] = mapped_column(Text)
    origem: Mapped[str] = mapped_column(String(12), default="manual")       # manual | biblioteca | ia
    status: Mapped[str] = mapped_column(String(10), default="sugerido")     # sugerido | editado | aprovado
    aprovado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    aprovado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nivel: Mapped[str | None] = mapped_column(String(10))                # sintetico | tecnico | completo
    __table_args__ = (UniqueConstraint("versao_id", "secao"),)


class InformacaoSecao(Base):
    """Dados reais informados pelo usuário para um campo de justificativa (questionário).
    São a única fonte de fatos do campo para a IA e para os modelos da biblioteca."""
    __tablename__ = "informacao_secao"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"), index=True)
    secao: Mapped[str] = mapped_column(String(30))
    dados: Mapped[dict] = mapped_column(JSON)
    atualizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    __table_args__ = (UniqueConstraint("versao_id", "secao"),)


class CnaeSubclasse(Base):
    __tablename__ = "cnae_subclasse"
    codigo: Mapped[str] = mapped_column(String(9), primary_key=True)        # 8650-0/04
    descricao: Mapped[str] = mapped_column(String(300), index=True)
    classe: Mapped[str] = mapped_column(String(7), index=True)
    grupo: Mapped[str] = mapped_column(String(5))
    divisao: Mapped[str] = mapped_column(String(2))
    secao: Mapped[str] = mapped_column(String(1))
    versao_tabela: Mapped[str] = mapped_column(String(10))
    importado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    classe_descricao: Mapped[str | None] = mapped_column(String(300))
    grupo_descricao: Mapped[str | None] = mapped_column(String(300))
    divisao_descricao: Mapped[str | None] = mapped_column(String(300))
    secao_descricao: Mapped[str | None] = mapped_column(String(300))
    busca: Mapped[str | None] = mapped_column(Text)     # código + descrições em minúsculas e sem acento
    atividades: Mapped[list | None] = mapped_column(JSON)        # lista de atividades do IBGE (quando o arquivo traz)
    observacoes: Mapped[list | None] = mapped_column(JSON)       # notas "compreende / não compreende"
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class CnaeAtualizacao(Base):
    """Registro de cada carga ou atualização da tabela CNAE: origem, hash do arquivo e o que mudou."""
    __tablename__ = "cnae_atualizacao"
    id: Mapped[int] = mapped_column(primary_key=True)
    data_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    origem: Mapped[str] = mapped_column(String(20))           # tabela_inicial | arquivo | ibge_api
    nome_arquivo: Mapped[str | None] = mapped_column(String(255))
    formato: Mapped[str] = mapped_column(String(20))          # csv | ibge_json | ibge_xlsx
    sha256: Mapped[str] = mapped_column(String(64))
    versao_tabela: Mapped[str] = mapped_column(String(10))
    modo: Mapped[str] = mapped_column(String(10))             # completa | parcial
    total: Mapped[int] = mapped_column(Integer)
    novos: Mapped[int] = mapped_column(Integer)
    alterados: Mapped[int] = mapped_column(Integer)
    desativados: Mapped[int] = mapped_column(Integer)
    reativados: Mapped[int] = mapped_column(Integer)
    enriquecidos: Mapped[int] = mapped_column(Integer)
    detalhe: Mapped[dict | None] = mapped_column(JSON)        # códigos e campos alterados (auditoria)
    motivo: Mapped[str | None] = mapped_column(Text)


class ModeloJustificativa(Base):
    __tablename__ = "modelo_justificativa"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_cnae: Mapped[str] = mapped_column(String(9), index=True)
    secao: Mapped[str] = mapped_column(String(30))
    texto: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="rascunho")   # rascunho | aprovado | arquivado
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    versao: Mapped[int] = mapped_column(Integer, default=1)
    titulo: Mapped[str | None] = mapped_column(String(120))
    observacao: Mapped[str | None] = mapped_column(Text)
    aprovado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    aprovado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=agora)
    nivel_texto: Mapped[str] = mapped_column(String(10), default="tecnico", server_default="tecnico")


class SazonalidadeCnae(Base):
    __tablename__ = "sazonalidade_cnae"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_cnae: Mapped[str] = mapped_column(String(9), index=True)
    fatores: Mapped[list] = mapped_column(JSON)          # 12 fatores, soma = 12
    fonte: Mapped[str] = mapped_column(Text)
    aprovado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class CenarioProjecao(Base):
    __tablename__ = "cenario_projecao"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"))
    metodo: Mapped[str] = mapped_column(String(20))      # uniforme | rampa | crescimento | sazonal | personalizada | manual
    cenario: Mapped[str | None] = mapped_column(String(12))   # conservador | realista | otimista (quando aplicado de um cenário)
    parametros: Mapped[dict] = mapped_column(JSON, default=dict)
    mes_inicial: Mapped[date | None] = mapped_column(Date)
    memoria: Mapped[list[MemoriaCalculo]] = relationship(cascade="all, delete-orphan", order_by="MemoriaCalculo.mes")


class PremissaCenario(Base):
    """Premissas configuráveis de um cenário (conservador, realista, otimista) do demonstrativo."""
    __tablename__ = "premissa_cenario"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(12))
    variacao_quantidade: Mapped[Decimal] = mapped_column(Numeric(9, 4), default=Decimal(0))
    variacao_preco: Mapped[Decimal] = mapped_column(Numeric(9, 4), default=Decimal(0))
    metodo: Mapped[str | None] = mapped_column(String(20))     # vazio = mesmo método da projeção do demonstrativo
    parametros: Mapped[dict] = mapped_column(JSON, default=dict)
    justificativa: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("versao_id", "nome"),
                      CheckConstraint("nome in ('conservador','realista','otimista')", name="ck_premissa_nome"))


class MemoriaCalculo(Base):
    __tablename__ = "memoria_calculo"
    id: Mapped[int] = mapped_column(primary_key=True)
    cenario_id: Mapped[int] = mapped_column(ForeignKey("cenario_projecao.id", ondelete="CASCADE"))
    mes: Mapped[int] = mapped_column(Integer)
    formula: Mapped[str] = mapped_column(Text)
    entradas: Mapped[dict] = mapped_column(JSON, default=dict)
    resultado: Mapped[Decimal] = mapped_column(Dinheiro)


class HistoricoAlteracao(Base):
    """Somente inserção. Nunca atualizar nem apagar."""
    __tablename__ = "historico_alteracao"
    id: Mapped[int] = mapped_column(primary_key=True)
    entidade: Mapped[str] = mapped_column(String(40), index=True)
    entidade_id: Mapped[str] = mapped_column(String(40), index=True)
    acao: Mapped[str] = mapped_column(String(10))           # criar | alterar | excluir
    campo: Mapped[str | None] = mapped_column(String(60))
    valor_anterior: Mapped[str | None] = mapped_column(Text)
    valor_novo: Mapped[str | None] = mapped_column(Text)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    motivo: Mapped[str | None] = mapped_column(Text)
    data_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)


class UsoIA(Base):
    __tablename__ = "uso_ia"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int | None] = mapped_column(ForeignKey("demonstrativo_versao.id"))
    secao: Mapped[str] = mapped_column(String(30))
    modelo: Mapped[str] = mapped_column(String(60))
    prompt_resumo: Mapped[str] = mapped_column(Text)
    resposta: Mapped[str] = mapped_column(Text)
    tokens: Mapped[int | None] = mapped_column(Integer)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    data_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    nivel: Mapped[str | None] = mapped_column(String(10))
    verificacao: Mapped[dict | None] = mapped_column(JSON)        # números sem fonte, lacunas, tamanho


class DocumentoGerado(Base):
    __tablename__ = "documento_gerado"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("demonstrativo_versao.id"))
    tipo: Mapped[str] = mapped_column(String(4))            # xlsx | xls | pdf
    caminho: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    versao_modelo_bnb: Mapped[str] = mapped_column(String(10))
    gerado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    gerado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    composicao: Mapped[dict | None] = mapped_column(JSON)     # de onde veio cada parte do documento
    conferencia: Mapped[dict | None] = mapped_column(JSON)    # verificações feitas reabrindo o arquivo exportado


class AutorizacaoModelo(Base):
    """Autorização de administrador para uma mudança no conteúdo institucional do modelo BNB.
    Somente inserção."""
    __tablename__ = "autorizacao_modelo"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao_modelo: Mapped[str] = mapped_column(String(10))
    impressao_digital: Mapped[str] = mapped_column(String(64), index=True)
    motivo: Mapped[str] = mapped_column(Text)
    diferencas: Mapped[list] = mapped_column(JSON, default=list)
    autorizado_por: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    autorizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class ModeloBNB(Base):
    __tablename__ = "modelo_bnb"
    id: Mapped[int] = mapped_column(primary_key=True)
    versao: Mapped[str] = mapped_column(String(10), unique=True)       # 2021-08-02
    arquivo: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    mapa_celulas: Mapped[dict] = mapped_column(JSON)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
