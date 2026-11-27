"""Testes de contrato dos serviços, ``bootstrap`` e API HTTP FastAPI (Task 11)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import Numeric, String, Text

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
from smdhc_etl.db.schema_api import VIEWS_API, EspecView
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.cadastro_contratos import (
    ComandoCadastroContrato,
    Operador,
    ServicoCadastroContratos,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.services.leitura import (
    COLUNAS_DESCRICAO_PROPONENTE,
    COLUNAS_NOME_CREDOR,
    ConsultaView,
    DescricaoView,
    PaginaView,
    ServicoLeitura,
    ServicoLeituraPadrao,
    descrever_views_catalogo,
)
from smdhc_etl.services.painel_cargas import ServicoPainelCargasPadrao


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
    consultas_recebidas: list[tuple[str, ConsultaView]] = field(default_factory=list)

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        self.consultas_recebidas.append((recurso, consulta))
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


def test_servicos_satisfazem_protocolos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SMDHC_DB_ESCRITA_SENHA", raising=False)
    monkeypatch.delenv("SMDHC_DB_LEITURA_SENHA", raising=False)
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
    # Sem SMDHC_DB_ESCRITA_SENHA, a primeira unidade de trabalho recusa a operação (nada conecta).
    with pytest.raises(ErroConfiguracao, match="SMDHC_DB_ESCRITA_SENHA"):
        ctx_etl.servico_cadastro.aplicar(comando, ctx_api.operador_local)


def test_bootstrap_contexto_etl_conecta_todos_os_28_endpoints_em_escopo() -> None:
    cfg = Configuracao(
        _env_file=None,
        db_host="banco-ficticio.test",
        db_nome="banco_ficticio",
        db_escrita_usuario="usuario_escrita_ficticio",
        db_leitura_usuario="usuario_leitura_ficticio",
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

    servico_falho = _ServicoLeituraFalso(erro_conexao=RuntimeError("banco indisponível"))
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


@dataclass
class _RepositorioLeituraFalso:
    """``RepositorioLeitura`` em memória: guarda as chamadas e devolve linhas fixas."""

    linhas: list[dict[str, Any]] = field(default_factory=list)
    chamadas: list[tuple[str, dict[str, Any], list[str], int, int]] = field(default_factory=list)

    def listar(
        self,
        view: EspecView,
        filtros: Mapping[str, Any],
        ordenar_por: Sequence[str],
        limite: int,
        deslocamento: int,
    ) -> list[dict[str, Any]]:
        self.chamadas.append((view.nome, dict(filtros), list(ordenar_por), limite, deslocamento))
        return self.linhas

    def contar(self, view: EspecView, filtros: Mapping[str, Any]) -> int:
        _ = (view, filtros)
        return 41

    def verificar_conexao(self) -> None:
        return None


def test_get_v1_com_servico_padrao_converte_filtros_e_repassa_ordenacao() -> None:
    repositorio = _RepositorioLeituraFalso(
        linhas=[{"sk_fato_dotacao_sof": 1, "ano_exercicio": 2026, "vl_orcado_ano": Decimal("1.5")}]
    )
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(repositorio)
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get(
            "/v1/dotacao_atual?ano_exercicio=2026&ordenar_por=-ano_execucao,cod_orgao"
            "&limite=10&deslocamento=20&incluir_total=true"
        )
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["total"] == 41
    assert corpo["itens"][0]["vl_orcado_ano"] == "1.50"
    [chamada] = repositorio.chamadas
    assert chamada == (
        "vw_dotacao_atual",
        {"ano_exercicio": 2026},
        ["-ano_execucao", "cod_orgao"],
        10,
        20,
    )


def test_get_v1_com_valor_de_filtro_do_tipo_errado_retorna_422() -> None:
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso())
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get("/v1/dotacao_atual?ano_exercicio=dois-mil")
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    assert resp.json()["erros"][0]["loc"] == ["query", "ano_exercicio"]


def test_get_v1_sem_credencial_de_leitura_retorna_503_problem_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SMDHC_DB_LEITURA_SENHA", raising=False)
    cfg = Configuracao(_env_file=None)
    with TestClient(create_app(cfg=cfg)) as client:
        resp = client.get("/v1/dotacao_atual?limite=10")
    assert resp.status_code == 503
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo = resp.json()
    assert corpo["status"] == 503
    assert "SMDHC_DB_LEITURA_SENHA" in corpo["detail"]
    assert corpo["instance"] == "/v1/dotacao_atual"


def test_get_v1_dotacao_atual_com_contexto_falso_serializa_decimal_como_string() -> None:
    servico = _ServicoLeituraFalso(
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


@dataclass
class _ConsultasPainelFalsas:
    cargas: list[dict[str, Any]] = field(default_factory=list)
    tabelas: list[dict[str, Any]] = field(default_factory=list)

    def caminhos_natureza(self, ano: int, nivel: Any) -> list[tuple[str, ...]]:
        _ = (ano, nivel)
        return []

    def dotacoes_do_exercicio(self, ano: int, orgaos: Any) -> list[tuple[str, ...]]:
        _ = (ano, orgaos)
        return []

    def empenhos_da_competencia(self, ano: int, mes: int) -> list[tuple[int, str, int]]:
        _ = (ano, mes)
        return []

    def contratos_do_exercicio(self, ano: int) -> list[tuple[int, str, int]]:
        _ = ano
        return []

    def credores_inferidos(self) -> list[str]:
        return []

    def consultar_status(self, *, id_carga: int | None, ultimas: int) -> list[dict[str, Any]]:
        _ = (id_carga, ultimas)
        return []

    def verificar_banco(self, *, usuario_leitura: str) -> dict[str, Any]:
        _ = usuario_leitura
        return {"ok": True}

    def listar_cargas(self, *, ultimas: int = 200) -> list[dict[str, Any]]:
        return self.cargas[:ultimas]

    def detalhar_carga(self, id_carga: int, *, limite_itens: int = 500) -> dict[str, Any]:
        carga = next((c for c in self.cargas if c["id_carga"] == id_carga), None)
        return {
            "carga": carga,
            "requisicoes": (
                self.listar_requisicoes(id_carga=id_carga, limite=limite_itens) if carga else []
            ),
            "rejeitados": (
                self.listar_erros(id_carga=id_carga, limite=limite_itens) if carga else []
            ),
        }

    def listar_requisicoes(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        _ = limite
        id_ref = id_carga if id_carga is not None else 1
        return [{"id_requisicao": 10, "id_carga": id_ref, "cod_endpoint": "empresas"}]

    def listar_erros(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        _ = limite
        id_ref = id_carga if id_carga is not None else 1
        return [
            {
                "id_erro": 99,
                "id_carga": id_ref,
                "tabela_destino": "d_empresa",
                "categoria_erro": "VALIDACAO_SCHEMA",
                "motivo_erro": "erro sintético",
                "dados_rejeitados": {"codEmpresa": "X"},
            }
        ]

    def contar_tabelas_dw(self) -> list[dict[str, Any]]:
        return self.tabelas


def test_painel_grafico_html_resumo_e_detalhe_de_carga() -> None:
    inicio = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
    fim = datetime(2026, 3, 1, 12, 0, 5, tzinfo=UTC)
    consultas = _ConsultasPainelFalsas(
        cargas=[
            {
                "id_carga": 1,
                "codigo_execucao": "SOF_API:empresas:2026-03:abcd1234",
                "cod_origem_dado": "SOF_API",
                "iniciado_em": inicio,
                "finalizado_em": fim,
                "status": "SUCESSO",
                "tipo_carga": "SNAPSHOT",
                "parametros": {"endpoint": "empresas"},
                "qtd_requisicoes": 1,
                "qtd_linhas_lidas": 10,
                "qtd_linhas_inseridas": 0,
                "qtd_linhas_atualizadas": 10,
                "qtd_linhas_rejeitadas": 0,
                "mensagem_erro": None,
                "qtd_requisicoes_registrada": 1,
                "qtd_requisicoes_ok": 1,
                "qtd_requisicoes_erro": 0,
                "erros_pendentes": 0,
            }
        ],
        tabelas=[{"tabela": "d_empresa", "tipo": "DIMENSAO", "total": 10}],
    )
    ctx = _criar_contexto_falso()
    ctx.servico_painel = ServicoPainelCargasPadrao(consultas)

    with TestClient(create_app(contexto=ctx)) as client:
        resp_raiz = client.get("/", follow_redirects=False)
        assert resp_raiz.status_code == 307
        assert resp_raiz.headers["location"] == "/painel"

        resp_html = client.get("/painel")
        assert resp_html.status_code == 200
        assert "text/html" in resp_html.headers["content-type"]
        assert "Painel de Cargas e Auditoria ETL" in resp_html.text

        resp_resumo = client.get("/painel/api/resumo?ultimas=50")
        assert resp_resumo.status_code == 200
        resumo = resp_resumo.json()
        assert resumo["kpis"]["total_cargas"] == 1
        assert resumo["kpis"]["endpoints_em_escopo"] == 28
        assert resumo["kpis"]["endpoints_executados"] == 1
        assert resumo["cargas"][0]["endpoint"] == "empresas"
        assert resumo["cargas"][0]["competencia"] == "2026-03"
        assert resumo["cargas"][0]["duracao_segundos"] == 5.0
        assert len(resumo["cobertura_endpoints"]) == 28
        assert resumo["tabelas_dw"] == [{"tabela": "d_empresa", "tipo": "DIMENSAO", "total": 10}]

        resp_detalhe = client.get("/painel/api/cargas/1")
        assert resp_detalhe.status_code == 200
        detalhe = resp_detalhe.json()
        assert detalhe["carga"]["id_carga"] == 1
        assert len(detalhe["requisicoes"]) == 1
        assert len(detalhe["rejeitados"]) == 1

        resp_404 = client.get("/painel/api/cargas/999")
        assert resp_404.status_code == 404

        for tipo in ("cargas", "requisicoes", "erros"):
            resp_json = client.get(f"/painel/api/exportar/{tipo}?formato=json&id_carga=1")
            assert resp_json.status_code == 200
            assert "application/json" in resp_json.headers["content-type"]
            assert f'filename="smdhc_{tipo}_carga_1.json"' in resp_json.headers.get(
                "content-disposition", ""
            )
            assert len(resp_json.json()) == 1

            resp_csv = client.get(f"/painel/api/exportar/{tipo}?formato=csv&id_carga=1")
            assert resp_csv.status_code == 200
            assert "text/csv" in resp_csv.headers["content-type"]
            assert f'filename="smdhc_{tipo}_carga_1.csv"' in resp_csv.headers.get(
                "content-disposition", ""
            )
            assert "id_carga" in resp_csv.text


# --- LGPD: o CPF não sai da API ------------------------------------------------------------------
# Os CPFs são exemplos válidos de documentação de validadores; nenhum é de pessoa real.

_CPF_A = "52998224725"
_CPF_A_FORMATADO = "529.982.247-25"
_CPF_B = "11144477735"
_CNPJ = "12345678000195"


@pytest.mark.parametrize(
    ("recurso", "coluna", "original", "esperado"),
    [
        ("catalogo_credor", "credor_exibicao", f"JOSE DA SILVA {_CPF_A}", "JOSE DA SILVA"),
        ("catalogo_credor", "nome_fantasia_publico", f"ZE {_CPF_A_FORMATADO}", "ZE"),
        ("empenho_atual", "credor_exibicao", f"MARIA SOUZA {_CPF_B}", "MARIA SOUZA"),
        ("empenho_mensal", "credor_exibicao", f"MARIA SOUZA {_CPF_B}", "MARIA SOUZA"),
        ("despesa_credor", "credor_exibicao", f"MARIA SOUZA {_CPF_B}", "MARIA SOUZA"),
        ("liquidacao", "credor_exibicao", _CPF_A, "Pessoa Fisica"),
        ("compromisso_pagar_atual", "credor_exibicao", f"MARIA SOUZA {_CPF_B}", "MARIA SOUZA"),
        (
            "contrato_atual",
            "credores_pessoa_juridica",
            f"ACME LTDA; MARIA SOUZA {_CPF_B}",
            "ACME LTDA; MARIA SOUZA",
        ),
        ("catalogo_credor", "credor_exibicao", "ACME LTDA", "ACME LTDA"),
        ("catalogo_credor", "credor_exibicao", None, None),
    ],
)
def test_get_v1_tira_o_cpf_do_titular_das_colunas_de_nome_de_credor(
    recurso: str, coluna: str, original: str | None, esperado: str | None
) -> None:
    linhas = [{coluna: original}]
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso(linhas=linhas))
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get(f"/v1/{recurso}")
    assert resp.status_code == 200
    [item] = resp.json()["itens"]
    assert item[coluna] == esperado
    assert linhas == [{coluna: original}], "a linha devolvida pelo repositório não pode mudar"


def test_get_v1_so_mexe_nas_colunas_de_nome_de_credor() -> None:
    """Número de 11 dígitos em coluna de chave ou de documento (fatura, processo) não é tocado."""
    linhas = [
        {
            "nk_contrato": f"2026|34|{_CPF_A}",
            "cod_processo": _CPF_B,
            "cnpjs_credores": f"{_CNPJ}; 98765432000110",
            "objeto": f"contrato {_CPF_A_FORMATADO}",
            "credores_pessoa_juridica": f"ACME LTDA; MARIA SOUZA {_CPF_B}",
        }
    ]
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso(linhas=linhas))
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get("/v1/contrato_atual")
    [item] = resp.json()["itens"]
    assert item["credores_pessoa_juridica"] == "ACME LTDA; MARIA SOUZA"
    assert item["nk_contrato"] == f"2026|34|{_CPF_A}"
    assert item["cod_processo"] == _CPF_B
    assert item["cnpjs_credores"] == f"{_CNPJ}; 98765432000110"
    assert item["objeto"] == f"contrato {_CPF_A_FORMATADO}"


def test_toda_coluna_de_nome_de_credor_das_views_passa_pela_mascara() -> None:
    """Falha se uma view ganhar coluna de nome de credor fora de ``COLUNAS_NOME_CREDOR``."""
    padrao = re.compile(r"credor|razao|fantasia")
    documentos_publicos = {"cnpj_credor", "cnpjs_credores"}  # documento de PJ: público
    textuais = {
        coluna.name
        for espec in VIEWS_API.values()
        for coluna in espec.tabela_sa.columns
        if isinstance(coluna.type, (String, Text))
    }
    candidatas = {nome for nome in textuais if padrao.search(nome)} - documentos_publicos
    assert candidatas == COLUNAS_NOME_CREDOR


_DESCRICAO_PA = 'E2884 - Realização do Projeto Histórias". Organização: Fulano de Tal'


@pytest.mark.parametrize(
    ("recurso", "coluna"),
    [
        ("dotacao_atual", "desc_projeto_atividade"),
        ("dotacao_atual", "proj_ativ_descricao"),
        ("dotacao_atual", "desc_projeto_atividade_origem"),
        ("dotacao_atual", "desc_emenda"),
        ("dotacao_atual", "entidade_beneficiada"),
        ("catalogo_programatico", "descricao"),
        ("contrato_evento", "descricao"),
        ("empenho_atual", "desc_projeto_atividade"),
        ("empenho_atual", "desc_emenda"),
        ("reserva_atual", "desc_projeto_atividade"),
        ("despesa_credor", "desc_projeto_atividade"),
        ("execucao_anual", "pa_nome"),
    ],
)
@pytest.mark.parametrize(
    ("cpf", "original", "esperado"),
    [
        (_CPF_A, f"{_DESCRICAO_PA} {_CPF_A}", f"{_DESCRICAO_PA} [CPF protegido]"),
        (
            _CPF_A_FORMATADO,
            f"{_DESCRICAO_PA} {_CPF_A_FORMATADO}",
            f"{_DESCRICAO_PA} [CPF protegido]",
        ),
        (
            _CPF_B,
            f'Projeto "X" {_CPF_B}" seguido de texto',
            'Projeto "X" [CPF protegido]" seguido de texto',
        ),
    ],
)
def test_get_v1_mascara_o_cpf_no_meio_das_descricoes_de_pa_e_de_emenda(
    recurso: str, coluna: str, cpf: str, original: str, esperado: str
) -> None:
    """O CPF do proponente sai da descrição do PA; o resto do texto fica como está."""
    assert coluna in COLUNAS_DESCRICAO_PROPONENTE
    assert coluna in VIEWS_API[f"vw_{recurso}"].colunas
    linhas = [{coluna: original}]
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso(linhas=linhas))
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get(f"/v1/{recurso}")
    assert resp.status_code == 200
    [item] = resp.json()["itens"]
    assert item[coluna] == esperado
    assert cpf not in resp.text
    assert linhas == [{coluna: original}], "a linha devolvida pelo repositório não pode mudar"


@pytest.mark.parametrize(
    "texto",
    [
        None,
        "",
        "Manutenção e Operação da Casa da Mulher Brasileira",
        "Processo 6016.2026/0012345-6 e fatura 12345678900",  # 11 dígitos, verificador errado
        "CNPJ 12345678000195 da entidade",  # 14 dígitos
        f"Portaria {_CNPJ}",
    ],
)
def test_get_v1_nao_mexe_em_descricao_de_pa_sem_cpf(texto: str | None) -> None:
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(
        _RepositorioLeituraFalso(linhas=[{"descricao": texto}])
    )
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get("/v1/catalogo_programatico")
    [item] = resp.json()["itens"]
    assert item["descricao"] == texto


def test_get_v1_dotacao_atual_mascara_o_pa_de_emenda_e_deixa_o_resto() -> None:
    """Caso real: o PA 9025 (emenda E2884) traz o CPF do proponente na descrição."""
    linhas = [
        {
            "cod_projeto_atividade": "9025",
            "desc_projeto_atividade": f"{_DESCRICAO_PA} {_CPF_A}",
            "proj_ativ_descricao": f"{_DESCRICAO_PA} {_CPF_A}",
            "cod_emenda": _CPF_B,  # código, não descrição: fora da máscara
            "is_emenda_parlamentar": True,
            "vl_orcado_ano": Decimal("75000.00"),
        }
    ]
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso(linhas=linhas))
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get("/v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000")
    assert resp.status_code == 200
    [item] = resp.json()["itens"]
    assert item["desc_projeto_atividade"] == f"{_DESCRICAO_PA} [CPF protegido]"
    assert item["proj_ativ_descricao"] == item["desc_projeto_atividade"]
    assert item["cod_projeto_atividade"] == "9025"
    assert item["cod_emenda"] == _CPF_B
    assert item["vl_orcado_ano"] == "75000.00"
    assert _CPF_A not in resp.text


def test_get_v1_nao_mascara_objeto_de_contrato() -> None:
    """``objeto`` tem Renavam e processo de 11 dígitos; o Renavam passa na conta do CPF."""
    renavam = "00593729072"  # dígitos verificadores corretos, mas é um Renavam
    linhas = [{"objeto": f"Multa veicular, Renavam {renavam}."}]
    ctx = _criar_contexto_falso()
    ctx.servico_leitura = ServicoLeituraPadrao(_RepositorioLeituraFalso(linhas=linhas))
    with TestClient(create_app(contexto=ctx)) as client:
        resp = client.get("/v1/contrato_atual")
    [item] = resp.json()["itens"]
    assert item["objeto"] == f"Multa veicular, Renavam {renavam}."


def test_toda_coluna_de_descricao_de_pa_das_views_passa_pela_mascara() -> None:
    """Falha se uma view ganhar coluna de descrição de PA ou de emenda fora da lista."""
    padrao = re.compile(
        r"^(desc_projeto_atividade(_origem)?|proj_ativ_descricao|pa_nome|descricao|desc_emenda"
        r"|entidade_beneficiada)$"
    )
    textuais = {
        coluna.name
        for espec in VIEWS_API.values()
        for coluna in espec.tabela_sa.columns
        if isinstance(coluna.type, (String, Text))
    }
    assert {nome for nome in textuais if padrao.search(nome)} == COLUNAS_DESCRICAO_PROPONENTE
    for recurso, esquema in ESQUEMAS_VIEWS.items():
        for nome in COLUNAS_DESCRICAO_PROPONENTE & set(esquema.colunas):
            assert nome in esquema.colunas_filtraveis, f"{recurso}.{nome}"


@dataclass
class _ConsultasPainelComCpf(_ConsultasPainelFalsas):
    """Falsa de ``RepositorioConsultas`` com linhas rejeitadas como as fontes as entregam."""

    def listar_requisicoes(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        _ = limite
        # Hash com 11 dígitos que fecham a conta do CPF: a máscara por valor o estragaria.
        return [{"id_requisicao": 10, "id_carga": id_carga or 1, "hash_parametros": f"a{_CPF_A}b"}]

    def listar_erros(
        self, *, id_carga: int | None = None, limite: int | None = 1000
    ) -> list[dict[str, Any]]:
        _ = limite
        return [
            {
                "id_erro": 1,
                "id_carga": id_carga or 1,
                "tabela_destino": "f_empenho_snapshot_mensal",
                "chave_registro": f"2026|{_CPF_A}",
                "motivo_erro": f"documento {_CPF_A_FORMATADO} inválido",
                "dados_rejeitados": {
                    "numCpfCnpj": _CPF_A,
                    "txtRazaoSocial": "JOSE DA SILVA",
                    "nomEmpresa": "PREFEITURA DO MUNICIPIO",
                },
            },
            {
                "id_erro": 2,
                "id_carga": id_carga or 1,
                "tabela_destino": "f_compromisso_pagar_snapshot",
                "chave_registro": None,
                "motivo_erro": "valor inválido",
                "dados_rejeitados": {
                    "cpfCnpjCredor": _CNPJ,
                    "razaoSocialCredor": f"MARIA SOUZA {_CPF_B}",
                },
            },
        ]


def _contexto_painel_com_cpf() -> ContextoApi:
    carga = {
        "id_carga": 1,
        "codigo_execucao": "SOF_API:empenhos:2026-03:abcd1234",
        "status": "ERRO",
    }
    ctx = _criar_contexto_falso()
    ctx.servico_painel = ServicoPainelCargasPadrao(_ConsultasPainelComCpf(cargas=[carga]))
    return ctx


def test_painel_detalhe_da_carga_nao_expoe_cpf_nos_registros_rejeitados() -> None:
    with TestClient(create_app(contexto=_contexto_painel_com_cpf())) as client:
        resp = client.get("/painel/api/cargas/1")
    assert resp.status_code == 200
    detalhe = resp.json()
    rejeitado_pf, rejeitado_pj = detalhe["rejeitados"]
    assert rejeitado_pf["chave_registro"] == "2026|[CPF protegido]"
    assert rejeitado_pf["motivo_erro"] == "documento [CPF protegido] inválido"
    assert rejeitado_pf["dados_rejeitados"] == {
        "numCpfCnpj": "[CPF protegido]",
        "txtRazaoSocial": "Pessoa Fisica",
        "nomEmpresa": "PREFEITURA DO MUNICIPIO",
    }
    # MEI: o CNPJ é público, o nome só perde o CPF do titular.
    assert rejeitado_pj["chave_registro"] is None
    assert rejeitado_pj["dados_rejeitados"] == {
        "cpfCnpjCredor": _CNPJ,
        "razaoSocialCredor": "MARIA SOUZA",
    }
    # Requisições não têm dado pessoal e não passam pela máscara por valor.
    assert detalhe["requisicoes"][0]["hash_parametros"] == f"a{_CPF_A}b"
    for cpf in (_CPF_A, _CPF_A_FORMATADO, _CPF_B):
        assert cpf not in str(detalhe["rejeitados"])


@pytest.mark.parametrize(
    "consulta",
    [
        "formato=json&id_carga=1",
        "formato=csv&id_carga=1",
        "formato=json",
        "formato=csv&limite=10",
    ],
)
def test_painel_exportacao_de_erros_nao_expoe_cpf(consulta: str) -> None:
    with TestClient(create_app(contexto=_contexto_painel_com_cpf())) as client:
        resp = client.get(f"/painel/api/exportar/erros?{consulta}")
    assert resp.status_code == 200
    for cpf in (_CPF_A, _CPF_A_FORMATADO, _CPF_B):
        assert cpf not in resp.text
    assert "JOSE DA SILVA" not in resp.text  # nome de pessoa física
    assert "MARIA SOUZA" in resp.text  # nome de MEI, sem o CPF
    assert "[CPF protegido]" in resp.text
    assert _CNPJ in resp.text


@pytest.mark.parametrize("tipo", ["cargas", "requisicoes"])
def test_painel_exportacao_de_cargas_e_requisicoes_nao_passa_pela_mascara(tipo: str) -> None:
    with TestClient(create_app(contexto=_contexto_painel_com_cpf())) as client:
        resp = client.get(f"/painel/api/exportar/{tipo}?formato=json&id_carga=1")
    assert resp.status_code == 200
    assert "[CPF protegido]" not in resp.text
    if tipo == "requisicoes":
        assert f"a{_CPF_A}b" in resp.text
