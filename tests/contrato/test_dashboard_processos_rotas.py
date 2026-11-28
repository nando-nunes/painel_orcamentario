"""Rotas ``/v1/dashboard/processos*`` (Processo SEI), sem banco.

- As duas rotas só têm ``GET`` e dependem de ``obter_operador``.
- O OpenAPI documenta 404 (detalhe), 422 e 503 como ``application/problem+json``.
- ``q`` curta, parâmetro inválido e ``cod_processo`` fora do formato respondem 422; processo
  ausente responde 404; catálogo indisponível ou sem credencial responde 503.
- **Property 15**: somente leitura e só ``api_smdhc``. O SQL compilado de cada ``consulta_*`` só
  referencia views do schema ``api_smdhc`` e leva os valores como parâmetro.

``tests/contrato/test_api.py`` não é alterado por esta feature.
"""

from __future__ import annotations

import inspect
import os
import re
import socket
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from psycopg import Connection
from pydantic import SecretStr
from sqlalchemy.sql import Select

from smdhc_etl.api.app import create_app
from smdhc_etl.api.dependencias import obter_operador
from smdhc_etl.api.esquemas import MEDIA_TYPE_PROBLEMA
from smdhc_etl.api.rotas import dashboard as rotas_dashboard
from smdhc_etl.bootstrap import ContextoApi, criar_contexto_api
from smdhc_etl.config import Configuracao
from smdhc_etl.db.repositorios import dashboard as repositorio_dashboard
from smdhc_etl.db.repositorios.dashboard import (
    COLUNAS_CATALOGO_EMPENHO,
    RepositorioDashboardPsycopg,
    RepositorioProcessos,
    RepositorioProcessosPsycopg,
    consulta_arvore_dotacao,
    consulta_competencias_dotacao,
    consulta_compromissos_processo,
    consulta_contratos_por_cnpj,
    consulta_contratos_processo,
    consulta_empenhos_catalogo,
    consulta_linhas_despesa_sof,
    consulta_liquidacoes_processo,
    consulta_meses_despesa_sof,
    consulta_orgaos_despesa_sof,
    consulta_orgaos_dotacao,
    consulta_projetos_atividades_dotacao,
    consulta_reservas_processo,
    consulta_totais_dotacao,
)
from smdhc_etl.db.sql import compilar
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ConsultaProcessos, ServicoDashboardPadrao
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

COD_PROCESSO = "6074202600047317"
CNPJ_FORNECEDOR = "12345678000195"
COD_AUSENTE = "1111111111111111"
SEM_PROCESSO = "000000000000"

_ROTAS_PROCESSOS = {"/v1/dashboard/processos", "/v1/dashboard/processos/{cod_processo}"}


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


