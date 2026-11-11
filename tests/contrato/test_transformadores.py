"""Contrato de ``transformers.registro`` com o catálogo de endpoints e com ``Transformador``.

``TRANSFORMADORES`` tem uma classe para cada endpoint em escopo (28). Cada classe é um stub que
satisfaz o ``Protocol`` ``Transformador`` e declara o endpoint, as tabelas, os modelos de linha e as
dimensões que produz, tudo conferido contra ``ESPECIFICACOES`` (que já é conferida com o DDL).
"""

import inspect
from collections.abc import Callable
from typing import Any

import pytest

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES
from smdhc_etl.domain.modelos import ContextoTransformacao
from smdhc_etl.transformers.base import Transformador
from smdhc_etl.transformers.facts import MODELOS_FATO, MODELOS_PONTE
from smdhc_etl.transformers.registro import TRANSFORMADORES, TransformadorLiquidacoesSof

FORA_DO_ESCOPO_FASE1 = {
    Endpoint.PAINEL_EXECUCAO,
    Endpoint.PAINEL_CONTRATOS,
    Endpoint.CADASTRO_CONTRATOS,
}
_EM_ESCOPO = tuple(e for e, spec in ESPECIFICACOES.items() if spec.escopo_fase1)
_PREFIXOS_DE_LINHA = ("f_", "b_")


def _aceita(transformador: Transformador[Any]) -> Transformador[Any]:
    """Só compila (mypy) se o argumento satisfizer o ``Protocol`` ``Transformador``."""
    return transformador


def _classe(endpoint: Endpoint) -> Any:
    """A classe registrada, vista como ``Any`` para ler ``ENDPOINT``, ``TABELAS_SAIDA`` e outros."""
    return TRANSFORMADORES[endpoint]


def _construir(endpoint: Endpoint) -> Transformador[Any]:
    return _aceita(TRANSFORMADORES[endpoint]())


def _contexto(endpoint: Endpoint) -> ContextoTransformacao:
    return ContextoTransformacao(id_carga=1, endpoint=endpoint, competencia=None)


def test_transformadores_tem_os_28_endpoints_em_escopo_na_ordem_do_catalogo() -> None:
    assert len(TRANSFORMADORES) == 28
    assert set(TRANSFORMADORES) == set(Endpoint) - FORA_DO_ESCOPO_FASE1
    assert tuple(TRANSFORMADORES) == _EM_ESCOPO


def test_transformadores_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        TRANSFORMADORES[Endpoint.EMPRESAS] = TRANSFORMADORES[Endpoint.ORGAOS]  # type: ignore[index]


def test_classe_concreta_satisfaz_o_protocol_transformador() -> None:
    """Conformidade estática de uma classe concreta, sem passar pelo registro."""
    assert _aceita(TransformadorLiquidacoesSof())


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_endpoint_da_classe_e_a_chave_do_registro(endpoint: Endpoint) -> None:
    assert _classe(endpoint).ENDPOINT is endpoint


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_classe_satisfaz_estruturalmente_o_protocol_transformador(endpoint: Endpoint) -> None:
    transformador = _construir(endpoint)
    assert isinstance(transformador, _classe(endpoint))
    assinatura = inspect.signature(transformador.transformar)
    assert list(assinatura.parameters) == ["registros", "contexto"]


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_construtor_nao_recebe_argumentos(endpoint: Endpoint) -> None:
    """A empresa do escopo vem de ``contexto.cod_empresa_escopo``, não do construtor."""
    construtor: Callable[..., Any] = TRANSFORMADORES[endpoint]
    assert construtor() is not None
    with pytest.raises(TypeError):
        construtor("01")
    with pytest.raises(TypeError):
        construtor(cod_empresa_escopo="01")


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_tabelas_de_saida_sao_as_tabelas_destino_do_catalogo(endpoint: Endpoint) -> None:
    saida = _classe(endpoint).TABELAS_SAIDA
    destino = ESPECIFICACOES[endpoint].tabelas_destino
    assert len(set(destino)) == len(destino)
    assert saida == set(destino)


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_modelos_de_linha_sao_as_tabelas_de_fato_e_ponte_da_saida(endpoint: Endpoint) -> None:
    classe = _classe(endpoint)
    modelos = classe.MODELOS_LINHA
    assert len(set(modelos)) == len(modelos)
    assert set(modelos) <= {*MODELOS_FATO, *MODELOS_PONTE}
    assert {m.TABELA for m in modelos} <= classe.TABELAS_SAIDA
    de_linha = {t for t in classe.TABELAS_SAIDA if t.startswith(_PREFIXOS_DE_LINHA)}
    assert {m.TABELA for m in modelos} == de_linha


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_dimensoes_de_saida_incluem_as_tabelas_d_da_saida(endpoint: Endpoint) -> None:
    classe = _classe(endpoint)
    tabelas_d = {t for t in classe.TABELAS_SAIDA if t.startswith("d_")}
    produzidas = {DIMENSOES[d].tabela for d in classe.DIMENSOES_SAIDA}
    assert tabelas_d <= produzidas
    if not classe.MODELOS_LINHA:
        assert tabelas_d, "endpoint de catálogo sem linhas deve produzir membros de uma dimensão"


def test_toda_tabela_de_fato_ou_ponte_dos_endpoints_em_escopo_tem_transformador() -> None:
    esperadas = {
        t
        for endpoint in _EM_ESCOPO
        for t in ESPECIFICACOES[endpoint].tabelas_destino
        if t.startswith(_PREFIXOS_DE_LINHA)
    }
    produzidas = {
        modelo.TABELA for endpoint in _EM_ESCOPO for modelo in _classe(endpoint).MODELOS_LINHA
    }
    assert esperadas
    assert esperadas <= produzidas
    assert produzidas == esperadas


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_transformar_e_stub(endpoint: Endpoint) -> None:
    """Contrato de stub: ``transformar`` levanta ``NotImplementedError`` até a fase seguinte."""
    with pytest.raises(NotImplementedError):
        _construir(endpoint).transformar([], _contexto(endpoint))
