"""Property 9: nenhuma resposta da rota de emendas contém CPF.

Insere CPFs válidos nos cinco campos de texto das linhas brutas de ``vw_empenho_atual``
(``credor_exibicao``, ``objeto``, ``desc_projeto_atividade``, ``desc_orgao`` e ``desc_elemento``),
antes da máscara de ``construir_catalogo``, com ``is_emenda_parlamentar`` verdadeiro, com e sem
processo (``cod_processo`` de 16 dígitos, ``000000000000`` ou nulo). Pede
``GET /v1/dashboard/emendas/empenhos`` pelo HTTP, com ``ServicoDashboardPadrao`` sobre o repositório
falso, e confere no corpo serializado (``response.text``) que:

- nenhum dos CPFs inseridos aparece, nem contíguo (``52998224725``) nem pontuado
  (``529.982.247-25``);
- há 0 ocorrências de CPF_Valido: sequências de exatamente 11 dígitos (``(?<!\\d)\\d{11}(?!\\d)``)
  que passam em ``cpf_valido`` de ``utils/lgpd.py``, e CPF pontuado válido.

O CPF contíguo é procurado com borda de dígito (``(?<!\\d)`` e ``(?!\\d)``): ele só vaza se for um
número de 11 dígitos por si, e não um trecho de outro número do corpo (CNPJ de 14 dígitos e
``cod_processo`` de 16 dígitos).

O serviço e o cliente HTTP são criados uma vez por módulo. A cada exemplo, o teste troca as linhas
do repositório falso e avança o relógio do cache além do TTL, para o catálogo ser reconstruído com
as linhas do exemplo. Dois conferem que isso aconteceu: o repositório é consultado uma vez por
exemplo, e os empenhos da resposta são exatamente os do exemplo (sem isso, um catálogo antigo faria
o teste passar sem exercitar a máscara).

**Validates: Requirements 5.6, 6.12**
"""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

import pytest
from apoio.dashboard_emendas import (
    RepositorioProcessosFalso,
    cliente_de,
    como_repositorio_processos,
    cpfs_st,
    linha_emenda_st,
    linha_empenho,
    linhas_empenho_st,
    textos_com_cpf_st,
)
from fastapi.testclient import TestClient
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from psycopg import Connection

from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO
from smdhc_etl.utils.lgpd import cpf_valido

ROTA: Final = "/v1/dashboard/emendas/empenhos"
TTL_S: Final = 1800.0
CAMPOS_COM_CPF: Final = (
    "credor_exibicao",
    "objeto",
    "desc_projeto_atividade",
    "desc_orgao",
    "desc_elemento",
)
"""Campos de texto da linha bruta que a máscara de ``construir_catalogo`` cobre (requisito 5.6)."""

CPF_EXEMPLO: Final = "52998224725"
"""CPF com os dois dígitos verificadores corretos, para os exemplos fixos."""

_CPF_CONTIGUO: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_PONTUADO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_CPF_NO_TEXTO: Final = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11}")
_NAO_DIGITO: Final = re.compile(r"\D")


def _pontuar(cpf: str) -> str:
    """``12345678901`` vira ``123.456.789-01``."""
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


# --- Detector -----------------------------------------------------------------------------------


def _cpfs_inseridos(linhas: Iterable[Mapping[str, Any]]) -> set[str]:
    """CPFs (só dígitos) escritos nos cinco campos das linhas brutas.

    Os textos gerados só têm letras ao redor do CPF, então o que casa aqui é o CPF inserido.
    """
    achados: set[str] = set()
    for linha in linhas:
        for campo in CAMPOS_COM_CPF:
            texto = linha[campo]
            if texto is not None:
                achados.update(_NAO_DIGITO.sub("", m) for m in _CPF_NO_TEXTO.findall(texto))
    return achados


def _vazamentos(corpo: str, inseridos: Iterable[str]) -> list[str]:
    """Descreve cada CPF que aparece em ``corpo``; lista vazia quando não há nenhum.

    - O CPF inserido, contíguo (com borda de dígito) ou pontuado.
    - Todo CPF_Valido: 11 dígitos exatos que passam em ``cpf_valido``, ou CPF pontuado válido.
    """
    achados: list[str] = []
    for cpf in sorted(inseridos):
        if re.search(rf"(?<!\d){cpf}(?!\d)", corpo):
            achados.append(f"CPF inserido contíguo: {cpf}")
        if _pontuar(cpf) in corpo:
            achados.append(f"CPF inserido pontuado: {_pontuar(cpf)}")
    achados.extend(
        f"CPF_Valido contíguo: {m}" for m in _CPF_CONTIGUO.findall(corpo) if cpf_valido(m)
    )
    achados.extend(
        f"CPF_Valido pontuado: {m}" for m in _CPF_PONTUADO.findall(corpo) if cpf_valido(m)
    )
    return achados