def _linha_empenho(**sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``vw_empenho_atual`` com as colunas do catálogo."""
    base: dict[str, Any] = {
        "ano_empenho": 2026,
        "cod_empenho": 1,
        "data_emissao": date(2026, 3, 1),
        "num_reserva": None,
        "cod_processo": COD_PROCESSO,
        "cod_origem_dado": "PAINEL",
        "cod_orgao": "10",
        "desc_orgao": "Secretaria A",
        "desc_unidade": "Unidade A",
        "cod_projeto_atividade": "2001",
        "desc_projeto_atividade": "Atividade",
        "cod_elemento": "33903900",
        "desc_elemento": "Serviços",
        "desc_politica": "Política",
        "is_emenda_parlamentar": False,
        "cnpj_credor": "12345678000199",
        "credor_exibicao": "Instituto Ação",
        "objeto": None,
        "val_total_empenhado": Decimal("100.00"),
        "val_anulado_empenho": Decimal("10.00"),
        "val_empenhado_liquido": None,
        "val_liquidado": Decimal("50.00"),
        "val_liquidado_restos": None,
        "val_pago_exercicio": Decimal("20.00"),
        "val_pago_restos": None,
    }
    base.update(sobrescritas)
    assert set(base) == set(COLUNAS_CATALOGO_EMPENHO)
    return base


@dataclass
class _RepositorioProcessosFalso:
    """``RepositorioProcessos`` em memória; ``erro_catalogo`` simula a carga que falha."""

    empenhos: list[dict[str, Any]] = field(default_factory=lambda: [_linha_empenho()])
    erro_catalogo: Exception | None = None

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        if self.erro_catalogo is not None:
            raise self.erro_catalogo
        return list(self.empenhos)

    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]:
        return []

    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]:
        return []

    def liquidacoes_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return []

    def compromissos_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return []


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que as rotas de processos não usam; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"as rotas de processos não deveriam chamar {nome}")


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


def _como_repositorio(repositorio: _RepositorioProcessosFalso) -> RepositorioProcessos:
    return repositorio


@contextmanager
def _cliente(repositorio: _RepositorioProcessosFalso) -> Iterator[TestClient]:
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


def _contexto_sem_dashboard() -> ContextoApi:
    return ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
    )


def _conferir_problema(resp: Any, status: int) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo: dict[str, Any] = resp.json()
    assert corpo["status"] == status
    return corpo


# --- Rotas e OpenAPI ------------------------------------------------------------------------


def test_rotas_de_processos_sao_so_get_e_dependem_de_obter_operador() -> None:
    paths = create_app(contexto=_contexto_sem_dashboard()).openapi()["paths"]
    assert set(paths) >= _ROTAS_PROCESSOS
    for caminho in _ROTAS_PROCESSOS:
        assert set(paths[caminho]) == {"get"}, f"{caminho} expõe {set(paths[caminho])}"

    rotas = [
        r
        for r in rotas_dashboard.router.routes
        if isinstance(r, APIRoute) and r.path in _ROTAS_PROCESSOS
    ]
    assert {r.path for r in rotas} == _ROTAS_PROCESSOS
    for rota in rotas:
        assert rota.methods == {"GET"}
        chamadas = {dep.call for dep in rota.dependant.dependencies}
        assert obter_operador in chamadas, f"Rota {rota.path} não depende de obter_operador"


@pytest.mark.parametrize(
    ("caminho", "status_documentados"),
    [
        ("/v1/dashboard/processos", {"422", "503"}),
        ("/v1/dashboard/processos/{cod_processo}", {"404", "422", "503"}),
    ],
)
def test_openapi_documenta_404_422_e_503_como_problem_json(
    caminho: str, status_documentados: set[str]
) -> None:
    respostas = create_app(contexto=_contexto_sem_dashboard()).openapi()["paths"][caminho]["get"][
        "responses"
    ]
    assert status_documentados <= set(respostas)
    for status in status_documentados:
        assert "application/problem+json" in respostas[status]["content"], f"{caminho} {status}"


# --- 422 ------------------------------------------------------------------------------------


@pytest.mark.parametrize("q", ["ab", "12", "1.2", " a ", "-/-"])
def test_q_curta_responde_422_problem_json(q: str) -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        resp = cliente.get("/v1/dashboard/processos", params={"q": q})
    corpo = _conferir_problema(resp, 422)
    assert any(erro["loc"][-1] == "q" for erro in corpo["erros"]), corpo


def test_q_curta_nao_paga_a_carga_do_catalogo() -> None:
    repositorio = _RepositorioProcessosFalso(erro_catalogo=AssertionError("não deveria carregar"))
    with _cliente(repositorio) as cliente:
        resp = cliente.get("/v1/dashboard/processos?q=ab")
    _conferir_problema(resp, 422)


@pytest.mark.parametrize(
    "consulta",
    ["limite=0", "limite=51", "limite=x", "q=abc&q=def", "limite=1&limite=2", "ano=2026"],
)
def test_parametros_invalidos_da_busca_respondem_422(consulta: str) -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        resp = cliente.get(f"/v1/dashboard/processos?{consulta}")
    _conferir_problema(resp, 422)


@pytest.mark.parametrize(
    "cod_processo",
    ["123", "607420260004731", "60742026000473171", "607420260004731X", "abcdefghijklmnop"],
)
@pytest.mark.parametrize("rota", ["/v1/dashboard/processos/"])
def test_cod_processo_fora_do_formato_responde_422(rota: str, cod_processo: str) -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        resp = cliente.get(f"{rota}{cod_processo}")
    corpo = _conferir_problema(resp, 422)
    assert any("cod_processo" in erro["loc"] for erro in corpo["erros"]), corpo


@pytest.mark.parametrize(
    "consulta",
    [
        "ano_empenho=1999",
        "ano_empenho=2101",
        "limite_empenhos=0",
        "limite_empenhos=501",
        "deslocamento_empenhos=-1",
        "q=abc",
        "ano_empenho=2026&ano_empenho=2025",
    ],
)
def test_parametros_invalidos_do_detalhe_respondem_422(consulta: str) -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        resp = cliente.get(f"/v1/dashboard/processos/{COD_PROCESSO}?{consulta}")
    _conferir_problema(resp, 422)


def test_ano_empenho_que_o_processo_nao_tem_responde_422_com_os_anos_validos() -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        resp = cliente.get(f"/v1/dashboard/processos/{COD_PROCESSO}?ano_empenho=2024")
    corpo = _conferir_problema(resp, 422)
    assert any(
        erro["loc"][-1] == "ano_empenho" and "2026" in erro["msg"] for erro in corpo["erros"]
    ), corpo


# --- 404 ------------------------------------------------------------------------------------


@pytest.mark.parametrize("cod_processo", [COD_AUSENTE, "0000000000000000"])
def test_processo_ausente_do_catalogo_responde_404(cod_processo: str) -> None:
    repositorio = _RepositorioProcessosFalso(
        empenhos=[_linha_empenho(), _linha_empenho(cod_processo=SEM_PROCESSO, cod_empenho=2)]
    )
    with _cliente(repositorio) as cliente:
        resp = cliente.get(f"/v1/dashboard/processos/{cod_processo}")
    corpo = _conferir_problema(resp, 404)
    assert corpo["title"] == "Processo não encontrado"
    assert corpo["instance"] == f"/v1/dashboard/processos/{cod_processo}"


# --- 503 ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "caminho", ["/v1/dashboard/processos", f"/v1/dashboard/processos/{COD_PROCESSO}"]
)
def test_catalogo_indisponivel_responde_503_sem_vazar_a_causa(caminho: str) -> None:
    causa = RuntimeError("select * from api_smdhc.vw_empenho_atual: canceling statement")
    with _cliente(_RepositorioProcessosFalso(erro_catalogo=causa)) as cliente:
        resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 503)
    assert corpo["title"] == "Catálogo de processos indisponível"
    assert "vw_empenho_atual" not in resp.text
    assert "canceling" not in resp.text


def test_falha_da_carga_nao_fica_guardada() -> None:
    repositorio = _RepositorioProcessosFalso(erro_catalogo=RuntimeError("banco fora"))
    with _cliente(repositorio) as cliente:
        _conferir_problema(cliente.get("/v1/dashboard/processos"), 503)
        repositorio.erro_catalogo = None
        assert cliente.get("/v1/dashboard/processos").status_code == 200


@pytest.mark.parametrize(
    "caminho", ["/v1/dashboard/processos", f"/v1/dashboard/processos/{COD_PROCESSO}"]
)
def test_sem_credencial_de_leitura_as_rotas_de_processos_respondem_503(caminho: str) -> None:
    with TestClient(create_app(cfg=Configuracao(_env_file=None))) as cliente:
        resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 503)
    assert "SMDHC_DB_LEITURA_SENHA" in corpo["detail"]


# --- 200 (fumaça) ---------------------------------------------------------------------------


def test_busca_e_detalhe_respondem_200_com_dinheiro_como_texto() -> None:
    with _cliente(_RepositorioProcessosFalso()) as cliente:
        busca = cliente.get("/v1/dashboard/processos", params={"q": "6074.2026/0004731-7"})
        detalhe = cliente.get(f"/v1/dashboard/processos/{COD_PROCESSO}")
    assert busca.status_code == 200, busca.text
    [item] = busca.json()["itens"]
    assert item["cod_processo"] == COD_PROCESSO
    assert item["correspondencia"] == "numero_exato"
    assert busca.json()["catalogo"]["total_processos"] == 1

    assert detalhe.status_code == 200, detalhe.text
    corpo = detalhe.json()
    assert corpo["ano_selecionado"] == 2026
    assert corpo["resumo"]["total_empenhado"] == "100.00"
    assert corpo["resumo"]["empenhado_liquido"] == "90.00"


# --- Property 15: somente leitura e só api_smdhc --------------------------------------------

_CODIGOS = st.lists(
    st.from_regex(r"[0-9]{16}", fullmatch=True)
    | st.from_regex(r"[0-9]{4}\.[0-9]{4}/[0-9]{7}-[0-9]", fullmatch=True),
    min_size=1,
    max_size=2,
    unique=True,
)
_ANOS = st.integers(min_value=2000, max_value=2100)
_LIMITES = st.integers(min_value=1, max_value=500)


def _consultas_de_processos(
    codigos: Sequence[str], ano: int, limite: int
) -> dict[str, Select[Any]]:
    return {
        "consulta_empenhos_catalogo": consulta_empenhos_catalogo(),
        "consulta_reservas_processo": consulta_reservas_processo(codigos),
        "consulta_contratos_processo": consulta_contratos_processo(codigos, limite),
        "consulta_liquidacoes_processo": consulta_liquidacoes_processo(
            codigos, ano_empenho=ano, limite=limite
        ),
        "consulta_compromissos_processo": consulta_compromissos_processo(
            codigos, ano_empenho=ano, limite=limite
        ),
    }


def _consultas_de_fornecedores(cnpj: str, limite: int) -> dict[str, Select[Any]]:
    return {"consulta_contratos_por_cnpj": consulta_contratos_por_cnpj(cnpj, limite=limite)}


def _consultas_da_etapa_5() -> dict[str, Select[Any]]:
    filtros: dict[str, Any] = {
        "ano_execucao": 2030,
        "mes_referencia": 5,
        "cod_orgao": ["34", "90"],
        "cod_projeto_atividade": ["2100"],
    }
    return {
        "consulta_competencias_dotacao": consulta_competencias_dotacao(2030),
        "consulta_meses_despesa_sof": consulta_meses_despesa_sof(2029),
        "consulta_orgaos_dotacao": consulta_orgaos_dotacao(),
        "consulta_projetos_atividades_dotacao": consulta_projetos_atividades_dotacao(),
        "consulta_orgaos_despesa_sof": consulta_orgaos_despesa_sof(),
        "consulta_totais_dotacao": consulta_totais_dotacao(**filtros),
        "consulta_arvore_dotacao": consulta_arvore_dotacao(**filtros),
        "consulta_linhas_despesa_sof": consulta_linhas_despesa_sof(
            ano=2029, mes=3, cod_orgao=["08"]
        ),
    }


def _conferir_so_api_smdhc(nome: str, sql: str) -> None:
    assert "dw_smdhc" not in sql, nome
    assert sql.lstrip().upper().startswith("SELECT"), nome
    schemas = set(re.findall(r"\b(\w+)\.vw_\w+", sql))
    assert schemas == {"api_smdhc"}, f"{nome}: {schemas}"
    # Toda tabela citada depois de FROM ou JOIN é uma view de api_smdhc.
    referenciadas = re.findall(r"\b(?:FROM|JOIN)\s+([\w.]+)", sql)
    assert referenciadas, nome
    assert all(r.startswith("api_smdhc.vw_") for r in referenciadas), f"{nome}: {referenciadas}"


def test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao() -> None:
    existentes = {
        nome
        for nome, _ in inspect.getmembers(repositorio_dashboard, inspect.isfunction)
        if nome.startswith("consulta_")
    }
    cobertas = (
        set(_consultas_da_etapa_5())
        | set(_consultas_de_processos([COD_PROCESSO], 2026, 10))
        | set(_consultas_de_fornecedores(CNPJ_FORNECEDOR, 10))
    )
    assert existentes == cobertas


@pytest.mark.parametrize(
    "construir",
    [lambda: _consultas_da_etapa_5(), lambda: _consultas_de_processos([COD_PROCESSO], 2026, 10)],
    ids=["etapa_5", "processos"],
)
def test_consultas_exemplares_so_leem_views_de_api_smdhc(
    construir: Callable[[], dict[str, Select[Any]]],
) -> None:
    for nome, consulta in construir().items():
        sql, _ = compilar(consulta)
        _conferir_so_api_smdhc(nome, sql)


@settings(max_examples=50, deadline=None)
@given(codigos=_CODIGOS, ano=_ANOS, limite=_LIMITES)
def test_property_15_sql_de_processos_so_le_api_smdhc_e_leva_valores_como_parametro(
    codigos: list[str], ano: int, limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 15**"""
    for nome, consulta in _consultas_de_processos(codigos, ano, limite).items():
        sql, params = compilar(consulta)
        _conferir_so_api_smdhc(nome, sql)
        if nome in {"consulta_empenhos_catalogo"}:
            assert not params, nome
            continue
        valores = set(params.values())
        assert set(codigos) <= valores, nome
        assert all(codigo not in sql for codigo in codigos), nome
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE)\b", sql), nome


