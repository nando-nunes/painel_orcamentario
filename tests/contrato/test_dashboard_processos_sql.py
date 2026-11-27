"""Testes do SQL compilado das consultas da tela Processo SEI (``db.repositorios.dashboard``).

Sem banco: cada ``consulta_*`` é compilada por ``db.sql.compilar`` e o texto é conferido. Cobre os
critérios do design (Testing Strategy, "SQL" e "SQL do catálogo"): só views de ``api_smdhc``, nada
de ``dw_smdhc``, ``IN`` e ``LIMIT`` com parâmetros, função de janela nas consultas de seção e as
25 colunas exatas do catálogo.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.sql import Select

from smdhc_etl.db.repositorios.dashboard import (
    COLUNAS_CATALOGO_EMPENHO,
    consulta_compromissos_processo,
    consulta_contratos_processo,
    consulta_empenhos_catalogo,
    consulta_liquidacoes_processo,
    consulta_reservas_processo,
)
from smdhc_etl.db.sql import compilar

_CODIGOS = ("6074202300004302", "6074.2023/0000430-2")

# Cada consulta com a view que ela lê, se filtra por IN, se tem LIMIT e se tem função de janela.
_CONSULTAS: dict[str, tuple[Callable[[], Select[Any]], str, bool, bool]] = {
    "catalogo": (consulta_empenhos_catalogo, "vw_empenho_atual", False, False),
    "reservas": (lambda: consulta_reservas_processo(_CODIGOS), "vw_reserva_atual", False, False),
    "contratos": (
        lambda: consulta_contratos_processo(_CODIGOS, 50),
        "vw_contrato_atual",
        True,
        True,
    ),
    "liquidacoes": (
        lambda: consulta_liquidacoes_processo(_CODIGOS, ano_empenho=2026, limite=200),
        "vw_liquidacao",
        True,
        True,
    ),
    "compromissos": (
        lambda: consulta_compromissos_processo(_CODIGOS, ano_empenho=2026, limite=200),
        "vw_compromisso_pagar_atual",
        True,
        True,
    ),
}

_NOMES = list(_CONSULTAS)
_SECOES = ["contratos", "liquidacoes", "compromissos"]

# Colunas do catálogo escritas à mão, para o teste não repetir a constante que verifica.
_COLUNAS_ESPERADAS = (
    "ano_empenho",
    "cod_empenho",
    "data_emissao",
    "num_reserva",
    "cod_processo",
    "cod_origem_dado",
    "cod_orgao",
    "desc_orgao",
    "desc_unidade",
    "cod_projeto_atividade",
    "desc_projeto_atividade",
    "cod_elemento",
    "desc_elemento",
    "desc_politica",
    "is_emenda_parlamentar",
    "cnpj_credor",
    "credor_exibicao",
    "objeto",
    "val_total_empenhado",
    "val_anulado_empenho",
    "val_empenhado_liquido",
    "val_liquidado",
    "val_liquidado_restos",
    "val_pago_exercicio",
    "val_pago_restos",
)


def _sql(nome: str) -> tuple[str, Any]:
    return compilar(_CONSULTAS[nome][0]())


@pytest.mark.parametrize("nome", _NOMES)
def test_consulta_compila_e_le_so_a_view_esperada_de_api_smdhc(nome: str) -> None:
    sql, params = _sql(nome)
    view = _CONSULTAS[nome][1]
    assert sql.startswith("SELECT ")
    assert "dw_smdhc" not in sql
    assert set(re.findall(r"\b(\w+)\.vw_\w+", sql)) == {"api_smdhc"}
    assert set(re.findall(r"\bapi_smdhc\.(\w+)", sql)) == {view}
    assert f"FROM api_smdhc.{view}" in sql
    assert "JOIN" not in sql  # sem join entre views (design, decisão 4)
    for valor in params.values():  # valores só como parâmetro, nunca no texto
        assert repr(valor) not in sql


@pytest.mark.parametrize("nome", [n for n in _NOMES if n != "catalogo"])
def test_filtro_por_processo_usa_in_com_um_parametro_por_codigo(nome: str) -> None:
    sql, params = _sql(nome)
    coluna = "processo_empenho" if nome == "compromissos" else "cod_processo"
    achados = re.findall(rf"\.{coluna} IN \(((?:%\(\w+\)s(?:, )?)+)\)", sql)
    assert len(achados) == 1
    nomes = re.findall(r"%\((\w+)\)s", achados[0])
    assert len(nomes) == len(_CODIGOS)
    assert [params[n] for n in nomes] == list(_CODIGOS)


def test_ano_empenho_entra_como_parametro_nas_consultas_de_ano() -> None:
    for nome in ("liquidacoes", "compromissos"):
        sql, params = _sql(nome)
        assert re.search(r"\.ano_empenho = %\(\w+\)s", sql)
        assert 2026 in params.values()


@pytest.mark.parametrize(
    ("nome", "limite"), [("contratos", 50), ("liquidacoes", 200), ("compromissos", 200)]
)
def test_limit_das_consultas_de_secao_e_parametrizado(nome: str, limite: int) -> None:
    sql, params = _sql(nome)
    achados = re.findall(r"LIMIT %\((\w+)\)s", sql)
    assert len(achados) == 1
    assert params[achados[0]] == limite
    assert not re.search(r"LIMIT \d", sql)


@pytest.mark.parametrize("nome", ["catalogo", "reservas"])
def test_consultas_sem_teto_nao_tem_limit(nome: str) -> None:
    sql, _ = _sql(nome)
    assert "LIMIT" not in sql


def test_catalogo_nao_tem_filtro_nem_ordem() -> None:
    sql, params = _sql("catalogo")
    assert "WHERE" not in sql
    assert "ORDER BY" not in sql
    assert not params


@pytest.mark.parametrize("nome", _SECOES)
def test_consultas_de_secao_leem_o_total_por_funcao_de_janela(nome: str) -> None:
    sql, _ = _sql(nome)
    assert "count(*) OVER () AS total" in sql
    assert "GROUP BY" not in sql  # janela, não agregação: a página continua com uma linha por item


def test_janelas_extras_de_contratos_e_compromissos() -> None:
    sql_contratos, _ = _sql("contratos")
    assert re.search(r"sum\(.+\) FILTER \(WHERE .+\) OVER \(\) AS soma_valor", sql_contratos)
    assert re.search(r"count\(\*\) FILTER \(WHERE .+\) OVER \(\) AS qtd_suspeitos", sql_contratos)

    sql_compromissos, _ = _sql("compromissos")
    assert (
        "sum(api_smdhc.vw_compromisso_pagar_atual.val_em_aberto) OVER () AS soma_val_em_aberto"
        in sql_compromissos
    )


def test_liquidacoes_nao_soma_val_transacao() -> None:
    sql, _ = _sql("liquidacoes")
    assert "sum(" not in sql


def test_filtro_de_contratos_acima_do_teto_e_parametro() -> None:
    sql, params = _sql("contratos")
    assert "1E+10" not in sql
    assert any(str(v) in {"1E+10", "10000000000"} for v in params.values())


def test_catalogo_seleciona_exatamente_as_25_colunas_da_view_de_empenho() -> None:
    assert len(_COLUNAS_ESPERADAS) == 25
    assert COLUNAS_CATALOGO_EMPENHO == _COLUNAS_ESPERADAS

    stmt = consulta_empenhos_catalogo()
    assert [c.name for c in stmt.selected_columns] == list(_COLUNAS_ESPERADAS)

    sql, _ = compilar(stmt)
    selecionadas = sql.removeprefix("SELECT ").split(" \nFROM ")[0].split(", ")
    assert selecionadas == [f"api_smdhc.vw_empenho_atual.{c}" for c in _COLUNAS_ESPERADAS]


def test_catalogo_inclui_emenda_e_deixa_de_fora_as_colunas_sem_uso() -> None:
    sql, _ = _sql("catalogo")
    assert ".is_emenda_parlamentar" in sql
    for coluna in ("num_contrato", "val_a_liquidar", "val_a_pagar"):
        assert coluna not in sql
