"""Teste do SQL compilado de ``consulta_contratos_por_cnpj`` (tela Fornecedores).

Sem banco: a consulta é compilada por ``db.sql.compilar`` e o texto é conferido. Cobre os
critérios 10.1, 10.14, 11.4 e 12.15: lê só ``api_smdhc.vw_contrato_atual``, sem junção e sem
``dw_smdhc``, leva ``cnpj`` e ``limite`` como parâmetros e não seleciona ``cnpjs_credores`` nem
``credores_pessoa_juridica``.

``cnpjs_credores`` aparece no ``WHERE`` (``cnpj = ANY(string_to_array(cnpjs_credores, '; '))``), por
isso a ausência na lista de colunas é conferida pelas colunas selecionadas e pelo trecho do
``SELECT``, e não pela ausência textual no SQL inteiro.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from smdhc_etl.db.repositorios.dashboard import consulta_contratos_por_cnpj
from smdhc_etl.db.sql import compilar

_VIEW = "vw_contrato_atual"
_COLUNAS_PROIBIDAS = ("cnpjs_credores", "credores_pessoa_juridica")

# O terceiro CNPJ traz aspas, ``%`` e comentário de SQL: precisa ir como parâmetro, nunca no texto.
_CNPJS = ("12345678000195", "00000000999962", "1' OR '1'='1' -- %s")


def _sql(cnpj: str = "12345678000195", limite: int = 100) -> tuple[str, Any]:
    return compilar(consulta_contratos_por_cnpj(cnpj, limite=limite))


@pytest.mark.parametrize("cnpj", _CNPJS)
def test_le_so_a_view_de_contrato_de_api_smdhc_sem_juncao(cnpj: str) -> None:
    sql, _ = _sql(cnpj)
    assert sql.startswith("SELECT ")
    assert "dw_smdhc" not in sql
    assert set(re.findall(r"\b(\w+)\.vw_\w+", sql)) == {"api_smdhc"}
    assert set(re.findall(r"\bapi_smdhc\.(\w+)", sql)) == {_VIEW}
    assert f"FROM api_smdhc.{_VIEW}" in sql
    assert "JOIN" not in sql  # sem junção com outra view (requisito 10.1)


@pytest.mark.parametrize("cnpj", _CNPJS)
def test_cnpj_entra_como_parametro_na_comparacao_por_elemento(cnpj: str) -> None:
    sql, params = _sql(cnpj)
    achados = re.findall(
        rf"WHERE %\((\w+)\)s = ANY \(string_to_array\(api_smdhc\.{_VIEW}\.cnpjs_credores, "
        r"%\((\w+)\)s\)\)",
        sql,
    )
    assert len(achados) == 1
    nome_cnpj, nome_separador = achados[0]
    assert params[nome_cnpj] == cnpj
    assert params[nome_separador] == "; "
    assert cnpj not in sql  # o valor nunca é concatenado no texto
    assert "LIKE" not in sql.upper()  # comparação do CNPJ inteiro, não por substring


@pytest.mark.parametrize("limite", [1, 100])
def test_limit_e_parametro(limite: int) -> None:
    sql, params = _sql(limite=limite)
    achados = re.findall(r"LIMIT %\((\w+)\)s", sql)
    assert len(achados) == 1
    assert params[achados[0]] == limite
    assert not re.search(r"LIMIT \d", sql)


def test_nao_seleciona_cnpjs_credores_nem_credores_pessoa_juridica() -> None:
    stmt = consulta_contratos_por_cnpj("12345678000195", limite=100)
    nomes = [c.name for c in stmt.selected_columns]
    for coluna in _COLUNAS_PROIBIDAS:
        assert coluna not in nomes

    sql, _ = compilar(stmt)
    lista_de_colunas, resto = sql.split(" \nFROM ", maxsplit=1)
    where = resto.split(" ORDER BY ")[0]
    for coluna in _COLUNAS_PROIBIDAS:
        assert coluna not in lista_de_colunas
    assert "credores_pessoa_juridica" not in sql
    # ``cnpjs_credores`` só existe no filtro: uma única ocorrência, dentro do WHERE
    assert sql.count("cnpjs_credores") == 1
    assert "cnpjs_credores" in where
