"""Perfil do LibreOffice usado em toda conversão e recálculo.

O formato de número do modelo do BNB (#,##0.00) depende do idioma de quem abre:
no Excel brasileiro ele mostra 1.234,56. O LibreOffice headless segue o idioma do
servidor, que costuma ser inglês e mostraria 1,234.56. Por isso cada execução usa
um perfil temporário com o idioma fixo em português do Brasil: ponto separa o
milhar e vírgula separa os centavos, como o banco lê o documento.
"""
from __future__ import annotations

from pathlib import Path

IDIOMA = "pt-BR"

_CONFIG = f"""<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooSetupSystemLocale" oor:op="fuse"><value>{IDIOMA}</value></prop></item>
</oor:items>
"""


def perfil(pasta: str | Path) -> str:
    """Prepara o perfil em `pasta` e devolve o argumento -env:UserInstallation."""
    usuario = Path(pasta) / "user"
    usuario.mkdir(parents=True, exist_ok=True)
    (usuario / "registrymodifications.xcu").write_text(_CONFIG, encoding="utf-8")
    return f"-env:UserInstallation=file://{Path(pasta).resolve()}"
