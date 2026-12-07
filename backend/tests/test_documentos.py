from datetime import date

import pytest

from app.validacao.documentos import (cnpj_valido, cpf_valido, data_br, formatar_documento,
                                      tipo_documento)


def test_cpf():
    assert cpf_valido("529.982.247-25")
    assert cpf_valido("52998224725")
    assert not cpf_valido("529.982.247-24")
    assert not cpf_valido("111.111.111-11")
    assert not cpf_valido("123")


def test_cnpj():
    assert cnpj_valido("11.444.777/0001-61")
    assert not cnpj_valido("11.444.777/0001-62")
    assert not cnpj_valido("00000000000000")


def test_tipo_e_formatacao():
    assert tipo_documento("11444777000161") == "CNPJ"
    assert tipo_documento("52998224725") == "CPF"
    assert formatar_documento("11444777000161") == "11.444.777/0001-61"
    assert formatar_documento("52998224725") == "529.982.247-25"
    with pytest.raises(ValueError):
        formatar_documento("123")


def test_data_brasileira():
    assert data_br("01/12/2026") == date(2026, 12, 1)
    with pytest.raises(ValueError):
        data_br("12/31/2026")       # formato americano é recusado
