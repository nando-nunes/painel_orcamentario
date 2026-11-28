"""Ligação do bootstrap para a tela Fornecedores (``criar_contexto_api``).

- Com a credencial de leitura, o ``ServicoDashboardPadrao`` recebe o
  ``RepositorioFornecedoresPsycopg`` sobre o mesmo pool de leitura dos outros dois repositórios,
  o fuso de ``Configuracao.fuso`` (data de referência dos contratos) e o TTL de
  ``dashboard_cache_ttl_s`` (cache de empenhos compartilhado com ``/processos``).
- Sem a credencial de leitura, não há pool nem serviço (logo, nenhum repositório) e as duas rotas
  de fornecedores respondem 503 como Problema_HTTP.

O teste do 503 por rota fica pulado enquanto as rotas ``/v1/dashboard/fornecedores`` e
``/v1/dashboard/fornecedores/{cnpj}`` não existem em ``api/rotas/dashboard.py`` (tarefa 7.2) e
passa a rodar sozinho quando elas forem registradas.

Nenhum teste abre conexão: o pool é criado com ``open=False``.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg import Connection
from pydantic import SecretStr

from smdhc_etl.api.app import create_app
from smdhc_etl.api.esquemas import MEDIA_TYPE_PROBLEMA
from smdhc_etl.api.rotas import dashboard as rotas_dashboard
from smdhc_etl.bootstrap import ContextoApi, criar_contexto_api
from smdhc_etl.config import Configuracao
from smdhc_etl.db.repositorios.dashboard import (
    RepositorioDashboardPsycopg,
    RepositorioFornecedoresPsycopg,
    RepositorioProcessosPsycopg,
)
from smdhc_etl.services import dashboard as servico_dashboard
from smdhc_etl.services.dashboard import ServicoDashboardPadrao

CNPJ = "12345678000195"
ROTA_LISTA = "/v1/dashboard/fornecedores"
ROTA_DETALHE = "/v1/dashboard/fornecedores/{cnpj}"
FUSO_PADRAO = "America/Sao_Paulo"

_ROTAS_REGISTRADAS = {r.path for r in rotas_dashboard.router.routes if isinstance(r, APIRoute)}


def _pular_sem_rota(modelo: str) -> pytest.MarkDecorator:
    return pytest.mark.skipif(
        modelo not in _ROTAS_REGISTRADAS,
        reason=f"rota {modelo} ainda não criada (tarefa 7.2)",
    )


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


def _cfg_com_leitura(**extra: Any) -> Configuracao:
    return Configuracao(
        _env_file=None,
        db_host="banco-ficticio.test",
        db_nome="banco_ficticio",
        db_leitura_usuario="usuario_leitura_ficticio",
        db_leitura_senha=SecretStr("senha-leitura-ficticia"),
        **extra,
    )


@contextmanager
def _contexto_api(cfg: Configuracao) -> Iterator[ContextoApi]:
    """``criar_contexto_api`` sem abrir o pool (``open=False``); encerra o executor ao sair."""
    contexto = criar_contexto_api(cfg)
    try:
        yield contexto
    finally:
        servico = contexto.servico_dashboard
        if isinstance(servico, ServicoDashboardPadrao):
            servico._executor.shutdown(wait=True)
        contexto.fechar()


# --- Com credencial de leitura --------------------------------------------------------------


def test_bootstrap_liga_o_repositorio_de_fornecedores_ao_pool_de_leitura() -> None:
    with _contexto_api(_cfg_com_leitura()) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert contexto.pool_leitura is not None

        repositorio_fornecedores = servico._repositorio_fornecedores
        assert isinstance(repositorio_fornecedores, RepositorioFornecedoresPsycopg)
        assert repositorio_fornecedores._pool is contexto.pool_leitura
        assert "senha-leitura-ficticia" not in repr(repositorio_fornecedores)

        # Os três repositórios do serviço usam o mesmo pool de leitura.
        assert isinstance(servico._repositorio, RepositorioDashboardPsycopg)
        assert isinstance(servico._repositorio_processos, RepositorioProcessosPsycopg)
        assert servico._repositorio._pool is contexto.pool_leitura
        assert servico._repositorio_processos._pool is contexto.pool_leitura


@pytest.mark.parametrize("fuso", ["Asia/Tokyo", "Pacific/Kiritimati"])
def test_bootstrap_passa_o_fuso_configurado_ao_servico(
    fuso: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fusos: list[str] = []
    relogios: list[Callable[[], date]] = []
    original = servico_dashboard._data_corrente_no_fuso

    def _espiao(fuso_recebido: str) -> Callable[[], date]:
        fusos.append(fuso_recebido)
        relogio = original(fuso_recebido)
        relogios.append(relogio)
        return relogio

    monkeypatch.setattr(servico_dashboard, "_data_corrente_no_fuso", _espiao)
    with _contexto_api(_cfg_com_leitura(fuso=fuso)) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert fusos == [fuso]
        assert servico._relogio_data is relogios[0]
        assert isinstance(servico._relogio_data(), date)


def test_bootstrap_usa_o_fuso_padrao_de_sao_paulo(monkeypatch: pytest.MonkeyPatch) -> None:
    fusos: list[str] = []
    original = servico_dashboard._data_corrente_no_fuso

    def _espiao(fuso_recebido: str) -> Callable[[], date]:
        fusos.append(fuso_recebido)
        return original(fuso_recebido)

    monkeypatch.setattr(servico_dashboard, "_data_corrente_no_fuso", _espiao)
    with _contexto_api(_cfg_com_leitura()) as contexto:
        assert isinstance(contexto.servico_dashboard, ServicoDashboardPadrao)
        assert contexto.cfg.fuso == FUSO_PADRAO
        assert fusos == [FUSO_PADRAO]


def test_bootstrap_passa_o_ttl_configurado_ao_cache_de_empenhos() -> None:
    with _contexto_api(_cfg_com_leitura(dashboard_cache_ttl_s=42.5)) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert servico._ttl_cache_s == 42.5
        assert servico._cache_catalogo._ttl_s == 42.5


def test_bootstrap_usa_o_ttl_padrao_de_1800_segundos() -> None:
    with _contexto_api(_cfg_com_leitura()) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert contexto.cfg.dashboard_cache_ttl_s == 1800
        assert servico._ttl_cache_s == 1800
        assert servico._cache_catalogo._ttl_s == 1800


# --- Sem credencial de leitura --------------------------------------------------------------


def test_bootstrap_sem_credencial_de_leitura_nao_cria_servico_nem_repositorios() -> None:
    with _contexto_api(Configuracao(_env_file=None)) as contexto:
        assert contexto.pool_leitura is None
        assert contexto.servico_dashboard is None


@pytest.mark.parametrize(
    ("modelo", "caminho"),
    [
        pytest.param(ROTA_LISTA, ROTA_LISTA, marks=_pular_sem_rota(ROTA_LISTA), id="lista"),
        pytest.param(
            ROTA_DETALHE,
            ROTA_DETALHE.format(cnpj=CNPJ),
            marks=_pular_sem_rota(ROTA_DETALHE),
            id="detalhe",
        ),
    ],
)
def test_sem_credencial_de_leitura_as_rotas_de_fornecedores_respondem_503(
    modelo: str, caminho: str
) -> None:
    assert modelo in _ROTAS_REGISTRADAS
    with TestClient(create_app(cfg=Configuracao(_env_file=None))) as cliente:
        resp = cliente.get(caminho)
    assert resp.status_code == 503, resp.text
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo = resp.json()
    assert corpo["status"] == 503
    assert "SMDHC_DB_LEITURA_SENHA" in corpo["detail"]
