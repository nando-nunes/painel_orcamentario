"""Especificação de ``utils.emendas``. Fica pulada até a regra ser definida."""

import pytest

from smdhc_etl.domain.dimensoes import MembroDimensao
from smdhc_etl.utils.emendas import identificar_emenda


@pytest.mark.skip(reason="forma canônica/regra a definir")
def test_identificar_emenda_devolve_membro_ou_none() -> None:
    """A docstring não traz exemplos: só o tipo de retorno está fixado (membro ou ``None``)."""
    resultado = identificar_emenda({}, 2026)
    assert resultado is None or isinstance(resultado, MembroDimensao)
