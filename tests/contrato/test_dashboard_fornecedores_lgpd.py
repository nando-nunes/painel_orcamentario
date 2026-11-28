"""LGPD no detalhe do fornecedor: um CPF no lugar do ``{cnpj}`` é recusado sem eco do documento.

``GET /v1/dashboard/fornecedores/{cnpj}`` aceita só ``^[0-9]{14}$``. Com um CPF contíguo (11
dígitos) ou pontuado (``123.456.789-01``) no caminho, a rota responde 422 como Problema_HTTP
(``application/problem+json``) antes do corpo da rota, então:

- o corpo serializado inteiro, e cada um de ``title``, ``detail``, ``instance`` e ``erros``, não
  contém o documento, em nenhuma das duas formas, nem qualquer sequência no formato de CPF;
- ``instance`` termina em ``[documento-protegido]`` (``mascarar_caminho`` em ``resposta_problema``);
- o cache de empenhos nunca é tocado: ``empenhos_para_catalogo`` fica em zero chamadas, antes e
  depois da requisição, e o repositório de contratos também.

Os CPFs cobrem dígito verificador inválido, válido e dígitos repetidos (``111.111.111-11``), nas
duas formas, para que o resultado não dependa de ``cpf_valido``. Um controle com CNPJ de 14
dígitos confere que o contador de carga está ligado ao serviço (sem ele, o zero não provaria nada).

Sem banco e fora da marca ``integracao``; o padrão é o de
``test_dashboard_fornecedores_lgpd_caminho``.
"""

from __future__ import annotations

import json
import os
import re
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Final

import pytest
from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    CPF_VALIDO,
    RepositorioFornecedoresFalso,
    RepositorioProcessosFalso,
    como_repositorio_fornecedores,
    como_repositorio_processos,
    formatar_cpf,
    linha_empenho,
)
from fastapi.testclient import TestClient
from psycopg import Connection

from smdhc_etl.api.app import create_app
from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.config import Configuracao
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

PROTEGIDO: Final = "[documento-protegido]"
ROTA_FORNECEDORES: Final = "/v1/dashboard/fornecedores"

CPF_CONTIGUO_NO_FORMATO: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
CPF_PONTUADO_NO_FORMATO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")

CPFS: Final = {
    "verificador_invalido": "12345678901",
    "verificador_valido": CPF_VALIDO,
    "digitos_repetidos": "11111111111",
}
"""CPFs (contíguos) do teste: ``123.456.789-01`` não passa em ``cpf_valido``; os outros dois
cobrem o CPF válido e a sequência de um dígito só, que ``cpf_valido`` também recusa."""


@dataclass(frozen=True)
class CpfNoCaminho:
    """Um CPF e a forma em que ele chega no lugar do ``{cnpj}``."""

    contiguo: str
    pontuado: str
    segmento: str


def _casos() -> list[Any]:
    casos: list[Any] = []
    for nome, contiguo in CPFS.items():
        pontuado = formatar_cpf(contiguo)
        for forma, segmento in (("contiguo", contiguo), ("pontuado", pontuado)):
            casos.append(
                pytest.param(
                    CpfNoCaminho(contiguo=contiguo, pontuado=pontuado, segmento=segmento),
                    id=f"{nome}-{forma}",
                )
            )
    return casos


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
    """``RepositorioDashboard`` que as rotas de fornecedores não usam; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"as rotas de fornecedores não deveriam chamar {nome}")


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


@contextmanager
def _cliente(
    processos: RepositorioProcessosFalso, fornecedores: RepositorioFornecedoresFalso
) -> Iterator[TestClient]:
    """Cliente sobre o serviço real e os repositórios falsos; encerra o executor ao sair."""
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        como_repositorio_processos(processos),
        como_repositorio_fornecedores(fornecedores),
        ttl_cache_s=1800.0,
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


def _repositorios() -> tuple[RepositorioProcessosFalso, RepositorioFornecedoresFalso]:
    """Falsos com um empenho do ``CNPJ_PADRAO``: uma carga indevida seria contada (1, não 0)."""
    return (
        RepositorioProcessosFalso(empenhos=[linha_empenho()]),
        RepositorioFornecedoresFalso(),
    )


def _conferir_cache_intocado(
    processos: RepositorioProcessosFalso, fornecedores: RepositorioFornecedoresFalso
) -> None:
    assert processos.chamadas_catalogo == 0
    assert processos.chamadas_externas == 0
    assert fornecedores.chamadas == 0


# --- CPF no lugar do {cnpj} -----------------------------------------------------------------


@pytest.mark.parametrize("cpf", _casos())
def test_cpf_no_lugar_do_cnpj_responde_422_sem_eco_do_documento_e_sem_tocar_o_cache(
    cpf: CpfNoCaminho,
) -> None:
    """**Validates: Requirements 8.3, 8.4, 8.5, 8.12, 12.5**"""
    processos, fornecedores = _repositorios()
    _conferir_cache_intocado(processos, fornecedores)  # cache frio, nunca tocado

    with _cliente(processos, fornecedores) as cliente:
        resp = cliente.get(f"{ROTA_FORNECEDORES}/{cpf.segmento}")

    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    corpo: dict[str, Any] = resp.json()
    assert corpo["status"] == 422

    # O corpo serializado inteiro, e cada campo que poderia ecoar o caminho, sem o documento.
    textos = {"corpo": resp.text}
    for campo in ("title", "detail", "instance", "erros"):
        assert campo in corpo, campo
        textos[campo] = json.dumps(corpo[campo], ensure_ascii=False)
    for onde, texto in textos.items():
        assert cpf.contiguo not in texto, onde
        assert cpf.pontuado not in texto, onde
        assert CPF_CONTIGUO_NO_FORMATO.search(texto) is None, onde
        assert CPF_PONTUADO_NO_FORMATO.search(texto) is None, onde

    # ``instance`` mantém o prefixo da rota e troca só o documento.
    assert corpo["instance"].endswith(PROTEGIDO)
    assert corpo["instance"] == f"{ROTA_FORNECEDORES}/{PROTEGIDO}"

    _conferir_cache_intocado(processos, fornecedores)  # a validação falhou antes do corpo da rota


# --- Controle -------------------------------------------------------------------------------


def test_cnpj_de_14_digitos_carrega_o_cache_e_prova_que_o_contador_esta_ligado() -> None:
    """**Validates: Requirements 8.1, 8.3**

    O mesmo cliente e os mesmos falsos, com um CNPJ válido: a carga acontece uma vez e o
    ``instance`` fica intacto. Sem este controle, o zero dos testes acima valeria para qualquer
    contador mal ligado.
    """
    processos, fornecedores = _repositorios()
    _conferir_cache_intocado(processos, fornecedores)

    caminho = f"{ROTA_FORNECEDORES}/{CNPJ_PADRAO}"
    with _cliente(processos, fornecedores) as cliente:
        resp = cliente.get(caminho)

    assert resp.status_code == 200, resp.text
    assert processos.chamadas_catalogo == 1
    assert fornecedores.chamadas == 1
    assert PROTEGIDO not in resp.text