# --- Estratégias --------------------------------------------------------------------------------


@st.composite
def _linha_com_cpf_st(draw: st.DrawFn) -> dict[str, Any]:
    """Linha de emenda (``is_emenda_parlamentar`` verdadeiro) com CPF em ao menos um dos 5 campos.

    ``cod_processo`` sai de ``linha_empenho_st``: processo de 16 dígitos, ``000000000000`` ou nulo,
    metade com processo e metade sem. Cada campo escolhido recebe um texto com um CPF válido, com
    ou sem pontuação, no começo, no meio ou no fim; os demais campos ficam como o apoio os gera.
    """
    linha = draw(linha_emenda_st(emenda=st.just(True)))
    campos = draw(st.lists(st.sampled_from(CAMPOS_COM_CPF), min_size=1, unique=True))
    for campo in campos:
        linha[campo] = draw(textos_com_cpf_st(draw(cpfs_st)))
    return linha


_linhas_st: st.SearchStrategy[list[dict[str, Any]]] = linhas_empenho_st(
    _linha_com_cpf_st(), min_size=1, max_size=6
)
"""Uma a seis linhas de emenda com CPF, ``cod_empenho`` único (1, 2, 3, ...)."""

_LINHAS_EXEMPLO: Final = [
    linha_empenho(
        cod_empenho=1,
        is_emenda_parlamentar=True,
        credor_exibicao=f"MARIA DA SILVA {CPF_EXEMPLO}",
        objeto=f"Pagamento a {_pontuar(CPF_EXEMPLO)} referente à emenda",
        desc_projeto_atividade=f"{CPF_EXEMPLO} - Projeto",
        desc_orgao=f"Secretaria {_pontuar(CPF_EXEMPLO)}",
        desc_elemento=f"Elemento, {CPF_EXEMPLO}",
    ),
    linha_empenho(
        cod_empenho=2,
        is_emenda_parlamentar=True,
        cod_processo=SEM_PROCESSO,
        credor_exibicao=_pontuar(CPF_EXEMPLO),
        objeto=f"{CPF_EXEMPLO}",
        desc_projeto_atividade=f"Projeto {CPF_EXEMPLO} Emenda",
        desc_orgao=f"{_pontuar(CPF_EXEMPLO)} Secretaria",
        desc_elemento=f"{CPF_EXEMPLO} Serviços",
    ),
    linha_empenho(
        cod_empenho=3,
        is_emenda_parlamentar=True,
        cod_processo=None,
        credor_exibicao=f"JOSE DA SILVA, {CPF_EXEMPLO}",
        objeto=f"Objeto {_pontuar(CPF_EXEMPLO)}",
        desc_projeto_atividade=f"Atividade {_pontuar(CPF_EXEMPLO)}",
        desc_orgao=f"Secretaria / {CPF_EXEMPLO}",
        desc_elemento=f"Serviços - {_pontuar(CPF_EXEMPLO)}",
    ),
]


# --- Serviço e cliente do módulo ----------------------------------------------------------------


class _RelogioFalso:
    """Relógio monotônico do cache: só avança quando o teste manda."""

    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que a rota de emendas não usa; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"emendas não deveria chamar RepositorioDashboard.{nome}")


@dataclass(frozen=True)
class Ambiente:
    cliente: TestClient
    repositorio: RepositorioProcessosFalso
    relogio: _RelogioFalso

    def pedir(self, linhas: Sequence[dict[str, Any]]) -> Any:
        """``GET`` da rota depois de trocar as linhas do repositório e vencer o TTL do cache.

        Confere que o catálogo foi reconstruído com as ``linhas`` (uma consulta a mais ao
        repositório) e que a resposta traz exatamente os empenhos delas.
        """
        self.repositorio.empenhos = list(linhas)
        self.relogio.avancar(TTL_S + 1.0)
        cargas = self.repositorio.chamadas_catalogo
        resposta = self.cliente.get(ROTA)
        assert resposta.status_code == 200, resposta.text
        assert self.repositorio.chamadas_catalogo == cargas + 1
        corpo = resposta.json()
        assert corpo["total"] == len(linhas)
        assert {(i["ano_empenho"], i["cod_empenho"]) for i in corpo["itens"]} == {
            (linha["ano_empenho"], linha["cod_empenho"]) for linha in linhas
        }
        return resposta


