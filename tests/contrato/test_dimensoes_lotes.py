"""``RepositorioDimensoesPsycopg`` divide comandos grandes para respeitar o limite do PostgreSQL."""

import pytest

import smdhc_etl.db.repositorios.dimensoes as modulo
from smdhc_etl.db.repositorios.dimensoes import _lotes

_LIMITE_PG = 65_535


def test_lotes_respeitam_o_teto_de_parametros(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo, "LIMITE_PARAMETROS_POR_COMANDO", 10)
    assert [list(p) for p in _lotes(list(range(7)), 3)] == [[0, 1, 2], [3, 4, 5], [6]]
    assert [list(p) for p in _lotes(list(range(3)), 50)] == [[0], [1], [2]]
    assert _lotes([], 3) == []


def test_teto_fica_abaixo_do_limite_do_protocolo() -> None:
    assert modulo.LIMITE_PARAMETROS_POR_COMANDO < _LIMITE_PG
