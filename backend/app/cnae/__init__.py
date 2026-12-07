"""Tabela oficial de subclasses CNAE 2.3 (IBGE/CONCLA) e busca.

A tabela vem de dados/cnae/cnae_2_3_subclasses.csv, conferido por SHA-256 antes de importar.
A origem e as conferências estão em dados/cnae/FONTE.md.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from io import BytesIO
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import CnaeSubclasse

PASTA = Path(__file__).resolve().parents[2] / "dados" / "cnae"
ARQUIVO = PASTA / "cnae_2_3_subclasses.csv"
VERSAO_TABELA = "2.3"
SUBCLASSE = re.compile(r"^\d{4}-\d/\d{2}$")


class TabelaInvalida(Exception):
    pass


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com espaços simples, para busca."""
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).casefold().split())


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def _conferir(registros: list[dict]) -> list[dict]:
    """Formato dos códigos, unicidade e hierarquia (classe, grupo, divisão, seção)."""
    vistos = set()
    for r in registros:
        c = r["codigo"]
        if not SUBCLASSE.match(c) or c in vistos:
            raise TabelaInvalida(f"Código inválido ou repetido: {c}")
        if c[:6] != r["classe"] or c[:2] != r["divisao"] or r["grupo"] != f"{c[:2]}.{c[2]}":
            raise TabelaInvalida(f"Hierarquia inconsistente em {c}")
        if not re.fullmatch(r"[A-U]", r.get("secao") or ""):
            raise TabelaInvalida(f"Seção inválida em {c}: {r.get('secao')!r}")
        if not (r.get("descricao") or "").strip():
            raise TabelaInvalida(f"Subclasse {c} sem descrição")
        vistos.add(c)
    if not registros:
        raise TabelaInvalida("O arquivo não tem nenhuma subclasse CNAE.")
    return registros


def ler_tabela(caminho: Path = ARQUIVO) -> list[dict]:
    """Lê e confere a tabela do repositório (CSV): hash, formato dos códigos, unicidade e hierarquia."""
    dados = caminho.read_bytes()
    esperado_arq = caminho.with_name(caminho.name + ".sha256")
    if esperado_arq.exists() and hashlib.sha256(dados).hexdigest() != esperado_arq.read_text().strip():
        raise TabelaInvalida(f"SHA-256 de {caminho.name} não confere: o arquivo foi alterado.")
    return _conferir(_ler_csv(dados))


def importar(sessao: Session, caminho: Path = ARQUIVO) -> dict:
    """Carga inicial a partir do CSV do repositório (idempotente). Retorna contagens."""
    from app.cnae import atualizacao
    dados = caminho.read_bytes()
    registros = ler_tabela(caminho)
    analise = atualizacao.analisar(sessao, registros, modo="completa")
    if analise.mudou:
        atualizacao.aplicar(sessao, analise, origem="tabela_inicial", formato="csv", nome_arquivo=caminho.name,
                            sha256=hashlib.sha256(dados).hexdigest(), versao_tabela=VERSAO_TABELA)
    return {"total": analise.total, "novos": len(analise.novos), "alterados": len(analise.alterados)}


def garantir_tabela(sessao: Session) -> None:
    if not sessao.scalar(select(func.count()).select_from(CnaeSubclasse)):
        importar(sessao)
        sessao.commit()


# ---------------------------------------------------------------- leitura dos formatos aceitos

CAMPOS = ("codigo", "descricao", "classe", "classe_descricao", "grupo", "grupo_descricao",
          "divisao", "divisao_descricao", "secao", "secao_descricao")


def _ler_csv(dados: bytes) -> list[dict]:
    texto = dados.decode("utf-8-sig")
    leitor = csv.DictReader(texto.splitlines())
    faltam = set(CAMPOS) - set(leitor.fieldnames or [])
    if faltam:
        raise TabelaInvalida(f"CSV sem as colunas: {', '.join(sorted(faltam))}")
    regs = []
    for r in leitor:
        reg = {k: (r[k] or "").strip() for k in CAMPOS}
        for extra in ("atividades", "observacoes"):
            if r.get(extra):
                reg[extra] = [x.strip() for x in r[extra].split("|") if x.strip()]
        regs.append(reg)
    return regs


