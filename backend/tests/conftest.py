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
