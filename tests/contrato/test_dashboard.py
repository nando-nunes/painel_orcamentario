"""Contrato de ``/v1/dashboard/*`` (Visão Executiva), sem banco.

- Rotas: só ``GET``, todas dependem de ``obter_operador``.
- Fonte por ano vinda dos dados (``dotacao`` ou ``despesa_sof``), nunca de um ano fixo.
- Regra de classificação Atividades, Folha e Emendas (a emenda vem antes do grupo 1).
- Dinheiro como texto com 2 casas ou ``null``; somas exatas em ``Decimal``.
- Filtros inválidos respondem 422 ``application/problem+json``.
- O SQL compilado só lê ``api_smdhc``.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg import Connection
from pydantic import SecretStr, ValidationError
from sqlalchemy.sql import Select

from smdhc_etl.api.app import create_app
from smdhc_etl.api.dependencias import obter_operador
from smdhc_etl.api.esquemas import MEDIA_TYPE_PROBLEMA
from smdhc_etl.api.rotas import dashboard as rotas_dashboard
from smdhc_etl.bootstrap import ContextoApi, criar_contexto_api
from smdhc_etl.config import Configuracao
from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.repositorios.dashboard import (
    COLUNAS_VALOR_ARVORE,
    COLUNAS_VALOR_DESPESA_SOF,
    COLUNAS_VALOR_DOTACAO,
    RepositorioDashboard,
    RepositorioDashboardPsycopg,
    consulta_arvore_dotacao,
    consulta_competencias_dotacao,
    consulta_linhas_despesa_sof,
    consulta_meses_despesa_sof,
    consulta_orgaos_despesa_sof,
    consulta_orgaos_dotacao,
    consulta_projetos_atividades_dotacao,
    consulta_totais_dotacao,
)
from smdhc_etl.db.sql import compilar
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import (
    METRICAS,
    MOTIVO_CONGELADO_DESPESA_SOF,
    MOTIVO_SALDO_DESPESA_SOF,
    MOTIVO_SEM_ARVORE_DESPESA_SOF,
    MOTIVO_SEM_QUEBRA_DESPESA_SOF,
    REGRA_CLASSIFICACAO,
    ErroDadosDashboard,
    QuebraClassificacao,
    ServicoDashboard,
    ServicoDashboardPadrao,
    classificar_dotacao,
    confirmar_sem_sobreposicao,
)
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

# CPF válido de exemplo de documentação de validadores; não é de pessoa real.
_CPF = "52998224725"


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


def _valores(colunas: Sequence[str], *valores: str) -> dict[str, Decimal]:
    return {coluna: Decimal(valor) for coluna, valor in zip(colunas, valores, strict=True)}


def _linha_totais(
    cod_orgao: str,
    is_emenda: bool | None,
    cod_grupo: str | None,
    quantidade: int,
    base: str,
) -> dict[str, Any]:
    """Uma linha de ``totais_dotacao``: cada coluna vale ``base`` + o índice da coluna."""
    valores = [str(Decimal(base) + indice) for indice in range(len(COLUNAS_VALOR_DOTACAO))]
    return {
        "cod_orgao": cod_orgao,
        "desc_orgao": f"Órgão {cod_orgao}",
        "is_emenda_parlamentar": is_emenda,
        "cod_grupo": cod_grupo,
        "quantidade": quantidade,
        **_valores(COLUNAS_VALOR_DOTACAO, *valores),
    }


def _linha_sof(cod_orgao: str, mes: int, *valores: str, **chave: str | None) -> dict[str, Any]:
    linha: dict[str, Any] = {
        "ano": 2029,
        "mes": mes,
        "cod_orgao": cod_orgao,
        "desc_orgao": f"Fundo {cod_orgao}",
        "chave_comum_sof": None,
        "cod_empresa": "01",
        "cod_unidade": None,
        "cod_funcao": None,
        "cod_subfuncao": None,
        "cod_programa": None,
        "cod_projeto_atividade": None,
        "cod_categoria": None,
        "cod_grupo": None,
        "cod_modalidade": None,
        "cod_elemento": None,
        "cod_fonte_recurso": None,
        **_valores(COLUNAS_VALOR_DESPESA_SOF, *valores),
    }
    linha.update(chave)
    return linha


def _linha_arvore(
    cod_pa: str, desc_pa: str, natureza: str, quantidade: int, *valores: str
) -> dict[str, Any]:
    return {
        "cod_projeto_atividade": cod_pa,
        "desc_projeto_atividade": desc_pa,
        "cod_cta_desp_sof": natureza,
        "desc_natureza": f"Natureza {natureza}",
        "quantidade": quantidade,
        **_valores(COLUNAS_VALOR_ARVORE, *valores),
    }


@dataclass
class _RepositorioDashboardFalso:
    """``RepositorioDashboard`` em memória.

    Dados padrão: 2030 tem dotação (competência 05/2030) e também API-SOF; 2029 só tem API-SOF
    (meses 1 a 3). A regra tem de escolher ``dotacao`` para 2030 e ``despesa_sof`` para 2029.
    """

    competencias: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {
                "ano_execucao": 2030,
                "mes_referencia": 5,
                "data_extracao_fonte": date(2030, 6, 2),
                "quantidade": 7,
            }
        ]
    )
    meses_sof: list[dict[str, Any]] = field(
        default_factory=lambda: (
            [{"ano": 2029, "mes": m} for m in (1, 2, 3)]
            + [{"ano": 2030, "mes": m} for m in (1, 2, 3, 4)]
        )
    )
    orgaos_dot: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"ano_execucao": 2030, "cod_orgao": "90", "desc_orgao": "Fundo 90"},
            {"ano_execucao": 2030, "cod_orgao": "34", "desc_orgao": "Secretaria 34"},
        ]
    )
    pas_dot: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {
                "ano_execucao": 2030,
                "cod_projeto_atividade": "2803",
                "desc_projeto_atividade": "Conselhos",
                "cod_orgao": "90",
            },
            {
                "ano_execucao": 2030,
                "cod_projeto_atividade": "2803",
                "desc_projeto_atividade": "Conselhos",
                "cod_orgao": "08",
            },
            {
                "ano_execucao": 2030,
                "cod_projeto_atividade": "9025",
                "desc_projeto_atividade": f"E1 - Projeto. Proponente: Fulano {_CPF}",
                "cod_orgao": "34",
            },
        ]
    )
    orgaos_sof: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"ano": 2029, "cod_orgao": "08", "desc_orgao": "Fundo 08"},
            {"ano": 2029, "cod_orgao": "34", "desc_orgao": None},
            {"ano": 2030, "cod_orgao": "34", "desc_orgao": "Secretaria 34"},
        ]
    )
    totais: list[dict[str, Any]] = field(default_factory=list)
    arvore: list[dict[str, Any]] = field(default_factory=list)
    linhas_sof: list[dict[str, Any]] = field(default_factory=list)
    chamadas: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def competencias_dotacao(self, ano_execucao: int | None = None) -> list[dict[str, Any]]:
        return [c for c in self.competencias if ano_execucao in (None, c["ano_execucao"])]

    def meses_despesa_sof(self, ano: int | None = None) -> list[dict[str, Any]]:
        return [m for m in self.meses_sof if ano in (None, m["ano"])]

    def orgaos_dotacao(self) -> list[dict[str, Any]]:
        return self.orgaos_dot

    def projetos_atividades_dotacao(self) -> list[dict[str, Any]]:
        return self.pas_dot

    def orgaos_despesa_sof(self) -> list[dict[str, Any]]:
        return self.orgaos_sof

    def totais_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        self.chamadas.append(
            (
                "totais_dotacao",
                {
                    "ano_execucao": ano_execucao,
                    "mes_referencia": mes_referencia,
                    "cod_orgao": tuple(cod_orgao),
                    "cod_projeto_atividade": tuple(cod_projeto_atividade),
                },
            )
        )
        return self.totais

    def arvore_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        self.chamadas.append(
            (
                "arvore_dotacao",
                {
                    "ano_execucao": ano_execucao,
                    "mes_referencia": mes_referencia,
                    "cod_orgao": tuple(cod_orgao),
                    "cod_projeto_atividade": tuple(cod_projeto_atividade),
                },
            )
        )
        return self.arvore

    def linhas_despesa_sof(
        self, *, ano: int, mes: int, cod_orgao: Sequence[str]
    ) -> list[dict[str, Any]]:
        self.chamadas.append(
            ("linhas_despesa_sof", {"ano": ano, "mes": mes, "cod_orgao": tuple(cod_orgao)})
        )
        return self.linhas_sof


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


def _como_repositorio(repositorio: RepositorioDashboard) -> RepositorioDashboard:
    return repositorio


def _cliente(repositorio: _RepositorioDashboardFalso) -> TestClient:
    contexto = ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
        servico_dashboard=ServicoDashboardPadrao(_como_repositorio(repositorio)),
    )
    return TestClient(create_app(contexto=contexto))


def _cartao(corpo: Mapping[str, Any], chave: str) -> dict[str, Any]:
    [cartao] = [c for c in corpo["cartoes"] if c["chave"] == chave]
    return dict(cartao)


# --- Rotas e OpenAPI ------------------------------------------------------------------------

_ROTAS = {
    "/v1/dashboard/filtros",
    "/v1/dashboard/kpis",
    "/v1/dashboard/dotacoes-arvore",
    "/v1/dashboard/processos",
    "/v1/dashboard/processos/{cod_processo}",
    "/v1/dashboard/fornecedores",
    "/v1/dashboard/fornecedores/{cnpj}",
    "/v1/dashboard/emendas/empenhos",
}


def test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador() -> None:
    paths = create_app(contexto=_contexto_vazio()).openapi()["paths"]
    assert set(paths) >= _ROTAS
    for caminho in _ROTAS:
        assert set(paths[caminho]) == {"get"}, f"{caminho} expõe {set(paths[caminho])}"

    rotas = [r for r in rotas_dashboard.router.routes if isinstance(r, APIRoute)]
    assert {r.path for r in rotas} == _ROTAS
    for rota in rotas:
        assert rota.methods == {"GET"}
        chamadas = {dep.call for dep in rota.dependant.dependencies}
        assert obter_operador in chamadas, f"Rota {rota.path} não depende de obter_operador"


def _contexto_vazio() -> ContextoApi:
    return ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
    )


@pytest.mark.parametrize(
    ("schema", "campos"),
    [
        ("QuebraClassificacao", ("atividades", "folha", "emendas")),
        ("CartaoKpi", ("total",)),
        (
            "MetricasOrgao",
            (
                "orcamento_inicial",
                "congelado",
                "disponivel",
                "atualizado",
                "empenhado",
                "liquidado",
                "pago",
                "saldo",
            ),
        ),
        (
            "NoNaturezaDespesa",
            ("orcado_atualizado", "empenhado", "liquidado", "pago", "saldo", "percentual_execucao"),
        ),
        (
            "NoProjetoAtividade",
            ("orcado_atualizado", "empenhado", "liquidado", "pago", "saldo", "percentual_execucao"),
        ),
    ],
)
def test_dinheiro_e_percentual_sao_texto_com_duas_casas_no_openapi(
    schema: str, campos: tuple[str, ...]
) -> None:
    schemas = create_app(contexto=_contexto_vazio()).openapi()["components"]["schemas"]
    propriedades = schemas[schema]["properties"]
    for campo in campos:
        prop = propriedades[campo]
        ramos = prop.get("anyOf", [prop])
        tipos = {ramo.get("type") for ramo in ramos}
        assert tipos <= {"string", "null"} and "string" in tipos, f"{schema}.{campo}: {prop}"
        [texto] = [ramo for ramo in ramos if ramo.get("type") == "string"]
        assert texto["pattern"] == r"^-?\d+\.\d{2}$"


def test_dtos_sao_estritos_e_so_aceitam_dinheiro_como_texto_com_duas_casas() -> None:
    assert QuebraClassificacao(atividades="1.00", folha="0.00", emendas="-2.50").folha == "0.00"
    with pytest.raises(ValidationError):
        QuebraClassificacao(atividades=1.5, folha="0.00", emendas="0.00")
    with pytest.raises(ValidationError):
        QuebraClassificacao(
            atividades=Decimal("1.50"),
            folha="0.00",
            emendas="0.00",
        )
    with pytest.raises(ValidationError):
        QuebraClassificacao(atividades="1.5", folha="0.00", emendas="0.00")
    with pytest.raises(ValidationError):
        QuebraClassificacao.model_validate(
            {"atividades": "1.00", "folha": "0.00", "emendas": "0.00", "outros": "0.00"}
        )


# --- Fonte por ano --------------------------------------------------------------------------


def test_filtros_escolhe_a_fonte_de_cada_ano_pelos_dados() -> None:
    with _cliente(_RepositorioDashboardFalso()) as cliente:
        resp = cliente.get("/v1/dashboard/filtros")
    assert resp.status_code == 200
    anos = resp.json()["anos"]
    assert [(a["ano_execucao"], a["fonte"]) for a in anos] == [
        (2030, "dotacao"),
        (2029, "despesa_sof"),
    ]
    dotacao, despesa = anos
    assert dotacao["competencia"] == {
        "ano_execucao": 2030,
        "mes_referencia": 5,
        "data_extracao_fonte": "2030-06-02",
    }
    assert dotacao["meses_disponiveis"] is None
    assert dotacao["orgaos"] == [
        {"cod_orgao": "34", "desc_orgao": "Secretaria 34"},
        {"cod_orgao": "90", "desc_orgao": "Fundo 90"},
    ]
    assert dotacao["projetos_atividades"][0] == {
        "cod_projeto_atividade": "2803",
        "desc_projeto_atividade": "Conselhos",
        "cod_orgaos": ["08", "90"],
    }
    assert despesa["meses_disponiveis"] == [1, 2, 3]
    assert despesa["competencia"] is None
    assert despesa["projetos_atividades"] is None
    assert despesa["orgaos"] == [
        {"cod_orgao": "08", "desc_orgao": "Fundo 08"},
        {"cod_orgao": "34", "desc_orgao": None},
    ]


def test_ano_sem_dotacao_passa_para_a_fonte_despesa_sof() -> None:
    """Sem linha em ``vw_dotacao_atual``, o mesmo ano 2030 vira ``despesa_sof``."""
    with _cliente(_RepositorioDashboardFalso(competencias=[])) as cliente:
        anos = cliente.get("/v1/dashboard/filtros").json()["anos"]
    assert [(a["ano_execucao"], a["fonte"], a["meses_disponiveis"]) for a in anos] == [
        (2030, "despesa_sof", [1, 2, 3, 4]),
        (2029, "despesa_sof", [1, 2, 3]),
    ]


# --- Regra de classificação -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("is_emenda", "cod_grupo", "esperado"),
    [
        (True, "1", "emendas"),
        (True, "3", "emendas"),
        (True, None, "emendas"),
        (False, "1", "folha"),
        (None, "1", "folha"),
        (False, " 1 ", "folha"),
        (False, "3", "atividades"),
        (False, "4", "atividades"),
        (None, None, "atividades"),
    ],
)
def test_classificar_dotacao_segue_a_ordem_emendas_folha_atividades(
    is_emenda: bool | None, cod_grupo: str | None, esperado: str
) -> None:
    assert classificar_dotacao(is_emenda, cod_grupo) == esperado


def test_kpis_da_fonte_dotacao_quebram_pela_regra_e_somam_o_total_no_centavo() -> None:
    repositorio = _RepositorioDashboardFalso(
        totais=[
            _linha_totais("34", False, "3", 10, "100.10"),  # Atividades
            _linha_totais("34", False, "1", 2, "200.20"),  # Folha
            _linha_totais("34", True, "1", 1, "0.30"),  # emenda no grupo 1: Emendas
            _linha_totais("90", None, "1", 3, "0.10"),  # sem emenda informada: Folha
            _linha_totais("90", True, "4", 1, "0.20"),  # Emendas
            _linha_totais("90", False, None, 4, "0.05"),  # Atividades
        ]
    )
    with _cliente(repositorio) as cliente:
        resp = cliente.get("/v1/dashboard/kpis?ano_execucao=2030&cod_orgao=90&cod_orgao=34")
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["fonte"] == "dotacao"
    assert corpo["competencia"] == {
        "ano_execucao": 2030,
        "mes_referencia": 5,
        "data_extracao_fonte": "2030-06-02",
    }
    assert corpo["regra_classificacao"] == REGRA_CLASSIFICACAO
    assert corpo["motivo_sem_quebra"] is None
    assert corpo["quantidade_registros"] == 21
    assert [c["chave"] for c in corpo["cartoes"]] == [m.chave for m in METRICAS]

    orcamento = _cartao(corpo, "orcamento_inicial")
    assert orcamento["coluna_origem"] == "vl_orcado_ano"
    assert orcamento["quebra"] == {
        "atividades": "100.15",
        "folha": "200.30",
        "emendas": "0.50",
    }
    assert orcamento["total"] == "300.95"
    for cartao in corpo["cartoes"]:
        quebra = cartao["quebra"]
        soma = sum(Decimal(quebra[g]) for g in ("atividades", "folha", "emendas"))
        assert soma == Decimal(cartao["total"]), cartao["chave"]
        assert cartao["motivo_indisponivel"] is None

    assert [(o["cod_orgao"], o["quantidade_registros"]) for o in corpo["por_orgao"]] == [
        ("34", 13),
        ("90", 8),
    ]
    assert corpo["por_orgao"][0]["orcamento_inicial"] == "300.60"
    assert corpo["por_orgao"][1]["orcamento_inicial"] == "0.35"
    assert corpo["por_orgao"][0]["desc_orgao"] == "Órgão 34"
    assert repositorio.chamadas == [
        (
            "totais_dotacao",
            {
                "ano_execucao": 2030,
                "mes_referencia": 5,
                "cod_orgao": ("34", "90"),
                "cod_projeto_atividade": (),
            },
        )
    ]


def test_kpis_da_fonte_dotacao_sem_dotacao_no_filtro_devolvem_zero() -> None:
    with _cliente(_RepositorioDashboardFalso()) as cliente:
        corpo = cliente.get("/v1/dashboard/kpis?ano_execucao=2030&cod_orgao=99").json()
    assert corpo["quantidade_registros"] == 0
    assert corpo["por_orgao"] == []
    assert {c["total"] for c in corpo["cartoes"]} == {"0.00"}


def test_kpis_da_fonte_despesa_sof_somam_por_orgao_sem_quebra() -> None:
    repositorio = _RepositorioDashboardFalso(
        linhas_sof=[
            _linha_sof("08", 3, "10.10", "20.20", "30.30", "40.40", "50.50", "60.60"),
            _linha_sof("34", 3, "0.20", "0.10", "0.00", "1.00", "2.00", "3.00"),
        ]
    )
    with _cliente(repositorio) as cliente:
        resp = cliente.get("/v1/dashboard/kpis?ano_execucao=2029&mes_referencia=3")
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["fonte"] == "despesa_sof"
    assert corpo["competencia"] == {
        "ano_execucao": 2029,
        "mes_referencia": 3,
        "data_extracao_fonte": None,
    }
    assert corpo["regra_classificacao"] is None
    assert corpo["motivo_sem_quebra"] == MOTIVO_SEM_QUEBRA_DESPESA_SOF
    assert corpo["quantidade_registros"] == 2
    totais = {c["chave"]: c["total"] for c in corpo["cartoes"]}
    assert totais == {
        "orcamento_inicial": "10.30",
        "congelado": None,
        "disponivel": "30.30",
        "atualizado": "20.30",
        "empenhado": "41.40",
        "liquidado": "52.50",
        "pago": "63.60",
        "saldo": None,
    }
    assert all(c["quebra"] is None for c in corpo["cartoes"])
    assert _cartao(corpo, "congelado")["motivo_indisponivel"] == MOTIVO_CONGELADO_DESPESA_SOF
    assert _cartao(corpo, "saldo")["motivo_indisponivel"] == MOTIVO_SALDO_DESPESA_SOF
    assert _cartao(corpo, "pago")["coluna_origem"] == "val_pago_exercicio"
    assert [
        (o["cod_orgao"], o["desc_orgao"], o["pago"], o["saldo"]) for o in corpo["por_orgao"]
    ] == [
        ("08", "Fundo 08", "60.60", None),
        ("34", "Fundo 34", "3.00", None),
    ]
    assert repositorio.chamadas == [
        ("linhas_despesa_sof", {"ano": 2029, "mes": 3, "cod_orgao": ()})
    ]


# --- Sobreposição de linhas da API-SOF ------------------------------------------------------


def test_linhas_da_api_sof_do_mesmo_orgao_e_mes_so_somam_sem_sobreposicao() -> None:
    confirmar_sem_sobreposicao(
        [
            _linha_sof("34", 3, "1.00", "1.00", "1.00", "1.00", "1.00", "1.00", cod_unidade="10"),
            _linha_sof("34", 3, "2.00", "2.00", "2.00", "2.00", "2.00", "2.00", cod_unidade="20"),
        ]
    )
    with pytest.raises(ErroDadosDashboard, match="repetidas"):
        confirmar_sem_sobreposicao(
            [
                _linha_sof("34", 3, "1.00", "1.00", "1.00", "1.00", "1.00", "1.00"),
                _linha_sof("34", 3, "1.00", "1.00", "1.00", "1.00", "1.00", "1.00"),
            ]
        )
    with pytest.raises(ErroDadosDashboard, match="níveis de detalhe"):
        confirmar_sem_sobreposicao(
            [
                _linha_sof("34", 3, "3.00", "3.00", "3.00", "3.00", "3.00", "3.00"),
                _linha_sof(
                    "34", 3, "1.00", "1.00", "1.00", "1.00", "1.00", "1.00", cod_unidade="10"
                ),
            ]
        )


def test_kpis_com_linhas_sobrepostas_da_api_sof_respondem_500_problem_json() -> None:
    linha = _linha_sof("34", 3, "1.00", "1.00", "1.00", "1.00", "1.00", "1.00")
    with _cliente(_RepositorioDashboardFalso(linhas_sof=[linha, dict(linha)])) as cliente:
        resp = cliente.get("/v1/dashboard/kpis?ano_execucao=2029&mes_referencia=3")
    assert resp.status_code == 500
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo = resp.json()
    assert corpo["title"] == "Dados inconsistentes na fonte"
    assert "'34'" in corpo["detail"] and "03/2029" in corpo["detail"]


# --- Árvore de dotações ---------------------------------------------------------------------


def test_arvore_da_fonte_dotacao_agrupa_pa_e_natureza() -> None:
    repositorio = _RepositorioDashboardFalso(
        arvore=[
            _linha_arvore(
                "2100", "Administração", "33903900", 2, "100.00", "93.415", "0", "0", "6.585"
            ),
            _linha_arvore(
                "2100", "Administração", "33903000", 1, "0.00", "5.00", "5.00", "5.00", "0"
            ),
            _linha_arvore("9025", f"E1 - Projeto {_CPF}", "33503900", 1, "0", "0", "0", "0", "0"),
        ]
    )
    with _cliente(repositorio) as cliente:
        resp = cliente.get(
            "/v1/dashboard/dotacoes-arvore?ano_execucao=2030&cod_projeto_atividade=9025"
            "&cod_projeto_atividade=2100"
        )
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["fonte"] == "dotacao"
    assert corpo["disponivel"] is True
    assert corpo["motivo"] is None
    adm, emenda = corpo["projetos_atividades"]
    assert adm["cod_projeto_atividade"] == "2100"
    assert adm["quantidade_dotacoes"] == 3
    assert adm["orcado_atualizado"] == "100.00"
    assert adm["empenhado"] == "98.42"  # 93.415 + 5.00, arredondado só na saída
    assert adm["percentual_execucao"] == "98.42"
    assert [n["cod_cta_desp_sof"] for n in adm["naturezas"]] == ["33903000", "33903900"]
    sem_orcado, servicos = adm["naturezas"]
    assert sem_orcado["percentual_execucao"] is None
    assert servicos["percentual_execucao"] == "93.42"
    assert servicos["desc_natureza"] == "Natureza 33903900"
    assert emenda["desc_projeto_atividade"] == "E1 - Projeto [CPF protegido]"
    assert emenda["percentual_execucao"] is None
    [(nome, argumentos)] = repositorio.chamadas
    assert nome == "arvore_dotacao"
    assert argumentos["cod_projeto_atividade"] == ("2100", "9025")


def test_arvore_da_fonte_despesa_sof_nao_esta_disponivel() -> None:
    repositorio = _RepositorioDashboardFalso()
    with _cliente(repositorio) as cliente:
        resp = cliente.get("/v1/dashboard/dotacoes-arvore?ano_execucao=2029&mes_referencia=1")
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["fonte"] == "despesa_sof"
    assert corpo["disponivel"] is False
    assert corpo["motivo"] == MOTIVO_SEM_ARVORE_DESPESA_SOF
    assert corpo["projetos_atividades"] == []
    assert repositorio.chamadas == []


def test_textos_de_fonte_saem_sem_cpf() -> None:
    with _cliente(_RepositorioDashboardFalso()) as cliente:
        texto = cliente.get("/v1/dashboard/filtros").text
    assert _CPF not in texto
    assert "Fulano [CPF protegido]" in texto


# --- Filtros inválidos ----------------------------------------------------------------------


@pytest.mark.parametrize("rota", ["/v1/dashboard/kpis", "/v1/dashboard/dotacoes-arvore"])
@pytest.mark.parametrize(
    ("consulta", "parametro"),
    [
        ("ano_execucao=2030&mes_referencia=5", "mes_referencia"),  # fonte dotacao: sem mês
        ("ano_execucao=2029", "mes_referencia"),  # fonte despesa_sof: mês obrigatório
        ("ano_execucao=2029&mes_referencia=7", "mes_referencia"),  # mês sem dados
        ("ano_execucao=2029&mes_referencia=1&cod_projeto_atividade=2100", "cod_projeto_atividade"),
        ("ano_execucao=2031", "ano_execucao"),  # ano sem dados
        ("mes_referencia=1", "ano_execucao"),  # ano ausente
        ("ano_execucao=dois-mil", "ano_execucao"),
        ("ano_execucao=2030&mes_referencia=13", "mes_referencia"),
        ("ano_execucao=2030&cod_orgao=3%274", "cod_orgao"),
        ("ano_execucao=2030&orgao=34", "orgao"),  # parâmetro desconhecido
        ("ano_execucao=2030&ano_execucao=2029", "ano_execucao"),  # valor único repetido
    ],
)
def test_filtros_invalidos_respondem_422_problem_json(
    rota: str, consulta: str, parametro: str
) -> None:
    with _cliente(_RepositorioDashboardFalso()) as cliente:
        resp = cliente.get(f"{rota}?{consulta}")
    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo = resp.json()
    assert corpo["status"] == 422
    assert corpo["instance"] == rota
    assert parametro in {erro["loc"][1] for erro in corpo["erros"]}


def test_filtros_recusa_parametro() -> None:
    with _cliente(_RepositorioDashboardFalso()) as cliente:
        resp = cliente.get("/v1/dashboard/filtros?ano_execucao=2030")
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)


# --- Composição -----------------------------------------------------------------------------


def test_sem_credencial_de_leitura_o_dashboard_responde_503() -> None:
    with TestClient(create_app(cfg=Configuracao(_env_file=None))) as cliente:
        resp = cliente.get("/v1/dashboard/filtros")
    assert resp.status_code == 503
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    assert "SMDHC_DB_LEITURA_SENHA" in resp.json()["detail"]


def test_bootstrap_liga_o_dashboard_ao_pool_de_leitura() -> None:
    cfg = Configuracao(
        _env_file=None,
        db_host="banco-ficticio.test",
        db_nome="banco_ficticio",
        db_leitura_usuario="usuario_leitura_ficticio",
        db_leitura_senha=SecretStr("senha-leitura-ficticia"),
    )
    contexto = criar_contexto_api(cfg)
    try:
        assert isinstance(contexto.servico_dashboard, ServicoDashboardPadrao)
        assert isinstance(contexto.servico_dashboard, ServicoDashboard)
        assert "senha-leitura-ficticia" not in repr(contexto.servico_dashboard)
    finally:
        contexto.fechar()


# --- SQL ------------------------------------------------------------------------------------


def _consultas() -> list[Select[Any]]:
    filtros: dict[str, Any] = {
        "ano_execucao": 2030,
        "mes_referencia": 5,
        "cod_orgao": ["34", "90"],
        "cod_projeto_atividade": ["2100"],
    }
    return [
        consulta_competencias_dotacao(),
        consulta_competencias_dotacao(2030),
        consulta_meses_despesa_sof(),
        consulta_meses_despesa_sof(2029),
        consulta_orgaos_dotacao(),
        consulta_projetos_atividades_dotacao(),
        consulta_orgaos_despesa_sof(),
        consulta_totais_dotacao(**filtros),
        consulta_arvore_dotacao(**filtros),
        consulta_linhas_despesa_sof(ano=2029, mes=3, cod_orgao=["08"]),
    ]


@pytest.mark.parametrize("indice", range(10))
def test_sql_compilado_so_le_views_de_api_smdhc(indice: int) -> None:
    sql, params = compilar(_consultas()[indice])
    assert "dw_smdhc" not in sql
    assert "api_smdhc.vw_" in sql
    assert "%(" in sql or not params
    for valor in params.values():
        assert repr(valor) not in sql


def test_sql_dos_filtros_vira_in_e_soma_no_banco() -> None:
    sql, params = compilar(
        consulta_totais_dotacao(
            ano_execucao=2030, mes_referencia=5, cod_orgao=["34", "90"], cod_projeto_atividade=[]
        )
    )
    assert "api_smdhc.vw_dotacao_atual.cod_orgao IN (%(cod_orgao_1_1)s, %(cod_orgao_1_2)s)" in sql
    assert "cod_projeto_atividade IN" not in sql
    assert "GROUP BY api_smdhc.vw_dotacao_atual.cod_orgao" in sql
    assert "sum(api_smdhc.vw_dotacao_atual.vl_saldo_dotacao)" in sql
    assert params["ano_execucao_1"] == 2030
    assert params["mes_referencia_1"] == 5

    sql_sof, _ = compilar(consulta_linhas_despesa_sof(ano=2029, mes=3, cod_orgao=[]))
    assert "LEFT OUTER JOIN" in sql_sof
    assert "api_smdhc.vw_catalogo_orgao_unidade" in sql_sof


def test_repositorio_psycopg_le_pelo_pool_e_devolve_dicionarios() -> None:
    pool = MagicMock(spec=PoolConexoes)
    pool.name = "smdhc-leitura"
    conexao = MagicMock(spec=Connection)
    cursor = MagicMock()
    conexao.cursor.return_value.__enter__.return_value = cursor
    pool.getconn.return_value = conexao
    cursor.fetchall.return_value = [(2030, 5, date(2030, 6, 2), 7)]
    repositorio = RepositorioDashboardPsycopg(pool)

    assert repositorio.competencias_dotacao(2030) == [
        {
            "ano_execucao": 2030,
            "mes_referencia": 5,
            "data_extracao_fonte": date(2030, 6, 2),
            "quantidade": 7,
        }
    ]
    conexao.rollback.assert_called_once()
    pool.putconn.assert_called_once_with(conexao)

    cursor.fetchall.return_value = []
    repositorio.meses_despesa_sof()
    repositorio.orgaos_dotacao()
    repositorio.projetos_atividades_dotacao()
    repositorio.orgaos_despesa_sof()
    repositorio.totais_dotacao(
        ano_execucao=2030, mes_referencia=5, cod_orgao=["34"], cod_projeto_atividade=["2100"]
    )
    repositorio.arvore_dotacao(
        ano_execucao=2030, mes_referencia=5, cod_orgao=[], cod_projeto_atividade=[]
    )
    repositorio.linhas_despesa_sof(ano=2029, mes=3, cod_orgao=["08"])
    executados = [chamada.args[0] for chamada in cursor.execute.call_args_list]
    assert len(executados) == 8
    assert all("dw_smdhc" not in sql and "api_smdhc.vw_" in sql for sql in executados)
    assert pool.putconn.call_count == 8
    assert repr(repositorio) == "RepositorioDashboardPsycopg(pool='smdhc-leitura')"
