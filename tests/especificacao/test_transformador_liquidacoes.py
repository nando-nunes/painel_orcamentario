"""Especificação da regra de ``sk_empenho`` das liquidações e dos compromissos (Ajuste 2).

Os casos descrevem o comportamento futuro dos transformadores de ``PAINEL_LIQUIDACOES``,
``liquidacoes`` e ``compromissosPagar``, sem rede nem banco. Enquanto ``transformar`` for um stub,
cada caso termina em ``NotImplementedError`` (xfail estrito) e, quando a implementação existir, o
xfail passa a falhar e obriga a retirar a marca.

Regra, para ano e código do empenho:

1. Ambos válidos: ``sk_empenho = chave_empenho(ano, empresa, codigo)`` e o empenho entra em
   ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano do empenho.
2. Algum ausente (``None`` ou ``""``): ``sk_empenho = None`` (gravado -1), sem rejeitar a linha.
3. Algum presente e inválido (não inteiro, código ``<= 0``, ano fora de 2000 a 2100): a linha é
   rejeitada com ``CHAVE_NATURAL_INVALIDA``, nunca vai para -1.
4. ``ano_empenho`` e ``cod_empenho_origem`` guardam os valores da fonte.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import pytest

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import Dimensao, MembroDimensao
from smdhc_etl.domain.enums import CategoriaErro
from smdhc_etl.domain.modelos import ContextoTransformacao, RegistroRejeitado
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.transformers.base import ResultadoTransformacao, Transformador
from smdhc_etl.transformers.dimensions import (
    chave_compromisso_pagar,
    chave_empenho,
    chave_empresa,
)
from smdhc_etl.transformers.facts import FCompromissoPagarSnapshot, FLiquidacao
from smdhc_etl.transformers.registro import TRANSFORMADORES

_STUB = pytest.mark.xfail(
    raises=NotImplementedError, strict=True, reason="transformar ainda é stub"
)

_FIXTURE_LIQUIDACOES: Final = Path(__file__).parents[1] / "fixtures" / "painel" / "liquidacoes.json"


def _registros_do_painel() -> list[dict[str, ValorJson]]:
    """Lê a fixture como o extrator lê o arquivo: números fracionários viram ``Decimal``."""
    conteudo: list[dict[str, ValorJson]] = json.loads(
        _FIXTURE_LIQUIDACOES.read_text(encoding="utf-8"), parse_float=Decimal
    )
    return conteudo


_BASE_PAINEL: Final = _registros_do_painel()[0]

# A competência do contexto (2026) é diferente do ano do empenho dos casos (2024).
_CONTEXTO_PAINEL: Final = ContextoTransformacao(
    id_carga=1,
    endpoint=Endpoint.PAINEL_LIQUIDACOES,
    competencia=Competencia(ano=2026, mes=1),
    data_extracao=date(2026, 1, 31),
    cod_empresa_escopo="01",
)

_PARAMETROS_LIQUIDACOES: Final = {"anoEmpenho": "2024", "codEmpenho": "1234", "codEmpresa": "01"}


def _transformador(endpoint: Endpoint) -> Transformador[Any]:
    return TRANSFORMADORES[endpoint]()


def _registro_painel(**alteracoes: ValorJson) -> dict[str, ValorJson]:
    return {**_BASE_PAINEL, **alteracoes}


def _transformar_painel(registros: list[dict[str, ValorJson]]) -> ResultadoTransformacao[Any]:
    return _transformador(Endpoint.PAINEL_LIQUIDACOES).transformar(registros, _CONTEXTO_PAINEL)


def _itens_liquidacoes() -> list[dict[str, ValorJson]]:
    """Itens de ``/liquidacoes``: só trazem a liquidação, nunca o empenho."""
    return [
        {
            "codLiquidacao": 11,
            "anoLiquidacao": 2024,
            "datMovimento": "15/03/2024",
            "valTransacao": Decimal("1500.75"),
        },
        {
            "codLiquidacao": 12,
            "anoLiquidacao": 2025,
            "datMovimento": "20/01/2025",
            "valTransacao": Decimal("200.00"),
        },
    ]


def _transformar_liquidacoes(
    itens: list[dict[str, ValorJson]], parametros: dict[str, str]
) -> ResultadoTransformacao[Any]:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.LIQUIDACOES,
        competencia=None,
        parametros=parametros,
        cod_empresa_escopo="01",
    )
    return _transformador(Endpoint.LIQUIDACOES).transformar(itens, contexto)


def _compromisso(**alteracoes: ValorJson) -> dict[str, ValorJson]:
    """Item de ``compromissosPagar``: o empenho vem do próprio item."""
    item: dict[str, ValorJson] = {
        "anoEmpenho": 2024,
        "numeroEmpenho": 1234,
        "codigoEmpresa": 1,
        "numeroDocumento": 567,
        "valorDocumento": "1000,00",
        "valorCancelado": "0,00",
        "valorPago": "400,00",
    }
    return {**item, **alteracoes}


def _transformar_compromissos(itens: list[dict[str, ValorJson]]) -> ResultadoTransformacao[Any]:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.COMPROMISSOS_PAGAR,
        competencia=None,
        cod_empresa_escopo="01",
    )
    return _transformador(Endpoint.COMPROMISSOS_PAGAR).transformar(itens, contexto)


def _membros(resultado: ResultadoTransformacao[Any], dimensao: Dimensao) -> list[MembroDimensao]:
    return [m for m in resultado.membros if m.chave.dimensao is dimensao]


def _afirmar_rejeitados(
    resultado: ResultadoTransformacao[Any],
    originais: list[dict[str, ValorJson]],
    tabela_destino: str,
) -> None:
    """Todos os registros rejeitados por chave inválida: sem linha, sem membro e sem -1."""
    assert resultado.linhas == []
    assert resultado.membros == []
    assert len(resultado.rejeitados) == len(originais)
    for rejeitado, original in zip(resultado.rejeitados, originais, strict=True):
        assert isinstance(rejeitado, RegistroRejeitado)
        assert rejeitado.tabela_destino == tabela_destino
        assert rejeitado.categoria_erro is CategoriaErro.CHAVE_NATURAL_INVALIDA
        assert rejeitado.dados_rejeitados == original


# ---------------------------------------------------------------------------
# PAINEL_LIQUIDACOES
# ---------------------------------------------------------------------------


@_STUB
def test_painel_liquidacao_de_2024_infere_o_empenho_com_a_empresa_de_2024() -> None:
    codigo = 900001
    resultado = _transformar_painel([_registro_painel(ANO_EPH=2024, COD_EPH=codigo)])
    esperada = chave_empenho(2024, "01", codigo)

    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert isinstance(linha, FLiquidacao)
    assert linha.sk_empenho == esperada
    assert (linha.ano_empenho, linha.cod_empenho_origem) == (2024, codigo)

    empenhos = _membros(resultado, Dimensao.EMPENHO)
    assert empenhos
    assert all(m.inferido and m.atributos == {} for m in empenhos)
    assert {m.chave for m in empenhos} == {esperada}
    # A empresa aninhada é a de 2024 (ano do empenho), não a de 2026 (competência do contexto).
    assert esperada.valores == (2024, chave_empresa(2024, "01"), codigo)
    assert chave_empresa(2026, "01") not in esperada.valores


@_STUB
@pytest.mark.parametrize(
    ("ano", "codigo"),
    [(2024, None), (2024, ""), (None, 900001), ("", 900001)],
    ids=["COD_EPH=None", "COD_EPH=''", "ANO_EPH=None", "ANO_EPH=''"],
)
def test_painel_ano_ou_codigo_ausente_gera_sk_empenho_none_sem_rejeitar(
    ano: ValorJson, codigo: ValorJson
) -> None:
    resultado = _transformar_painel([_registro_painel(ANO_EPH=ano, COD_EPH=codigo)])

    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert isinstance(linha, FLiquidacao)
    assert linha.sk_empenho is None
    # O valor presente da fonte é guardado; o ausente fica None.
    assert linha.ano_empenho == (ano if isinstance(ano, int) else None)
    assert linha.cod_empenho_origem == (codigo if isinstance(codigo, int) else None)
    assert _membros(resultado, Dimensao.EMPENHO) == []


@_STUB
@pytest.mark.parametrize(
    ("ano", "codigo"),
    [
        (2024, 0),
        (2024, -7),
        (2024, "ABC"),
        (2024, Decimal("12.5")),
        (1999, 900001),
        (2101, 900001),
        (None, 0),
    ],
    ids=[
        "COD_EPH=0",
        "COD_EPH<0",
        "COD_EPH=texto",
        "COD_EPH=fracionario",
        "ANO_EPH=1999",
        "ANO_EPH=2101",
        "ANO_EPH=None+COD_EPH=0",
    ],
)
def test_painel_valor_presente_e_invalido_rejeita_a_linha_em_vez_de_usar_menos_um(
    ano: ValorJson, codigo: ValorJson
) -> None:
    registro = _registro_painel(ANO_EPH=ano, COD_EPH=codigo)

    _afirmar_rejeitados(_transformar_painel([registro]), [registro], "f_liquidacao")


@_STUB
def test_painel_registro_invalido_nao_impede_os_demais_da_pagina() -> None:
    validos = _registro_painel(ANO_EPH=2024, COD_EPH=900001)
    invalido = _registro_painel(ANO_EPH=2024, COD_EPH=0)
    sem_codigo = _registro_painel(ANO_EPH=2024, COD_EPH=None)

    resultado = _transformar_painel([validos, invalido, sem_codigo])

    assert [linha.sk_empenho for linha in resultado.linhas] == [
        chave_empenho(2024, "01", 900001),
        None,
    ]
    assert [r.dados_rejeitados for r in resultado.rejeitados] == [invalido]


# ---------------------------------------------------------------------------
# liquidacoes (API-SOF): a chave do empenho vem de contexto.parametros
# ---------------------------------------------------------------------------


@_STUB
def test_liquidacoes_usa_os_parametros_para_a_chave_do_empenho() -> None:
    itens = _itens_liquidacoes()
    resultado = _transformar_liquidacoes(itens, dict(_PARAMETROS_LIQUIDACOES))
    esperada = chave_empenho(2024, "01", 1234)

    assert resultado.rejeitados == []
    assert [linha.cod_liquidacao for linha in resultado.linhas] == [11, 12]
    assert [linha.ano_liquidacao for linha in resultado.linhas] == [2024, 2025]
    assert [linha.data_movimento for linha in resultado.linhas] == [
        date(2024, 3, 15),
        date(2025, 1, 20),
    ]
    assert [linha.val_transacao for linha in resultado.linhas] == [
        Decimal("1500.75"),
        Decimal("200.00"),
    ]
    for linha in resultado.linhas:
        assert linha.sk_empenho == esperada
        assert (linha.ano_empenho, linha.cod_empenho_origem) == (2024, 1234)
    empenhos = _membros(resultado, Dimensao.EMPENHO)
    assert empenhos
    assert all(m.inferido for m in empenhos)
    assert {m.chave for m in empenhos} == {esperada}


@_STUB
@pytest.mark.parametrize(
    ("parametros", "ano", "codigo"),
    [
        ({"codEmpenho": "1234", "codEmpresa": "01"}, None, 1234),
        ({"anoEmpenho": "2024", "codEmpresa": "01"}, 2024, None),
        ({"anoEmpenho": "2024", "codEmpenho": "", "codEmpresa": "01"}, 2024, None),
        ({"codEmpresa": "01"}, None, None),
    ],
    ids=["sem anoEmpenho", "sem codEmpenho", "codEmpenho=''", "sem os dois"],
)
def test_liquidacoes_parametro_ausente_gera_sk_empenho_none_sem_rejeitar(
    parametros: dict[str, str], ano: int | None, codigo: int | None
) -> None:
    itens = _itens_liquidacoes()

    resultado = _transformar_liquidacoes(itens, parametros)

    assert resultado.rejeitados == []
    assert len(resultado.linhas) == len(itens)
    for linha in resultado.linhas:
        assert linha.sk_empenho is None
        assert (linha.ano_empenho, linha.cod_empenho_origem) == (ano, codigo)
    assert _membros(resultado, Dimensao.EMPENHO) == []


@_STUB
@pytest.mark.parametrize(
    "alteracao",
    [
        {"codEmpenho": "0"},
        {"codEmpenho": "-3"},
        {"codEmpenho": "abc"},
        {"anoEmpenho": "1999"},
        {"anoEmpenho": "2101"},
        {"anoEmpenho": "20x4"},
        {"anoEmpenho": "", "codEmpenho": "0"},
    ],
    ids=str,
)
def test_liquidacoes_parametro_presente_e_invalido_rejeita_todos_os_itens(
    alteracao: dict[str, str],
) -> None:
    itens = _itens_liquidacoes()

    resultado = _transformar_liquidacoes(itens, {**_PARAMETROS_LIQUIDACOES, **alteracao})

    _afirmar_rejeitados(resultado, itens, "f_liquidacao")


# ---------------------------------------------------------------------------
# compromissosPagar: o empenho vem de numeroEmpenho e anoEmpenho do próprio item
#
# O caso de ausência não é coberto aqui: chave_compromisso_pagar exige o ano e o número do
# empenho, e a regra 2 de TransformadorCompromissosPagarSof não diz como identificar o compromisso
# sem eles.
# ---------------------------------------------------------------------------


@_STUB
def test_compromissos_pagar_liga_o_compromisso_ao_empenho_inferido() -> None:
    resultado = _transformar_compromissos([_compromisso()])
    esperada = chave_empenho(2024, "01", 1234)

    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert isinstance(linha, FCompromissoPagarSnapshot)
    assert linha.sk_compromisso == chave_compromisso_pagar(2024, "01", 1234, numero_documento=567)
    [compromisso] = _membros(resultado, Dimensao.COMPROMISSO_PAGAR)
    assert compromisso.chave == linha.sk_compromisso
    assert compromisso.atributos["sk_empenho"] == esperada
    empenhos = _membros(resultado, Dimensao.EMPENHO)
    assert empenhos
    assert all(m.inferido for m in empenhos)
    assert {m.chave for m in empenhos} == {esperada}


@_STUB
@pytest.mark.parametrize(
    "alteracao",
    [{"numeroEmpenho": 0}, {"numeroEmpenho": -1}, {"anoEmpenho": 1999}, {"anoEmpenho": 2101}],
    ids=str,
)
def test_compromissos_pagar_com_empenho_invalido_e_rejeitado(alteracao: dict[str, int]) -> None:
    item = _compromisso(**alteracao)

    _afirmar_rejeitados(_transformar_compromissos([item]), [item], "f_compromisso_pagar_snapshot")