@pytest.fixture(scope="module")
def ambiente() -> Iterator[Ambiente]:
    """Aplicação, serviço real e repositório falso, criados uma vez para todos os exemplos.

    Isola as variáveis ``SMDHC_*`` do ambiente e proíbe conexão de rede durante o módulo, como a
    fixture ``_sem_rede`` dos outros testes de rota (que é por teste e não serve a um módulo).
    """

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    with pytest.MonkeyPatch.context() as mp:
        for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
            mp.delenv(nome)
        mp.setattr(socket.socket, "connect", _proibido)
        mp.setattr(Connection, "connect", _proibido)

        repositorio = RepositorioProcessosFalso()
        relogio = _RelogioFalso()
        servico = ServicoDashboardPadrao(
            _RepositorioDashboardVazio(),
            como_repositorio_processos(repositorio),
            ttl_cache_s=TTL_S,
            relogio=relogio,
            relogio_data=lambda: date(2026, 11, 25),
        )
        with cliente_de(servico) as cliente:
            yield Ambiente(cliente=cliente, repositorio=repositorio, relogio=relogio)


# --- Testes -------------------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@example(linhas=_LINHAS_EXEMPLO)
@given(linhas=_linhas_st)
def test_property_9_resposta_da_rota_nao_contem_cpf(
    ambiente: Ambiente, linhas: list[dict[str, Any]]
) -> None:
    """Property 9: o corpo da resposta não tem o CPF inserido nem nenhum CPF_Valido.

    **Validates: Requirements 5.6, 6.12**
    """
    inseridos = _cpfs_inseridos(linhas)
    assert inseridos, "o exemplo gerado não tem CPF; a propriedade seria vazia"
    assert all(cpf_valido(cpf) for cpf in inseridos)
    sem_processo = [linha for linha in linhas if linha["cod_processo"] in (None, SEM_PROCESSO)]
    for campo in CAMPOS_COM_CPF:
        if any(_CPF_NO_TEXTO.search(linha[campo] or "") for linha in linhas):
            event(f"campo_com_cpf={campo}")
    event("com_linha_sem_processo" if sem_processo else "so_com_processo")
    if len(sem_processo) < len(linhas):
        event("com_linha_com_processo")

    resposta = ambiente.pedir(linhas)

    assert _vazamentos(resposta.text, inseridos) == []


def test_detector_de_cpf_acusa_corpo_sem_mascara() -> None:
    """Controle do detector: sem máscara ele acusa os CPFs; com a máscara não acusa nada.

    Sem este controle, a lista vazia da propriedade valeria para um detector que nunca acha nada.
    """
    pontuado = _pontuar(CPF_EXEMPLO)
    sem_mascara = f'{{"objeto": "Pagamento a {CPF_EXEMPLO}", "desc_orgao": "Sec {pontuado}"}}'
    assert _vazamentos(sem_mascara, {CPF_EXEMPLO}) == [
        f"CPF inserido contíguo: {CPF_EXEMPLO}",
        f"CPF inserido pontuado: {pontuado}",
        f"CPF_Valido contíguo: {CPF_EXEMPLO}",
        f"CPF_Valido pontuado: {pontuado}",
    ]
    # CPF válido que ninguém inseriu também é acusado, mas número de 14 e de 16 dígitos não é.
    assert _vazamentos(f'"x {CPF_EXEMPLO}"', set()) == [f"CPF_Valido contíguo: {CPF_EXEMPLO}"]
    assert _vazamentos(f'"cnpj 1{CPF_EXEMPLO}00 e 6{CPF_EXEMPLO}00000"', {CPF_EXEMPLO}) == []
    mascarado = '{"objeto": "Pagamento a [CPF protegido]", "credor_exibicao": "Pessoa Fisica"}'
    assert _vazamentos(mascarado, {CPF_EXEMPLO}) == []
