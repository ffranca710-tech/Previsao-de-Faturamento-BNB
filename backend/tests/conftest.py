import os
from pathlib import Path

import pytest

ORIGINAL = os.environ.get("ORIGINAL_BNB_XLS")


@pytest.fixture
def original_xls() -> Path:
    if not ORIGINAL or not Path(ORIGINAL).exists():
        pytest.skip("Defina ORIGINAL_BNB_XLS com o caminho da planilha original do BNB.")
    return Path(ORIGINAL)


EXEMPLO_ITENS = [  # valores numéricos do exemplo preenchido na planilha original
    ("Item 1", 30, 7000), ("Item 2", 50, 15000), ("Item 3", 10, 8000),
    ("Item 4", 20, 20000), ("Item 5", 20, 3000), ("Item 6", 60, 5000),
]
EXEMPLO_MESES = [150000] * 12


def dados_ficticios(**alteracoes):
    """Demonstrativo completo com DADOS FICTÍCIOS, só para testes."""
    from datetime import date
    from decimal import Decimal as D

    from app.calculo.motor import Item
    from app.demonstrativo.dados import DadosDemonstrativo, Representante
    base = dict(
        tipo="original", cliente_nome="EMPRESA EXEMPLO LTDA", cliente_documento="11.444.777/0001-61",
        data_demonstrativo=date(2026, 12, 7), municipio_uf="FORTALEZA - CE", atividade="Atividade de teste",
        profissional="PROFISSIONAL DE TESTE - CRC/CE 000000/O-0",
        representantes=[Representante("REPRESENTANTE UM", "529.982.247-25")],
        itens=[Item("Serviço A", D("30"), D("7000")), Item("Serviço B", D("50"), D("15000")),
               Item("Serviço C", D("10"), D("8000"))],
        receitas_mensais=[D("86666.67")] * 11 + [D("86666.63")],
        textos={"comentario_receita": "Comentário de teste sobre a receita prevista.",
                "canais_venda": "Canal de venda de teste.", "clientes": "Clientes de teste.",
                "experiencia": "Experiência de teste.", "origem_recursos": "Origem dos recursos de teste."},
    )
    base.update(alteracoes)
    return DadosDemonstrativo(**base)


@pytest.fixture(autouse=True)
def _zerar_tentativas_de_login():
    from app.core.seguranca import tentativas
    tentativas._falhas.clear()
    yield