def _ler_ibge_json(dados: bytes) -> list[dict]:
    """Formato da API oficial do IBGE: servicodados.ibge.gov.br/api/v2/cnae/subclasses."""
    try:
        lista = json.loads(dados.decode("utf-8-sig"))
    except ValueError as e:
        raise TabelaInvalida("JSON inválido.") from e
    if isinstance(lista, dict):
        lista = [lista]
    regs = []
    try:
        for s in lista:
            sid = str(s["id"]).zfill(7)
            cl, gr = s["classe"], s["classe"]["grupo"]
            dv, se = gr["divisao"], gr["divisao"]["secao"]
            cid, gid = str(cl["id"]).zfill(5), str(gr["id"]).zfill(3)
            regs.append({
                "codigo": f"{sid[:4]}-{sid[4]}/{sid[5:]}", "descricao": s["descricao"].strip(),
                "classe": f"{cid[:4]}-{cid[4]}", "classe_descricao": cl["descricao"].strip(),
                "grupo": f"{gid[:2]}.{gid[2]}", "grupo_descricao": gr["descricao"].strip(),
                "divisao": str(dv["id"]).zfill(2), "divisao_descricao": dv["descricao"].strip(),
                "secao": str(se["id"]).strip().upper(), "secao_descricao": se["descricao"].strip(),
                "atividades": [a.strip() for a in s.get("atividades") or [] if a and a.strip()] or None,
                "observacoes": [o.strip() for o in (cl.get("observacoes") or []) + (s.get("observacoes") or [])
                                if o and o.strip()] or None,
            })
    except (KeyError, TypeError, AttributeError) as e:
        raise TabelaInvalida(f"JSON fora do formato da API CNAE do IBGE (campo {e}).") from e
    return regs


_NIVEIS = [("secao", re.compile(r"^(?:SE[CÇ][AÃ]O\s+)?([A-U])$", re.I)),
           ("divisao", re.compile(r"^(\d{2})$")),
           ("grupo", re.compile(r"^(\d{2}\.\d)$")),
           ("classe", re.compile(r"^(\d{2})\.?(\d{2})-?(\d)$")),
           ("subclasse", re.compile(r"^(\d{4})-?(\d)/?(\d{2})$"))]