# --- Composição (bootstrap) -----------------------------------------------------------------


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


def test_bootstrap_liga_o_repositorio_de_processos_ao_pool_de_leitura() -> None:
    with _contexto_api(_cfg_com_leitura()) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert contexto.pool_leitura is not None
        repositorio_processos = servico._repositorio_processos
        assert isinstance(repositorio_processos, RepositorioProcessosPsycopg)
        assert repositorio_processos._pool is contexto.pool_leitura
        assert isinstance(servico._repositorio, RepositorioDashboardPsycopg)
        assert servico._repositorio._pool is contexto.pool_leitura
        assert "senha-leitura-ficticia" not in repr(repositorio_processos)


def test_bootstrap_sem_credencial_de_leitura_deixa_o_servico_dashboard_nulo() -> None:
    with _contexto_api(Configuracao(_env_file=None)) as contexto:
        assert contexto.pool_leitura is None
        assert contexto.servico_dashboard is None


def test_bootstrap_usa_o_ttl_padrao_de_1800_segundos() -> None:
    with _contexto_api(_cfg_com_leitura()) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert contexto.cfg.dashboard_cache_ttl_s == 1800
        assert servico._ttl_cache_s == 1800


def test_bootstrap_passa_o_ttl_configurado_ao_servico() -> None:
    with _contexto_api(_cfg_com_leitura(dashboard_cache_ttl_s=42.5)) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert servico._ttl_cache_s == 42.5
        assert servico._cache_catalogo._ttl_s == 42.5


def test_ttl_da_variavel_de_ambiente_chega_ao_servico(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMDHC_DASHBOARD_CACHE_TTL_S", "90")
    cfg = _cfg_com_leitura()
    assert cfg.dashboard_cache_ttl_s == 90
    with _contexto_api(cfg) as contexto:
        servico = contexto.servico_dashboard
        assert isinstance(servico, ServicoDashboardPadrao)
        assert servico._ttl_cache_s == 90


def test_ttl_do_bootstrap_aparece_na_resposta_do_catalogo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pelo comportamento: o ``catalogo.ttl_s`` da busca vem da configuração (carga em memória)."""
    monkeypatch.setattr(
        RepositorioProcessosPsycopg,
        "empenhos_para_catalogo",
        lambda self: [_linha_empenho()],
    )
    with _contexto_api(_cfg_com_leitura(dashboard_cache_ttl_s=77)) as contexto:
        servico = contexto.servico_dashboard
        assert servico is not None
        resposta = servico.buscar_processos(ConsultaProcessos(q=None, limite=1))
    assert resposta.catalogo.ttl_s == 77
    assert resposta.catalogo.total_processos == 1
