"""LGPD da rota ``GET /v1/dashboard/emendas/empenhos``, pela resposta HTTP, sem banco.

As linhas brutas de ``vw_empenho_atual`` saem do ``RepositorioProcessosFalso``, passam pelo
``ServicoDashboardPadrao`` (que monta o catálogo com ``construir_catalogo``, a mesma função de
``catalogo_de``, onde roda a máscara de CPF) e chegam ao teste só pelo JSON da rota. Todas as linhas
têm ``is_emenda_parlamentar`` verdadeiro, e cada caso roda com o ``cod_processo`` de um processo
real (``linhas_por_processo``), com a Sentinela ``000000000000`` e com ``cod_processo`` nulo (os
dois últimos vão para ``linhas_sem_processo``). ``_pedir`` confere, com ``catalogo_de``, em qual dos
dois conjuntos cada caso cai, para que o teste de ``linhas_sem_processo`` não passe por acaso.

Cobre o requisito 5.6 (textos já mascarados), o 5.7 (``cnpj_credor`` só com 14 dígitos) e o 6.9:

- nome de MEI com CPF no fim chega em ``credor_exibicao`` sem os 11 dígitos;
- ``cnpj_credor`` com 11 e com 15 dígitos, vazio e nulo chega ``null``, e com 14 dígitos é mantido;
- CPF válido, contíguo e pontuado, em ``objeto``, ``desc_projeto_atividade``, ``desc_orgao`` e
  ``desc_elemento`` chega como ``CPF_PROTEGIDO``, e o corpo serializado inteiro não tem o CPF em
  nenhuma das duas formas (nem outro CPF válido).

Os valores esperados estão escritos à mão. A propriedade de ausência de CPF para textos gerados é
da tarefa 4.4 (``test_dashboard_emendas_propriedades_lgpd.py``).
"""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any, Final

import pytest
from apoio.dashboard_emendas import (
    RepositorioProcessosFalso,
    catalogo_de,
    cliente_de,
    como_repositorio_processos,
    linha_empenho,
)
from apoio.dashboard_fornecedores import CNPJ_PADRAO, COD_PROCESSO, CPF_VALIDO, formatar_cpf
from fastapi.testclient import TestClient
from psycopg import Connection

from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO
from smdhc_etl.utils.lgpd import CPF_PROTEGIDO, cpf_valido

ROTA: Final = "/v1/dashboard/emendas/empenhos"

_ONZE_DIGITOS: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_PONTUADO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_CPF_NO_TEXTO: Final = re.compile(r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}")

PROCESSOS: Final = [
    pytest.param(COD_PROCESSO, id="com_processo"),
    pytest.param(SEM_PROCESSO, id="sentinela_sem_processo"),
    pytest.param(None, id="cod_processo_nulo"),
]
"""``cod_processo`` bruto de cada caso: o primeiro cai em ``linhas_por_processo``, os outros dois
(Sentinela e nulo) em ``linhas_sem_processo``."""

NOMES_DE_MEI: Final = [
    pytest.param(f"JOSE DA SILVA {CPF_VALIDO}", id="cpf_contiguo"),
    pytest.param(f"JOSE DA SILVA {formatar_cpf(CPF_VALIDO)}", id="cpf_pontuado"),
    pytest.param("JOSE DA SILVA 12345678901", id="cpf_sem_digito_verificador_valido"),
    pytest.param(f"JOSE DA SILVA - {CPF_VALIDO}", id="cpf_depois_de_hifen"),
]

CNPJS_CREDOR: Final = [
    pytest.param(CPF_VALIDO, None, id="11_digitos"),
    pytest.param("123456789012345", None, id="15_digitos"),
    pytest.param("", None, id="vazio"),
    pytest.param(None, None, id="nulo"),
    pytest.param(CNPJ_PADRAO, CNPJ_PADRAO, id="14_digitos_e_mantido"),
]
"""``cnpj_credor`` bruto e o que a rota devolve."""

TEXTOS_COM_CPF: Final = {
    "objeto": "Reembolso ao titular {cpf} de despesa",
    "desc_projeto_atividade": "Emenda do titular {cpf}",
    "desc_orgao": "Secretaria {cpf}",
    "desc_elemento": "Serviços de {cpf}",
}
"""Texto bruto de cada campo livre, com ``{cpf}`` no lugar do CPF. Os textos são diferentes entre
si, para que um campo trocado por outro não passe despercebido."""

FORMAS_DO_CPF: Final = [
    pytest.param(CPF_VALIDO, id="contiguo"),
    pytest.param(formatar_cpf(CPF_VALIDO), id="pontuado"),
]


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


# --- Apoio local -----------------------------------------------------------------------------


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que a rota de emendas não usa; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"a rota de emendas não deveria chamar {nome}")


@contextmanager
def _cliente(linhas: Sequence[dict[str, Any]]) -> Iterator[TestClient]:
    """Cliente sobre o serviço real, com ``linhas`` como o conteúdo de ``vw_empenho_atual``."""
    processos = RepositorioProcessosFalso(empenhos=list(linhas))
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(), como_repositorio_processos(processos), ttl_cache_s=1800.0
    )
    with cliente_de(servico) as cliente:
        yield cliente


