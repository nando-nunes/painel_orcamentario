"""Contrato de ``smdhc_etl.domain.modelos`` com as tabelas de controle do DDL."""

import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from apoio.ddl_catalogo import Catalogo, carregar_catalogo
from pydantic import ValidationError

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import (
    CategoriaErro,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusSof,
)
from smdhc_etl.domain.modelos import (
    ContagensCarga,
    ContextoCarga,
    ContextoTransformacao,
    PaginaBruta,
    PedidoExtracao,
    ReferenciaRequisicao,
    RegistroRejeitado,
    ResumoCarga,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson

BIGINT_MAX = 2**63 - 1
INICIO = datetime(2026, 1, 15, 10, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _tamanho_varchar(catalogo: Catalogo, tabela: str, coluna: str) -> int:
    achado = re.fullmatch(r"VARCHAR\((\d+)\)", catalogo.tabela(tabela).coluna(coluna).tipo)
    assert achado is not None
    return int(achado.group(1))


def _pedido_get() -> PedidoExtracao:
    return PedidoExtracao(
        endpoint=Endpoint.DESPESAS, parametros={"anoDotacao": "2026", "mesDotacao": "1"}
    )


def _pedido_arquivo() -> PedidoExtracao:
    return PedidoExtracao(
        endpoint=Endpoint.PAINEL_DOTACOES,
        parametros={"anoReferencia": "2026", "mesReferencia": "1"},
        arquivo=Path("dotacoes.json"),
    )


def _pagina(**alterados: Any) -> PaginaBruta:
    campos: dict[str, Any] = {
        "pedido": _pedido_get(),
        "num_pagina": 1,
        "metodo": MetodoRequisicao.GET,
        "url_sem_credencial": "https://gateway.exemplo.gov.br/sof/v4/despesas?anoDotacao=2026",
        "http_status": 200,
        "status_sof": StatusSof.OK,
        "mensagem_sof": None,
        "qtd_paginas": 1,
        "payload": {"lstDespesas": [{"valor": Decimal("1.5")}]},
        "registros": [{"valor": Decimal("1.5")}],
        "iniciado_em": INICIO,
        "finalizado_em": INICIO + timedelta(seconds=1),
    }
    campos.update(alterados)
    return PaginaBruta(**campos)


# ---------------------------------------------------------------------------
# PedidoExtracao
# ---------------------------------------------------------------------------


def test_pedido_de_endpoint_file_exige_arquivo() -> None:
    assert _pedido_arquivo().arquivo == Path("dotacoes.json")
    with pytest.raises(ValidationError, match="exige 'arquivo'"):
        PedidoExtracao(endpoint=Endpoint.PAINEL_DOTACOES, parametros={"anoReferencia": "2026"})


def test_pedido_de_endpoint_get_proibe_arquivo() -> None:
    assert _pedido_get().arquivo is None
    with pytest.raises(ValidationError, match="não aceita 'arquivo'"):
        PedidoExtracao(
            endpoint=Endpoint.DESPESAS,
            parametros={"anoDotacao": "2026"},
            arquivo=Path("x.json"),
        )


@pytest.mark.parametrize("chave", ["numPagina", "NUMPAGINA", "num_pagina"])
def test_pedido_rejeita_num_pagina(chave: str) -> None:
    with pytest.raises(ValidationError):
        PedidoExtracao(endpoint=Endpoint.DESPESAS, parametros={chave: "2"})


@pytest.mark.parametrize(
    "chave", ["token", "access_token", "Authorization", "senha", "password", "API-Key", "secret"]
)
def test_pedido_rejeita_chaves_de_credencial(chave: str) -> None:
    with pytest.raises(ValidationError, match="credencial"):
        PedidoExtracao(endpoint=Endpoint.DESPESAS, parametros={chave: "x"})


@pytest.mark.parametrize("valor", ["", "  ", "null", "NULL"])
def test_pedido_rejeita_valor_vazio_ou_nulo(valor: str) -> None:
    with pytest.raises(ValidationError):
        PedidoExtracao(endpoint=Endpoint.DESPESAS, parametros={"anoDotacao": valor})


def test_pedido_exige_texto_nos_parametros_e_e_imutavel() -> None:
    with pytest.raises(ValidationError):
        PedidoExtracao(endpoint=Endpoint.DESPESAS, parametros={"anoDotacao": 2026})  # type: ignore[dict-item]
    with pytest.raises(ValidationError):
        _pedido_get().endpoint = Endpoint.EMPENHOS  # type: ignore[misc]  # modelo congelado


# ---------------------------------------------------------------------------
# PaginaBruta
# ---------------------------------------------------------------------------


def test_pagina_valida_e_aceita() -> None:
    pagina = _pagina()
    assert pagina.status_sof is StatusSof.OK
    assert pagina.registros == [{"valor": Decimal("1.5")}]


def test_pagina_de_arquivo_aceita_sem_http() -> None:
    pagina = _pagina(
        pedido=_pedido_arquivo(),
        metodo=MetodoRequisicao.FILE,
        url_sem_credencial=None,
        http_status=None,
        qtd_paginas=None,
    )
    assert pagina.pedido.arquivo is not None


def test_pagina_rejeita_status_pendente() -> None:
    with pytest.raises(ValidationError, match="PENDENTE"):
        _pagina(status_sof=StatusSof.PENDENTE)


@pytest.mark.parametrize("status", [s for s in StatusSof if s is not StatusSof.PENDENTE])
def test_pagina_aceita_todos_os_status_menos_pendente(status: StatusSof) -> None:
    http = 500 if status is StatusSof.ERRO_HTTP else 200
    payload: dict[str, list[ValorJson]] | None = (
        None if status is StatusSof.ERRO_HTTP else {"lstDespesas": []}
    )
    assert _pagina(status_sof=status, http_status=http, payload=payload, registros=[])


@pytest.mark.parametrize("campo", ["iniciado_em", "finalizado_em"])
def test_pagina_rejeita_datetime_sem_fuso(campo: str) -> None:
    with pytest.raises(ValidationError):
        _pagina(**{campo: datetime(2026, 1, 15, 10, 0)})  # noqa: DTZ001


def test_pagina_rejeita_fim_antes_do_inicio() -> None:
    with pytest.raises(ValidationError, match="finalizado_em"):
        _pagina(finalizado_em=INICIO - timedelta(seconds=1))


def test_pagina_rejeita_metodo_diferente_do_endpoint() -> None:
    with pytest.raises(ValidationError, match="método"):
        _pagina(metodo=MetodoRequisicao.FILE)


def test_pagina_rejeita_credencial_na_url() -> None:
    with pytest.raises(ValidationError):
        _pagina(url_sem_credencial="https://usuario:senha@exemplo.gov.br/despesas")
    with pytest.raises(ValidationError):
        _pagina(url_sem_credencial="https://exemplo.gov.br/despesas?access_token=abc")


def test_pagina_sucesso_exige_http_2xx_e_payload() -> None:
    with pytest.raises(ValidationError):
        _pagina(http_status=500)
    with pytest.raises(ValidationError, match="payload"):
        _pagina(payload=None)


def test_valor_json_dos_dtos_aceita_decimal_e_recusa_float() -> None:
    """``payload``, ``registros`` e ``dados_rejeitados`` usam ``ValorJson`` (sem ``float``)."""
    aninhado: dict[str, ValorJson] = {
        "valor": Decimal("1.50"),
        "n": 2,
        "lista": [True, None, "x", {"a": [Decimal("0")]}],
    }
    assert _pagina(payload=aninhado).payload == aninhado
    assert _pagina(payload=[aninhado]).payload == [aninhado]
    assert _pagina(registros=[aninhado]).registros == [aninhado]
    rejeitado = RegistroRejeitado(
        tabela_destino="f_despesa_sof_snapshot",
        dados_rejeitados=aninhado,
        motivo_erro="x",
        categoria_erro=CategoriaErro.NORMALIZACAO_VALOR,
    )
    assert rejeitado.dados_rejeitados == aninhado
    with pytest.raises(ValidationError):
        _pagina(payload={"lstDespesas": [{"valor": 1.5}]})
    with pytest.raises(ValidationError):
        _pagina(registros=[{"valor": 1.5}])
    with pytest.raises(ValidationError):
        _pagina(registros=[{"valor": 2.0}])
    with pytest.raises(ValidationError):
        RegistroRejeitado(
            tabela_destino="f_despesa_sof_snapshot",
            dados_rejeitados={"valor": [1.5]},  # type: ignore[list-item]
            motivo_erro="x",
            categoria_erro="y",  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------------------
# RegistroRejeitado
# ---------------------------------------------------------------------------


def _rejeitado(**alterados: Any) -> RegistroRejeitado:
    campos: dict[str, Any] = {
        "tabela_destino": "f_despesa_sof_snapshot",
        "chave_registro": "1",
        "dados_rejeitados": {"codigo": "x"},
        "motivo_erro": "valor inválido",
        "categoria_erro": CategoriaErro.NORMALIZACAO_VALOR,
    }
    campos.update(alterados)
    return RegistroRejeitado(**campos)


def test_rejeitado_usa_colunas_de_erro_registro_carga(catalogo: Catalogo) -> None:
    colunas = set(catalogo.tabela("erro_registro_carga").nomes_colunas)
    assert set(RegistroRejeitado.model_fields) <= colunas
    # id_carga e id_requisicao são preenchidos pelo repositório ao gravar.
    assert {"id_carga", "id_requisicao"}.isdisjoint(RegistroRejeitado.model_fields)


def test_rejeitado_usa_categoria_de_erro_do_projeto(catalogo: Catalogo) -> None:
    categoria = _tamanho_varchar(catalogo, "erro_registro_carga", "categoria_erro")
    tabela = _tamanho_varchar(catalogo, "erro_registro_carga", "tabela_destino")
    assert (categoria, tabela) == (40, 120)
    rejeitado = _rejeitado(categoria_erro=CategoriaErro.REGRA_NEGOCIO)
    assert rejeitado.categoria_erro is CategoriaErro.REGRA_NEGOCIO
    assert _rejeitado(tabela_destino="t" * tabela)
    with pytest.raises(ValidationError):
        _rejeitado(categoria_erro="REGRA_NEGOCIO")
    with pytest.raises(ValidationError):
        _rejeitado(tabela_destino="t" * (tabela + 1))


@pytest.mark.parametrize("campo", ["tabela_destino", "motivo_erro", "categoria_erro"])
def test_rejeitado_rejeita_texto_obrigatorio_vazio(campo: str) -> None:
    with pytest.raises(ValidationError):
        _rejeitado(**{campo: ""})


def test_rejeitado_aceita_chave_ausente_e_recusa_campo_extra() -> None:
    assert _rejeitado(chave_registro=None).chave_registro is None
    with pytest.raises(ValidationError):
        _rejeitado(status_correcao="PENDENTE")


# ---------------------------------------------------------------------------
# ContagensCarga, ResumoCarga e demais modelos de carga
# ---------------------------------------------------------------------------


def test_contagens_igual_aos_contadores_de_controle_carga(catalogo: Catalogo) -> None:
    carga = catalogo.tabela("controle_carga")
    contadores = [c.nome for c in carga.colunas if c.nome.startswith("qtd_")]
    assert set(ContagensCarga.model_fields) == set(contadores)
    (check,) = [c for c in carga.checks if c.nome == "chk_carga_contagens"]
    for contador in contadores:
        assert carga.coluna(contador).tipo == "BIGINT"
        assert f"{contador} >= 0" in check.expressao


def test_contagens_comecam_em_zero_e_aceitam_o_maximo_de_bigint() -> None:
    assert ContagensCarga().model_dump() == dict.fromkeys(ContagensCarga.model_fields, 0)
    assert ContagensCarga(qtd_linhas_lidas=BIGINT_MAX).qtd_linhas_lidas == BIGINT_MAX


@pytest.mark.parametrize("campo", sorted(ContagensCarga.model_fields))
def test_contagens_rejeitam_negativo_acima_de_bigint_e_texto(campo: str) -> None:
    for invalido in (-1, BIGINT_MAX + 1, "1", 1.0):
        campos: dict[str, Any] = {campo: invalido}
        with pytest.raises(ValidationError):
            ContagensCarga(**campos)


def _resumo(status: StatusCarga) -> ResumoCarga:
    return ResumoCarga(
        id_carga=1,
        status=status,
        codigos_execucao=["exec-1"],
        contagens=ContagensCarga(),
        mensagens=[],
    )


def test_resumo_rejeita_em_andamento() -> None:
    with pytest.raises(ValidationError, match="finalizada"):
        _resumo(StatusCarga.EM_ANDAMENTO)


@pytest.mark.parametrize("status", [s for s in StatusCarga if s is not StatusCarga.EM_ANDAMENTO])
def test_resumo_aceita_os_demais_status(status: StatusCarga) -> None:
    assert _resumo(status).status is status


@pytest.mark.parametrize("id_invalido", [0, -1, BIGINT_MAX + 1])
def test_ids_de_carga_seguem_identity_de_bigint(id_invalido: int) -> None:
    with pytest.raises(ValidationError):
        ReferenciaRequisicao(id_requisicao=1, id_carga=id_invalido)
    with pytest.raises(ValidationError):
        ContextoTransformacao(id_carga=id_invalido, endpoint=Endpoint.DESPESAS, competencia=None)


def test_contexto_de_carga_exige_origem_do_endpoint() -> None:
    comum: dict[str, Any] = {
        "id_carga": 1,
        "endpoint": Endpoint.DESPESAS,
        "competencia": Competencia(ano=2026, mes=1),
        "codigo_execucao": "exec-1",
    }
    assert ContextoCarga(origem=OrigemDado.SOF_API, **comum)
    with pytest.raises(ValidationError, match="origem"):
        ContextoCarga(origem=OrigemDado.PAINEL, **comum)


# ---------------------------------------------------------------------------
# ContextoTransformacao
# ---------------------------------------------------------------------------


def test_contexto_transformacao_tem_parametros_vazios_por_padrao() -> None:
    contexto = ContextoTransformacao(id_carga=1, endpoint=Endpoint.LIQUIDACOES, competencia=None)
    assert contexto.parametros == {}
    assert contexto.data_extracao is None


def test_contexto_transformacao_tem_empresa_do_escopo_01_por_padrao() -> None:
    contexto = ContextoTransformacao(id_carga=1, endpoint=Endpoint.LIQUIDACOES, competencia=None)
    assert contexto.cod_empresa_escopo == "01"


@pytest.mark.parametrize("codigo", ["1", "01", "08", "99"])
def test_contexto_transformacao_aceita_empresa_de_1_a_2_digitos(codigo: str) -> None:
    contexto = ContextoTransformacao(
        id_carga=1, endpoint=Endpoint.LIQUIDACOES, competencia=None, cod_empresa_escopo=codigo
    )
    assert contexto.cod_empresa_escopo == codigo


@pytest.mark.parametrize("codigo", ["", "123", "ab", "0a", " 1", "1\n", 1])
def test_contexto_transformacao_rejeita_empresa_invalida(codigo: object) -> None:
    with pytest.raises(ValidationError, match="cod_empresa_escopo"):
        ContextoTransformacao(
            id_carga=1,
            endpoint=Endpoint.LIQUIDACOES,
            competencia=None,
            cod_empresa_escopo=codigo,  # type: ignore[arg-type]
        )


def test_contexto_transformacao_expoe_parametros_da_requisicao() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.LIQUIDACOES,
        competencia=Competencia(ano=2026, mes=3),
        data_extracao=date(2026, 4, 1),
        parametros={"anoEmpenho": "2026", "numEmpenho": "10"},
    )
    assert contexto.parametros["anoEmpenho"] == "2026"
    assert dict(contexto.parametros) == {"anoEmpenho": "2026", "numEmpenho": "10"}


def test_contexto_transformacao_nao_compartilha_o_padrao_entre_instancias() -> None:
    a = ContextoTransformacao(id_carga=1, endpoint=Endpoint.DESPESAS, competencia=None)
    b = ContextoTransformacao(id_carga=1, endpoint=Endpoint.DESPESAS, competencia=None)
    assert a.parametros is not b.parametros


def test_contexto_transformacao_exige_valores_de_texto_nos_parametros() -> None:
    with pytest.raises(ValidationError):
        ContextoTransformacao(
            id_carga=1,
            endpoint=Endpoint.DESPESAS,
            competencia=None,
            parametros={"anoEmpenho": 2026},  # type: ignore[dict-item]
        )
