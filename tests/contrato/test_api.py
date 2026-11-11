"""Testes de contrato dos serviços, ``bootstrap`` e API HTTP FastAPI (Task 11)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import Numeric

from smdhc_etl.api.app import create_app
from smdhc_etl.api.dependencias import obter_operador
from smdhc_etl.api.esquemas import (
    ESQUEMAS_VIEWS,
    MEDIA_TYPE_PROBLEMA,
    MODELOS_LINHA_VIEW,
    MODELOS_PAGINA_VIEW,
)
from smdhc_etl.api.rotas import views as rotas_views
from smdhc_etl.bootstrap import (
    ContextoApi,
    criar_contexto_api,
    criar_contexto_etl,
)
from smdhc_etl.config import Configuracao
from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.services.cadastro_contratos import (
    ComandoCadastroContrato,
    Operador,
    ServicoCadastroContratos,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.services.leitura import (
    ConsultaView,
    DescricaoView,
    PaginaView,
    ServicoLeitura,
    ServicoLeituraPadrao,
    descrever_views_catalogo,
)


@dataclass
class _PoolFalso:
    """Pool falso para verificar chamadas de ``open(wait=False)`` e ``close()`` no ``lifespan``."""

    eventos: list[tuple[str, bool | None]] = field(default_factory=list)

    def open(self, wait: bool = False, timeout: float = 30.0) -> None:
        _ = timeout
        self.eventos.append(("open", wait))

    def close(self, timeout: float = 5.0) -> None:
        _ = timeout
        self.eventos.append(("close", None))


@dataclass
class _ServicoLeituraFalso:
    """Implementação em memória de ``ServicoLeitura`` para testar rotas sem banco."""

    itens_por_recurso: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    erro_conexao: Exception | None = None
    levantar_nao_implementado: bool = True
    consultas_recebidas: list[tuple[str, ConsultaView]] = field(default_factory=list)

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        self.consultas_recebidas.append((recurso, consulta))
        if self.levantar_nao_implementado:
            raise NotImplementedError(f"leitura de {recurso} ainda é stub")
        itens = self.itens_por_recurso.get(recurso, [])
        total = len(itens) if consulta.incluir_total else None
        return PaginaView(
            recurso=recurso,
            itens=itens,
            limite=consulta.limite,
            deslocamento=consulta.deslocamento,
            total=total,
        )

    def descrever(self) -> list[DescricaoView]:
        return descrever_views_catalogo()

    def verificar_conexao(self) -> None:
        if self.erro_conexao is not None:
            raise self.erro_conexao


def _criar_contexto_falso(
    *,
    servico: _ServicoLeituraFalso | None = None,
    pool: _PoolFalso | None = None,
) -> ContextoApi:
    cfg = Configuracao(_env_file=None)
    return ContextoApi(
        cfg=cfg,
        servico_leitura=servico if servico is not None else _ServicoLeituraFalso(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
        pool_leitura=pool,
    )


def test_servicos_satisfazem_protocolos() -> None:
    ctx_api = criar_contexto_api(Configuracao(_env_file=None))
    assert isinstance(ctx_api.servico_leitura, ServicoLeitura)
    assert isinstance(ctx_api.servico_leitura, ServicoLeituraPadrao)

    ctx_etl = criar_contexto_etl(Configuracao(_env_file=None))
    assert isinstance(ctx_etl.servico_cadastro, ServicoCadastroContratos)
    assert isinstance(ctx_etl.servico_cadastro, ServicoCadastroContratosPadrao)

    comando = ComandoCadastroContrato(
        ano_contrato=2026,
        nk_contrato="2026-01-001",
        cod_empresa="01",
        cod_orgao="34",
        data_assinatura=date(2026, 2, 1),
        val_original_contrato=Decimal("1500.00"),
    )
    with pytest.raises(NotImplementedError):
        ctx_etl.servico_cadastro.aplicar(comando, ctx_api.operador_local)


def test_bootstrap_contexto_etl_conecta_todos_os_28_endpoints_em_escopo() -> None:
    cfg = Configuracao(
        _env_file=None,
        db_escrita_senha=SecretStr("senha-escrita-ficticia"),
        db_leitura_senha=SecretStr("senha-leitura-ficticia"),
    )
    ctx_etl = criar_contexto_etl(cfg)
    try:
        esperados = {ep for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1}
        assert set(ctx_etl.pipelines) == esperados
        assert len(ctx_etl.pipelines) == 28
        for ep in esperados:
            pipeline = ctx_etl.obter_pipeline(ep)
            assert ep in pipeline.endpoints
        assert "senha-escrita-ficticia" not in repr(ctx_etl.pool_escrita)
        assert "senha-leitura-ficticia" not in repr(ctx_etl.pool_leitura)
    finally:
        ctx_etl.fechar()


def test_lifespan_abre_pool_com_wait_false_e_fecha_ao_sair() -> None:
    pool = _PoolFalso()
    ctx = _criar_contexto_falso(pool=pool)
    app = create_app(contexto=ctx)
    assert pool.eventos == []
    with TestClient(app) as client:
        assert pool.eventos == [("open", False)]
        resp = client.get("/saude")
        assert resp.status_code == 200
    assert pool.eventos == [("open", False), ("close", None)]


def test_saude_e_saude_banco() -> None:
    servico_ok = _ServicoLeituraFalso(erro_conexao=None)
    with TestClient(create_app(contexto=_criar_contexto_falso(servico=servico_ok))) as client:
        resp_saude = client.get("/saude")
        assert resp_saude.status_code == 200
        assert resp_saude.json()["status"] == "ok"
        assert resp_saude.json()["servico"] == "smdhc-etl"

        resp_banco_ok = client.get("/saude/banco")
        assert resp_banco_ok.status_code == 200
        assert resp_banco_ok.json() == {"status": "ok", "banco": "conectado"}

    servico_falho = _ServicoLeituraFalso(erro_conexao=RuntimeError("túnel SSH desligado"))
    with TestClient(create_app(contexto=_criar_contexto_falso(servico=servico_falho))) as client:
        resp_503 = client.get("/saude/banco")
        assert resp_503.status_code == 503
        assert resp_503.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
        corpo = resp_503.json()
        assert corpo["status"] == 503
        assert corpo["title"] == "Banco de dados indisponível"
        assert corpo["instance"] == "/saude/banco"


def test_openapi_contem_as_22_rotas_de_views_e_nenhum_metodo_de_escrita() -> None:
    app = create_app(contexto=_criar_contexto_falso())
    openapi = app.openapi()
    paths = openapi["paths"]

    recursos_esperados = {f"/v1/{v.recurso}" for v in VIEWS_API.values()}
    assert len(recursos_esperados) == 22
    assert "/v1/views" in paths
    assert "/saude" in paths
    assert "/saude/banco" in paths
    assert recursos_esperados <= set(paths)

    metodos_proibidos = {"post", "put", "patch", "delete"}
    for caminho, operacoes in paths.items():
        metodos = set(operacoes.keys())
        assert metodos.isdisjoint(metodos_proibidos), f"{caminho} expõe {metodos}"
        assert "get" in metodos


def test_todas_as_rotas_v1_dependem_de_obter_operador() -> None:
    rotas_v1 = [rota for rota in rotas_views.router.routes if isinstance(rota, APIRoute)]
    assert len(rotas_v1) == 23  # /v1/views + 22 views
    for rota in rotas_v1:
        chamadas = {dep.call for dep in rota.dependant.dependencies}
        assert obter_operador in chamadas, f"Rota {rota.path} não depende de obter_operador"


def test_colunas_numeric_aparecem_como_string_no_openapi_e_na_serializacao() -> None:
    app = create_app(contexto=_criar_contexto_falso())
    schemas = app.openapi()["components"]["schemas"]

    for view in VIEWS_API.values():
        esquema = ESQUEMAS_VIEWS[view.recurso]
        assert view.recurso in MODELOS_LINHA_VIEW
        assert view.recurso in MODELOS_PAGINA_VIEW
        nome_schema_linha = esquema.modelo_linha.__name__
        propriedades = schemas[nome_schema_linha]["properties"]
        assert set(propriedades) == set(view.colunas)

        for coluna in view.tabela_sa.columns:
            prop = propriedades[coluna.name]
            tipos_json = {ramo.get("type") for ramo in prop.get("anyOf", [prop]) if "type" in ramo}
            if isinstance(coluna.type, Numeric):
                assert tipos_json == {"string", "null"}, (
                    f"{view.nome}.{coluna.name} deveria ser string|null no OpenAPI, mas veio {prop}"
                )

    # Verifica serialização em tempo de execução e rejeição de float.
    modelo_dotacao = MODELOS_LINHA_VIEW["dotacao_atual"]
    instancia = modelo_dotacao.model_validate(
        {"sk_fato_dotacao_sof": 1, "vl_orcado_ano": Decimal("1234.5")}
    )
    dump = instancia.model_dump()
    assert dump["vl_orcado_ano"] == "1234.50"
    assert isinstance(dump["vl_orcado_ano"], str)

    with pytest.raises(ValidationError):
        modelo_dotacao.model_validate({"vl_orcado_ano": 1234.5})


def test_get_v1_views_lista_as_22_views() -> None:
    with TestClient(create_app(contexto=_criar_contexto_falso())) as client:
        resp = client.get("/v1/views")
        assert resp.status_code == 200
        dados = resp.json()
        assert len(dados) == 22
        assert [item["nome"] for item in dados] == list(VIEWS_API)


def test_get_v1_dotacao_atual_retorna_501_problem_json_no_stub() -> None:
    with TestClient(create_app(contexto=_criar_contexto_falso())) as client:
        resp = client.get("/v1/dotacao_atual?ano_exercicio=2026&limite=10")
        assert resp.status_code == 501
        assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
        corpo = resp.json()
        assert corpo["status"] == 501
        assert corpo["title"] == "Não implementado nesta fase"
        assert corpo["instance"] == "/v1/dotacao_atual"


def test_get_v1_dotacao_atual_com_contexto_falso_serializa_decimal_como_string() -> None:
    servico = _ServicoLeituraFalso(
        levantar_nao_implementado=False,
        itens_por_recurso={
            "dotacao_atual": [
                {
                    "sk_fato_dotacao_sof": 42,
                    "cod_origem_dado": "PAINEL",
                    "ano_exercicio": 2026,
                    "vl_orcado_ano": Decimal("98765.40"),
                }
            ]
        },
    )
    with TestClient(create_app(contexto=_criar_contexto_falso(servico=servico))) as client:
        resp = client.get(
            "/v1/dotacao_atual?ano_exercicio=2026&ordenar_por=-ano_execucao&incluir_total=true"
        )
        assert resp.status_code == 200
        corpo = resp.json()
        assert corpo["recurso"] == "dotacao_atual"
        assert corpo["total"] == 1
        assert corpo["itens"][0]["sk_fato_dotacao_sof"] == 42
        assert corpo["itens"][0]["vl_orcado_ano"] == "98765.40"


@pytest.mark.parametrize(
    "query_string",
    [
        "filtro_inexistente=1",
        "vl_orcado_ano=100.00",
        "limite=1001",
        "limite=0",
        "deslocamento=-1",
        "ordenar_por=coluna_inexistente",
        "ordenar_por=-",
    ],
)
def test_filtros_invalidos_e_limite_acima_de_1000_retornam_422_problem_json(
    query_string: str,
) -> None:
    with TestClient(create_app(contexto=_criar_contexto_falso())) as client:
        resp = client.get(f"/v1/dotacao_atual?{query_string}")
        assert resp.status_code == 422
        assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
        corpo = resp.json()
        assert corpo["status"] == 422
        assert corpo["instance"] == "/v1/dotacao_atual"
        assert corpo.get("erros")
