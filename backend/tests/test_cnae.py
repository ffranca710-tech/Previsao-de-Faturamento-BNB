"""Etapa 5: tabela oficial CNAE 2.3 e busca."""
import csv
import shutil

import pytest
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app import cnae
from app.db import Base, criar_engine


@pytest.fixture(scope="module")
def sessao():
    e = criar_engine("sqlite:///:memory:")
    Base.metadata.create_all(e)
    with sessionmaker(bind=e)() as s:
        cnae.importar(s)
        yield s


def test_tabela_tem_estrutura_oficial_2_3():
    linhas = cnae.ler_tabela()
    # CNAE-Subclasses 2.3: 21 seções, 87 divisões e 1.332 subclasses (classes 4790-3 e 7010-7 não têm subclasse).
    assert len(linhas) == 1332
    assert len({r["secao"] for r in linhas}) == 21 and len({r["divisao"] for r in linhas}) == 87
    assert len({r["classe"] for r in linhas}) == 671 and len({r["grupo"] for r in linhas}) == 283
    por = {r["codigo"]: r for r in linhas}
    assert por["4781-4/00"]["descricao"] == "Comércio varejista de artigos do vestuário e acessórios"
    assert por["9602-5/01"]["descricao"] == "Cabeleireiros, manicure e pedicure"
    assert por["8690-9/01"]["secao"] == "Q" and por["0111-3/01"]["secao_descricao"].startswith("AGRICULTURA")
    assert por["9900-8/00"]["secao"] == "U"


def test_hash_protege_a_tabela(tmp_path):
    copia = tmp_path / cnae.ARQUIVO.name
    shutil.copy(cnae.ARQUIVO, copia)
    shutil.copy(cnae.ARQUIVO.with_name(cnae.ARQUIVO.name + ".sha256"), tmp_path)
    copia.write_text(copia.read_text(encoding="utf-8").replace("Cultivo de arroz", "Cultivo de feijão"), encoding="utf-8")
    with pytest.raises(cnae.TabelaInvalida, match="SHA-256"):
        cnae.ler_tabela(copia)


def test_hierarquia_inconsistente_e_recusada(tmp_path):
    linhas = list(csv.DictReader(cnae.ARQUIVO.read_text(encoding="utf-8").splitlines()))
    linhas[0]["classe"] = "9999-9"
    arq = tmp_path / "t.csv"
    with arq.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    with pytest.raises(cnae.TabelaInvalida, match="Hierarquia"):
        cnae.ler_tabela(arq)


def test_importacao_idempotente(sessao):
    assert cnae.importar(sessao) == {"total": 1332, "novos": 0, "alterados": 0}


@pytest.mark.parametrize("termo,esperado", [
    ("8690-9/01", "8690-9/01"), ("8690901", "8690-9/01"), ("4781", "4781-4/00"),
    ("salão de beleza", "9602-5/01"), ("loja de roupas", "4781-4/00"), ("academia", "9313-1/00"),
    ("restaurante", "5611-2/01"), ("Comércio varejista de calçados", "4782-2/01"), ("dentista", "8630-5/04"),
])
def test_busca(sessao, termo, esperado):
    assert cnae.buscar(sessao, termo)[0].codigo == esperado


def test_busca_vazia_ou_sem_resultado(sessao):
    assert cnae.buscar(sessao, "") == [] and cnae.buscar(sessao, "de") == []
    assert cnae.buscar(sessao, "xyzxyz") == []


def test_codigo_valido(sessao):
    assert cnae.codigo_valido(sessao, "8690-9/01") and cnae.codigo_valido(sessao, None)
    assert not cnae.codigo_valido(sessao, "8690-9/77")