def _ler_ibge_xlsx(dados: bytes) -> list[dict]:
    """Planilha "Estrutura Detalhada" de subclasses publicada pelo IBGE/CONCLA: uma linha por nível
    (seção, divisão, grupo, classe, subclasse) com o código numa coluna e a denominação ao lado."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(BytesIO(dados), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001
        raise TabelaInvalida("Não foi possível abrir a planilha .xlsx.") from e
    atual = {"secao": ("", ""), "divisao": ("", ""), "grupo": ("", ""), "classe": ("", "")}
    regs = []
    for linha in wb.worksheets[0].iter_rows(values_only=True):
        celulas = ["" if v is None else str(v).strip() for v in linha]
        for i, valor in enumerate(celulas[:6]):
            if not valor:
                continue
            nivel = next(((n, m) for n, m in _NIVEIS if m.match(valor)), None)
            if not nivel:
                continue
            descricao = next((c for c in celulas[i + 1:] if c and not any(m.match(c) for _, m in _NIVEIS)), "")
            if not descricao:
                break
            n, m = nivel
            g = m.match(valor).groups()
            if n == "subclasse":
                regs.append({"codigo": f"{g[0]}-{g[1]}/{g[2]}", "descricao": descricao,
                             **{f"{k}": v[0] for k, v in atual.items()},
                             **{f"{k}_descricao": v[1] for k, v in atual.items()}})
            else:
                codigo = {"secao": lambda: g[0].upper(), "divisao": lambda: g[0], "grupo": lambda: g[0],
                          "classe": lambda: f"{g[0]}{g[1]}-{g[2]}"}[n]()
                atual[n] = (codigo, descricao)
            break
    if not regs:
        raise TabelaInvalida("Nenhuma subclasse encontrada na planilha (esperado código como 4781-4/00).")
    return regs


def ler_arquivo(nome: str, dados: bytes) -> tuple[str, list[dict]]:
    """Identifica o formato pelo conteúdo (e extensão) e devolve (formato, registros conferidos)."""
    inicio = dados.lstrip()[:1]
    if dados[:2] == b"PK" or nome.lower().endswith(".xlsx"):
        return "ibge_xlsx", _conferir(_ler_ibge_xlsx(dados))
    if inicio in (b"[", b"{"):
        return "ibge_json", _conferir(_ler_ibge_json(dados))
    return "csv", _conferir(_ler_csv(dados))


def buscar(sessao: Session, termo: str, limite: int = 20, *, secao: str | None = None,
           divisao: str | None = None, incluir_inativos: bool = False) -> list[CnaeSubclasse]:
    """Busca por código (com ou sem pontuação, inclusive parcial), por palavras da descrição ou por
    atividade econômica (lista de atividades do IBGE, quando a tabela importada a traz).
    Filtros opcionais por seção (A-U) e divisão (2 dígitos). Subclasses inativas ficam de fora."""
    termo = (termo or "").strip()
    digitos = so_digitos(termo)
    q = select(CnaeSubclasse)
    if not incluir_inativos:
        q = q.where(CnaeSubclasse.ativo.is_(True))
    if secao:
        q = q.where(CnaeSubclasse.secao == secao.upper())
    if divisao:
        q = q.where(CnaeSubclasse.divisao == divisao)
    if digitos and len(digitos) == len(re.sub(r"[\s./-]", "", termo)):
        q = q.where(func.replace(func.replace(CnaeSubclasse.codigo, "-", ""), "/", "").like(f"{digitos}%"))
        return list(sessao.scalars(q.order_by(CnaeSubclasse.codigo).limit(limite)))
    palavras = [p for p in normalizar(termo).split() if len(p) >= 2 and p not in PARADAS]
    if not palavras:
        if secao or divisao:
            return list(sessao.scalars(q.order_by(CnaeSubclasse.codigo).limit(limite)))
        return []
    for p in palavras:
        q = q.where(or_(*[CnaeSubclasse.busca.like(f"%{a}%") for a in _alternativas(p)]))
    achados = list(sessao.scalars(q.limit(500)))
    # Mais relevante primeiro: palavras na própria descrição da subclasse, depois descrição mais curta.
    def nota(s):
        d = normalizar(s.descricao)
        return (-sum(any(a in d for a in _alternativas(p)) for p in palavras),
                not d.startswith(palavras[0]), len(d), s.codigo)
    return sorted(achados, key=nota)[:limite]


def atividade_encontrada(s: CnaeSubclasse, termo: str) -> str | None:
    """Primeira atividade do IBGE que contém todas as palavras pesquisadas (para mostrar o porquê do resultado)."""
    palavras = [p for p in normalizar(termo).split() if len(p) >= 2 and p not in PARADAS]
    if not palavras or not s.atividades:
        return None
    for at in s.atividades:
        n = normalizar(at)
        if all(any(a in n for a in _alternativas(p)) for p in palavras):
            return at
    return None


NIVEIS = ("secao", "divisao", "grupo", "classe")


def categorias(sessao: Session, nivel: str = "secao", pai: str | None = None) -> list[dict]:
    """Navegação pela hierarquia oficial: seções > divisões > grupos > classes, com a
    quantidade de subclasses ativas em cada uma. `pai` é o código do nível de cima."""
    if nivel not in NIVEIS:
        raise ValueError(f"Nível deve ser um de: {', '.join(NIVEIS)}")
    col = getattr(CnaeSubclasse, nivel)
    desc = getattr(CnaeSubclasse, f"{nivel}_descricao")
    q = select(col, func.max(desc), func.count()).where(CnaeSubclasse.ativo.is_(True)).group_by(col).order_by(col)
    i = NIVEIS.index(nivel)
    if pai and i > 0:
        q = q.where(getattr(CnaeSubclasse, NIVEIS[i - 1]) == pai)
    return [{"nivel": nivel, "codigo": c, "descricao": d, "subclasses": n} for c, d, n in sessao.execute(q)]


PARADAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "as", "os", "no", "na"}

# Palavras do dia a dia -> termos usados nas denominações oficiais. Só amplia a busca;
# o código e a descrição exibidos continuam sendo os da tabela oficial.
SINONIMOS = {
    "roupa": ["vestuario"], "roupas": ["vestuario"], "salao": ["cabeleireir"], "beleza": ["cabeleireir", "estetica"],
    "mercadinho": ["minimercad", "mercearia"], "supermercado": ["supermercad"], "oficina": ["manutencao e reparacao"],
    "academia": ["condicionamento fisico"], "dentista": ["odontolog"], "medico": ["medic"], "clinica": ["clinic", "ambulatorial"],
    "advogado": ["juridic"], "advocacia": ["juridic"], "contador": ["contabil"], "contabilidade": ["contabil"],
    "pet": ["animais domesticos"], "celular": ["telefon", "comunicacao"], "lanche": ["lanchonete"], "bar": ["bares"],
    "padaria": ["padaria"], "construcao": ["construc", "obras"], "frete": ["transporte rodoviario de carga"],
    "loja": ["comercio varejista"], "venda": ["comercio"], "vendas": ["comercio"], "ti": ["informacao", "software"],
    "software": ["software", "programas de computador"], "costura": ["confeccao", "costura"], "farmacia": ["farmaceutic"],
    "mecanica": ["mecanic"], "moto": ["motocicleta"], "motos": ["motocicleta"], "carro": ["veiculos automotores"],
}


def _alternativas(palavra: str) -> list[str]:
    alt = list(SINONIMOS.get(palavra, []))
    alt.append(palavra[:-2] if len(palavra) >= 7 else palavra)   # radical simples: farmacia ~ farmaceuticos
    return alt


def obter(sessao: Session, codigo: str) -> CnaeSubclasse | None:
    return sessao.get(CnaeSubclasse, codigo) if codigo else None


def codigo_valido(sessao: Session, codigo: str | None, *, exigir_ativo: bool = False) -> bool:
    """Confere o código na tabela oficial (vazio é aceito). A tabela é carregada na subida da API;
    sem ela nenhum código é aceito. Com `exigir_ativo`, recusa subclasse que saiu da tabela oficial."""
    if not codigo:
        return True
    s = sessao.get(CnaeSubclasse, codigo)
    return s is not None and (s.ativo or not exigir_ativo)