def _linha(cod_empenho: int, processo: str | None, **extras: Any) -> dict[str, Any]:
    """Linha bruta de empenho de emenda (``is_emenda_parlamentar`` verdadeiro)."""
    return linha_empenho(
        cod_empenho=cod_empenho,
        cod_processo=processo,
        is_emenda_parlamentar=True,
        **extras,
    )


def _pedir(linhas: Sequence[dict[str, Any]]) -> tuple[dict[int, dict[str, Any]], str]:
    """Pede a rota sem filtros e devolve os itens por ``cod_empenho`` e o corpo serializado.

    Antes, confere com ``catalogo_de`` que as linhas sem processo (Sentinela ou nulo) caem em
    ``linhas_sem_processo`` e as demais em ``linhas_por_processo``. Depois, que a resposta traz
    todas as linhas, o que garante que as asserções sobre o corpo não valem no vazio.
    """
    sem_processo = sum(1 for linha in linhas if linha["cod_processo"] != COD_PROCESSO)
    catalogo = catalogo_de(linhas)
    assert len(catalogo.linhas_sem_processo) == sem_processo
    assert catalogo.total_empenhos == len(linhas) - sem_processo

    with _cliente(linhas) as cliente:
        resp = cliente.get(ROTA)
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["total"] == len(linhas)
    itens = {item["cod_empenho"]: item for item in corpo["itens"]}
    assert len(itens) == len(linhas)
    return itens, resp.text


def _cpfs_na_resposta(texto: str) -> list[str]:
    """CPFs válidos (contíguos) e pontuados que sobraram no corpo serializado."""
    contiguos = [achado for achado in _ONZE_DIGITOS.findall(texto) if cpf_valido(achado)]
    return contiguos + _CPF_PONTUADO.findall(texto)


def _conferir_corpo_sem_o_cpf(texto: str) -> None:
    """O corpo não tem ``CPF_VALIDO`` contíguo nem pontuado, nem outro CPF válido."""
    assert CPF_VALIDO not in texto
    assert formatar_cpf(CPF_VALIDO) not in texto
    assert _cpfs_na_resposta(texto) == []


# --- Nome de MEI ------------------------------------------------------------------------------


@pytest.mark.parametrize("processo", PROCESSOS)
@pytest.mark.parametrize("nome_bruto", NOMES_DE_MEI)
def test_nome_de_mei_com_cpf_no_fim_chega_sem_os_11_digitos(
    nome_bruto: str, processo: str | None
) -> None:
    """**Validates: Requirements 5.6, 6.9**"""
    linhas = [_linha(1, processo, credor_exibicao=nome_bruto)]
    # O dado bruto traz o CPF; é o catálogo (``construir_catalogo``) que o tira do nome.
    assert _CPF_NO_TEXTO.search(linhas[0]["credor_exibicao"])

    itens, texto = _pedir(linhas)

    assert itens[1]["credor_exibicao"] == "JOSE DA SILVA"
    assert _ONZE_DIGITOS.search(texto) is None
    assert _CPF_PONTUADO.search(texto) is None
    _conferir_corpo_sem_o_cpf(texto)


# --- cnpj_credor ------------------------------------------------------------------------------


@pytest.mark.parametrize("processo", PROCESSOS)
@pytest.mark.parametrize(("cnpj_bruto", "esperado"), CNPJS_CREDOR)
def test_cnpj_credor_so_chega_com_exatamente_14_digitos(
    cnpj_bruto: str | None, esperado: str | None, processo: str | None
) -> None:
    """**Validates: Requirements 5.7, 6.9**"""
    itens, texto = _pedir([_linha(1, processo, cnpj_credor=cnpj_bruto)])

    assert itens[1]["cnpj_credor"] == esperado
    # Um CPF de 11 dígitos em ``cnpj_credor`` não pode sobrar no corpo.
    _conferir_corpo_sem_o_cpf(texto)


# --- Textos livres ----------------------------------------------------------------------------


@pytest.mark.parametrize("processo", PROCESSOS)
@pytest.mark.parametrize("cpf", FORMAS_DO_CPF)
def test_cpf_valido_nos_textos_livres_chega_mascarado(cpf: str, processo: str | None) -> None:
    """**Validates: Requirements 5.6, 6.9**"""
    brutos = {campo: modelo.format(cpf=cpf) for campo, modelo in TEXTOS_COM_CPF.items()}
    linhas = [_linha(1, processo, **brutos)]
    for campo in brutos:
        assert cpf in linhas[0][campo], campo  # o dado bruto traz o CPF

    itens, texto = _pedir(linhas)

    for campo, modelo in TEXTOS_COM_CPF.items():
        assert itens[1][campo] == modelo.format(cpf=CPF_PROTEGIDO), campo
    _conferir_corpo_sem_o_cpf(texto)
