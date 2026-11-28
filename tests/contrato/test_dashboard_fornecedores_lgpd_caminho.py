"""LGPD no ``instance`` dos erros HTTP: um CPF que chega no caminho não volta no corpo.

- O 422 de ``cod_processo`` fora de ``^[0-9]{16}$`` usa ``instance=request.url.path``. Com um CPF
  contíguo (11 dígitos) ou pontuado (``123.456.789-01``) no caminho, o corpo serializado inteiro
  não contém o documento, em nenhuma das duas formas, e ``instance`` termina em
  ``[documento-protegido]`` (``mascarar_caminho`` dentro de ``resposta_problema``).
- Caminhos de 14 dígitos (CNPJ) e de 16 dígitos (processo SEI) não são CPF: ``instance`` fica
  intacto.

Os testes usam a rota que já existe, ``GET /v1/dashboard/processos/{cod_processo}``, sem banco. A
mesma máscara vale para ``/v1/dashboard/fornecedores/{cnpj}``, coberta nos testes dessa rota.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from psycopg import Connection

from smdhc_etl.api.app import create_app
from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.config import Configuracao
from smdhc_etl.db.repositorios.dashboard import RepositorioProcessos
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

PROTEGIDO = "[documento-protegido]"
CPF_CONTIGUO = "12345678901"
CPF_PONTUADO = "123.456.789-01"
CNPJ = "12345678000195"
COD_PROCESSO_AUSENTE = "1111111111111111"
ROTA_PROCESSOS = "/v1/dashboard/processos"


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


# --- Dublês ---------------------------------------------------------------------------------


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que estas rotas não usam; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"as rotas de processos não deveriam chamar {nome}")


class _RepositorioProcessosContado:
    """``RepositorioProcessos`` com catálogo vazio; conta as cargas de ``vw_empenho_atual``.

    Só ``empenhos_para_catalogo`` é chamado por estes testes; qualquer outro método falha.
    """

    def __init__(self) -> None:
        self.cargas = 0

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        self.cargas += 1
        return []

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"estes testes não deveriam chamar {nome}")


class _ServicoLeituraNulo:
    """``ServicoLeitura`` vazio: estes testes só usam ``/v1/dashboard``."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        return PaginaView(
            recurso=recurso, limite=consulta.limite, deslocamento=consulta.deslocamento
        )

    def descrever(self) -> list[DescricaoView]:
        return []

    def verificar_conexao(self) -> None:
        return None


def _como_repositorio(repositorio: _RepositorioProcessosContado) -> RepositorioProcessos:
    return repositorio


@contextmanager
def _cliente(repositorio: _RepositorioProcessosContado) -> Iterator[TestClient]:
    """Cliente sobre o serviço real e o repositório falso; encerra o executor ao sair."""
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(), _como_repositorio(repositorio), ttl_cache_s=1800.0
    )
    contexto = ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
        servico_dashboard=servico,
    )
    try:
        with TestClient(create_app(contexto=contexto)) as cliente:
            yield cliente
    finally:
        servico._executor.shutdown(wait=True)


def _conferir_problema(resp: Any, status: int) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    corpo: dict[str, Any] = resp.json()
    assert corpo["status"] == status
    return corpo


# --- CPF no caminho -------------------------------------------------------------------------


@pytest.mark.parametrize("cpf", [CPF_CONTIGUO, CPF_PONTUADO], ids=["contiguo", "pontuado"])
def test_cpf_no_caminho_responde_422_sem_eco_do_documento(cpf: str) -> None:
    """**Validates: Requirements 8.5, 8.12, 12.5**"""
    repositorio = _RepositorioProcessosContado()
    with _cliente(repositorio) as cliente:
        resp = cliente.get(f"{ROTA_PROCESSOS}/{cpf}")

    corpo = _conferir_problema(resp, 422)
    assert CPF_CONTIGUO not in resp.text
    assert CPF_PONTUADO not in resp.text
    assert corpo["instance"].endswith(PROTEGIDO)
    assert corpo["instance"] == f"{ROTA_PROCESSOS}/{PROTEGIDO}"
    assert repositorio.cargas == 0


# --- Caminhos que não são CPF ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("segmento", "status"),
    [(CNPJ, 422), (COD_PROCESSO_AUSENTE, 404)],
    ids=["cnpj_14_digitos", "processo_sei_16_digitos"],
)
def test_caminho_de_14_ou_16_digitos_mantem_o_instance_intacto(segmento: str, status: int) -> None:
    """**Validates: Requirements 8.5, 12.5**"""
    caminho = f"{ROTA_PROCESSOS}/{segmento}"
    with _cliente(_RepositorioProcessosContado()) as cliente:
        resp = cliente.get(caminho)

    corpo = _conferir_problema(resp, status)
    assert corpo["instance"] == caminho
    assert PROTEGIDO not in resp.text
