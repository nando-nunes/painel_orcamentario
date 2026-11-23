"""Contrato de ``pipelines`` (orquestrador, base, planejador) e de ``audit`` (sem banco, sem rede).

- ``PIPELINES``, ``DEPENDENCIAS`` e ``ORDEM_EXECUCAO`` cobrem exatamente os 28 endpoints com
  ``escopo_fase1=True`` de ``ESPECIFICACOES``; os três fora de escopo não aparecem.
- As 8 classes de pipeline satisfazem o ``Protocol`` ``Pipeline`` (conferido pelo mypy em
  ``_como_pipeline``) e herdam de ``PipelineBase``; o fluxo de ``executar`` é conferido com
  registrador, extrator e unidade de trabalho em memória.
- A ordem de execução respeita as dependências (fase estritamente anterior) e a estrutura das
  ondas do plano.
- ``PedidoCarga`` valida o arquivo conforme o método do endpoint e recusa valores inválidos.
- ``GerenciadorAuditoria`` e ``PlanejadorRequisicoesSof`` satisfazem os ``Protocol``; o planejador
  monta os parâmetros de cada endpoint da API-SOF.

Um fixture automático bloqueia ``socket.connect`` e ``psycopg.Connection.connect``: se algum teste
tentasse conectar, falharia na hora.
"""

from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, cast
from unittest.mock import MagicMock

import pytest
from psycopg import Connection
from pydantic import ValidationError

import smdhc_etl.audit as modulo_audit
import smdhc_etl.pipelines.planejamento as modulo_planejamento
from smdhc_etl.audit import GerenciadorAuditoria, RegistradorCarga, calcular_status
from smdhc_etl.config import Configuracao
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao, MembroDimensao
from smdhc_etl.domain.enums import (
    CategoriaErro,
    FinalidadeRequisicao,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusSof,
    TipoCarga,
)
from smdhc_etl.domain.modelos import (
    ContagensCarga,
    ContextoCarga,
    PaginaBruta,
    PedidoExtracao,
    ReferenciaRequisicao,
    RegistroRejeitado,
    ResumoCarga,
)
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.errors import ErroConfiguracao, ErroIntegridadeInterna, ErroRequisicao
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.extractors.painel_csv import LeitorArquivoPainel
from smdhc_etl.pipelines.base import PedidoCarga, Pipeline, PipelineBase
from smdhc_etl.pipelines.catalogos import PipelineCatalogos
from smdhc_etl.pipelines.compromissos import PipelineCompromissos
from smdhc_etl.pipelines.contratos import PipelineContratos
from smdhc_etl.pipelines.dotacoes import PipelineDotacoes
from smdhc_etl.pipelines.empenhos import PipelineEmpenhos
from smdhc_etl.pipelines.liquidacoes import PipelineLiquidacoes
from smdhc_etl.pipelines.orquestrador import DEPENDENCIAS, ORDEM_EXECUCAO, PIPELINES
from smdhc_etl.pipelines.planejamento import PlanejadorRequisicoes, PlanejadorRequisicoesSof
from smdhc_etl.pipelines.receitas import PipelineReceitas
from smdhc_etl.pipelines.reservas import PipelineReservas

FORA_DO_ESCOPO_FASE1: Final = frozenset(
    {Endpoint.PAINEL_EXECUCAO, Endpoint.PAINEL_CONTRATOS, Endpoint.CADASTRO_CONTRATOS}
)
_EM_ESCOPO: Final = tuple(ep for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1)
_PAINEL: Final = tuple(ep for ep in _EM_ESCOPO if ESPECIFICACOES[ep].origem is OrigemDado.PAINEL)
_CLASSES: Final[tuple[type[PipelineBase], ...]] = (
    PipelineCatalogos,
    PipelineDotacoes,
    PipelineReservas,
    PipelineEmpenhos,
    PipelineLiquidacoes,
    PipelineCompromissos,
    PipelineContratos,
    PipelineReceitas,
)
_QUALQUER: Any = None
"""Argumento que as validações recusam antes de qualquer uso."""


@pytest.fixture(autouse=True)
def _sem_rede_e_sem_banco(monkeypatch: pytest.MonkeyPatch) -> None:
    """Proíbe qualquer tentativa de conexão de rede ou de banco."""

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


# --- Funções auxiliares tipadas: o mypy confere os Protocols --------------------------------------


def _como_pipeline(classe: type[Pipeline]) -> type[Pipeline]:
    """Só compila (mypy) se a classe satisfizer o ``Protocol`` ``Pipeline``."""
    return classe


def _como_registrador(registrador: RegistradorCarga) -> RegistradorCarga:
    """Só compila (mypy) se o argumento satisfizer o ``Protocol`` ``RegistradorCarga``."""
    return registrador


def _como_planejador(planejador: PlanejadorRequisicoes) -> PlanejadorRequisicoes:
    """Só compila (mypy) se o argumento satisfizer o ``Protocol`` ``PlanejadorRequisicoes``."""
    return planejador


def _como_objeto(valor: object) -> object:
    """Esconde o tipo estático, para comparar ``type[Pipeline]`` com ``type[PipelineBase]``."""
    return valor


def _como_objetos(valores: Iterable[object]) -> set[object]:
    return set(valores)


def _fabrica_uow_proibida() -> UnidadeDeTrabalho:
    raise AssertionError("a fábrica de unidade de trabalho não pode ser chamada")


def _instanciar(classe: type[PipelineBase]) -> Pipeline:
    """Instancia o pipeline com dependências falsas, sem abrir conexão."""
    return cast(
        "Pipeline",
        classe(
            registrador=MagicMock(spec=RegistradorCarga),
            fabrica_uow=_fabrica_uow_proibida,
            extratores={OrigemDado.SOF_API: MagicMock(spec=Extrator)},
            planejador=MagicMock(spec=PlanejadorRequisicoes),
            cod_empresa_escopo="01",
        ),
    )


def _pedido(endpoint: Endpoint) -> PedidoCarga:
    """Pedido válido para o endpoint (com ``arquivo`` quando o método é ``FILE``)."""
    if ESPECIFICACOES[endpoint].metodo is MetodoRequisicao.FILE:
        return PedidoCarga(endpoint=endpoint, arquivo=Path("entrada.csv"))
    return PedidoCarga(endpoint=endpoint)


def _fase(endpoint: Endpoint) -> int:
    """Índice da fase de ``ORDEM_EXECUCAO`` em que o endpoint aparece."""
    for indice, fase in enumerate(ORDEM_EXECUCAO):
        if endpoint in fase:
            return indice
    raise AssertionError(f"{endpoint.value} não está em ORDEM_EXECUCAO")


def _fecho_transitivo(endpoint: Endpoint) -> frozenset[Endpoint]:
    """Todas as dependências diretas e indiretas de ``endpoint``."""
    visitados: set[Endpoint] = set()
    pendentes = list(DEPENDENCIAS[endpoint])
    while pendentes:
        atual = pendentes.pop()
        if atual not in visitados:
            visitados.add(atual)
            pendentes.extend(DEPENDENCIAS[atual])
    return frozenset(visitados)


# --- PIPELINES e o escopo da fase 1 ---------------------------------------------------------------


def test_catalogo_tem_28_endpoints_em_escopo_e_3_fora() -> None:
    assert len(_EM_ESCOPO) == 28
    assert set(Endpoint) - set(_EM_ESCOPO) == FORA_DO_ESCOPO_FASE1


def test_pipelines_cobre_exatamente_os_endpoints_em_escopo_na_ordem_de_endpoint() -> None:
    assert len(PIPELINES) == 28
    assert tuple(PIPELINES) == _EM_ESCOPO


def test_endpoints_fora_de_escopo_nao_aparecem_em_nenhum_mapa() -> None:
    em_ordem = {ep for fase in ORDEM_EXECUCAO for ep in fase}
    citados_em_dependencias = {ep for deps in DEPENDENCIAS.values() for ep in deps}
    for endpoint in FORA_DO_ESCOPO_FASE1:
        assert endpoint not in PIPELINES
        assert endpoint not in DEPENDENCIAS
        assert endpoint not in citados_em_dependencias
        assert endpoint not in em_ordem


def test_pipelines_e_dependencias_sao_somente_leitura() -> None:
    with pytest.raises(TypeError):
        PIPELINES[Endpoint.EMPRESAS] = PipelineDotacoes  # type: ignore[index]
    with pytest.raises(TypeError):
        DEPENDENCIAS[Endpoint.EMPRESAS] = frozenset()  # type: ignore[index]


def test_ha_oito_classes_de_pipeline_e_sao_as_do_mapa() -> None:
    assert len(_CLASSES) == 8
    assert len(set(_CLASSES)) == 8
    assert _como_objetos(PIPELINES.values()) == _como_objetos(_CLASSES)


# --- Classes: endpoints, Protocol, base, stub e repr ----------------------------------------------


def test_endpoints_das_classes_sao_disjuntos_e_a_uniao_sao_os_28() -> None:
    uniao: set[Endpoint] = set()
    for classe in _CLASSES:
        assert classe.endpoints, f"{classe.__name__} não declara endpoints"
        assert uniao.isdisjoint(classe.endpoints), f"{classe.__name__} repete endpoints"
        uniao |= classe.endpoints
    assert uniao == set(_EM_ESCOPO)
    assert sum(len(classe.endpoints) for classe in _CLASSES) == 28


@pytest.mark.parametrize("classe", _CLASSES, ids=lambda c: c.__name__)
def test_endpoints_da_classe_coerentes_com_o_mapa_de_pipelines(
    classe: type[PipelineBase],
) -> None:
    do_mapa = {ep for ep, atendente in PIPELINES.items() if _como_objeto(atendente) is classe}
    assert do_mapa == classe.endpoints
    for endpoint in classe.endpoints:
        assert _como_objeto(PIPELINES[endpoint]) is classe
        assert endpoint in PIPELINES[endpoint].endpoints


def test_distribuicao_dos_endpoints_pelas_classes_segue_a_tabela_do_plano() -> None:
    esperado: dict[type[PipelineBase], set[Endpoint]] = {
        PipelineCatalogos: {
            Endpoint.EMPRESAS,
            Endpoint.ORGAOS,
            Endpoint.UNIDADES,
            Endpoint.FUNCOES,
            Endpoint.SUB_FUNCOES,
            Endpoint.PROGRAMAS,
            Endpoint.PROJETOS_ATIVIDADES,
            Endpoint.CATEGORIAS,
            Endpoint.GRUPOS,
            Endpoint.MODALIDADES,
            Endpoint.ELEMENTOS,
            Endpoint.SUB_ELEMENTOS,
            Endpoint.ITENS_DESPESA,
            Endpoint.FONTE_RECURSOS,
            Endpoint.CONTAS_RECEITA,
            Endpoint.CREDORES,
        },
        PipelineDotacoes: {Endpoint.PAINEL_DOTACOES, Endpoint.DESPESAS},
        PipelineReservas: {Endpoint.PAINEL_RESERVAS},
        PipelineEmpenhos: {Endpoint.PAINEL_EMPENHOS, Endpoint.EMPENHOS, Endpoint.DESPESAS_CREDOR},
        PipelineLiquidacoes: {Endpoint.PAINEL_LIQUIDACOES, Endpoint.LIQUIDACOES},
        PipelineCompromissos: {Endpoint.COMPROMISSOS_PAGAR},
        PipelineContratos: {Endpoint.CONTRATOS, Endpoint.CREDORES_DE_CONTRATO},
        PipelineReceitas: {Endpoint.MOVIMENTOS_RECEITA},
    }
    assert set(esperado) == set(_CLASSES)
    for classe, endpoints in esperado.items():
        assert set(classe.endpoints) == endpoints, classe.__name__


def test_cada_classe_satisfaz_o_protocol_pipeline() -> None:
    """Conformidade estática (mypy) das oito classes, sem passar pelo orquestrador."""
    classes = (
        _como_pipeline(PipelineCatalogos),
        _como_pipeline(PipelineDotacoes),
        _como_pipeline(PipelineReservas),
        _como_pipeline(PipelineEmpenhos),
        _como_pipeline(PipelineLiquidacoes),
        _como_pipeline(PipelineCompromissos),
        _como_pipeline(PipelineContratos),
        _como_pipeline(PipelineReceitas),
    )
    assert _como_objetos(classes) == _como_objetos(_CLASSES)


@pytest.mark.parametrize("classe", _CLASSES, ids=lambda c: c.__name__)
def test_classe_herda_de_pipeline_base_e_declara_endpoints_imutaveis(
    classe: type[PipelineBase],
) -> None:
    assert issubclass(classe, PipelineBase)
    assert isinstance(classe.endpoints, frozenset)
    assert all(isinstance(ep, Endpoint) for ep in classe.endpoints)
    assert "endpoints" in vars(classe), "a classe deve declarar o próprio 'endpoints'"
    assert PipelineBase.endpoints == frozenset()


@pytest.mark.parametrize("classe", _CLASSES, ids=lambda c: c.__name__)
def test_executar_recusa_endpoint_de_outro_pipeline_antes_de_abrir_a_carga(
    classe: type[PipelineBase],
) -> None:
    registrador = MagicMock(spec=RegistradorCarga)
    pipeline = cast(
        "Pipeline",
        classe(
            registrador=registrador,
            fabrica_uow=_fabrica_uow_proibida,
            extratores={},
            planejador=MagicMock(spec=PlanejadorRequisicoes),
            cod_empresa_escopo="01",
        ),
    )
    for endpoint in _EM_ESCOPO:
        if endpoint not in classe.endpoints:
            with pytest.raises(ErroIntegridadeInterna):
                pipeline.executar(_pedido(endpoint))
    assert registrador.method_calls == []


@pytest.mark.parametrize("classe", _CLASSES, ids=lambda c: c.__name__)
def test_construir_o_pipeline_nao_chama_a_fabrica_nem_o_registrador(
    classe: type[PipelineBase],
) -> None:
    registrador = MagicMock(spec=RegistradorCarga)
    pipeline = classe(
        registrador=registrador,
        fabrica_uow=_fabrica_uow_proibida,
        extratores={},
        planejador=MagicMock(spec=PlanejadorRequisicoes),
        cod_empresa_escopo="01",
    )
    assert isinstance(pipeline, classe)
    assert registrador.method_calls == []


@pytest.mark.parametrize("classe", _CLASSES, ids=lambda c: c.__name__)
def test_repr_do_pipeline_mostra_so_a_classe_e_a_quantidade_de_endpoints(
    classe: type[PipelineBase],
) -> None:
    pipeline = classe(
        registrador=MagicMock(spec=RegistradorCarga),
        fabrica_uow=_fabrica_uow_proibida,
        extratores={},
        planejador=PlanejadorRequisicoesSof(cod_empresa="EMPRESA-XYZ", orgaos=("ORGAO-XYZ",)),
        cod_empresa_escopo="EMPRESA-XYZ",
    )
    assert repr(pipeline) == f"{classe.__name__}(endpoints={len(classe.endpoints)})"
    assert "XYZ" not in repr(pipeline)


# --- DEPENDENCIAS ---------------------------------------------------------------------------------


def test_dependencias_tem_28_entradas_na_ordem_de_endpoint() -> None:
    assert len(DEPENDENCIAS) == 28
    assert tuple(DEPENDENCIAS) == _EM_ESCOPO
    assert all(isinstance(deps, frozenset) for deps in DEPENDENCIAS.values())


def test_dependencias_so_citam_endpoints_em_escopo_e_nao_ha_auto_dependencia() -> None:
    em_escopo = set(_EM_ESCOPO)
    for endpoint, deps in DEPENDENCIAS.items():
        assert deps <= em_escopo, f"{endpoint.value} cita endpoint fora do escopo"
        assert endpoint not in deps, f"{endpoint.value} depende de si mesmo"


def test_dependencias_nao_tem_ciclos() -> None:
    """Remove repetidamente os endpoints sem dependência pendente; deve esvaziar o grafo."""
    pendentes = {ep: set(deps) for ep, deps in DEPENDENCIAS.items()}
    while pendentes:
        prontos = [ep for ep, deps in pendentes.items() if not deps]
        assert prontos, f"ciclo entre {sorted(pendentes)}"
        for pronto in prontos:
            del pendentes[pronto]
        for deps in pendentes.values():
            deps.difference_update(prontos)


# --- ORDEM_EXECUCAO -------------------------------------------------------------------------------


def test_ordem_contem_cada_endpoint_em_escopo_exatamente_uma_vez() -> None:
    todos = [ep for fase in ORDEM_EXECUCAO for ep in fase]
    assert len(todos) == 28
    assert len(set(todos)) == 28
    assert set(todos) == set(_EM_ESCOPO)


def test_ordem_e_tupla_de_tuplas_sem_fase_vazia_nem_repeticao_na_fase() -> None:
    assert isinstance(ORDEM_EXECUCAO, tuple)
    assert len(ORDEM_EXECUCAO) == 12
    for fase in ORDEM_EXECUCAO:
        assert isinstance(fase, tuple)
        assert fase, "fase vazia"
        assert len(set(fase)) == len(fase)


def test_toda_dependencia_esta_em_fase_estritamente_anterior() -> None:
    for endpoint, deps in DEPENDENCIAS.items():
        for dependencia in deps:
            assert _fase(dependencia) < _fase(endpoint), (
                f"{dependencia.value} deveria vir antes de {endpoint.value}"
            )


def test_dependencias_indiretas_tambem_estao_em_fase_anterior() -> None:
    for endpoint in _EM_ESCOPO:
        for dependencia in _fecho_transitivo(endpoint):
            assert _fase(dependencia) < _fase(endpoint)


# --- Estrutura das ondas --------------------------------------------------------------------------


def test_painel_dotacoes_fica_sozinho_na_fase_6_e_antes_dos_demais_jsons_do_painel() -> None:
    assert ORDEM_EXECUCAO[6] == (Endpoint.PAINEL_DOTACOES,)
    assert len(_PAINEL) == 4
    for outro in _PAINEL:
        if outro is not Endpoint.PAINEL_DOTACOES:
            assert _fase(Endpoint.PAINEL_DOTACOES) < _fase(outro)


def test_jsons_do_painel_ocupam_as_fases_6_a_8() -> None:
    assert {_fase(ep) for ep in _PAINEL} == {6, 7, 8}


def test_catalogos_do_exercicio_vem_antes_de_todo_painel() -> None:
    """Catálogo do exercício = endpoint SOF_API com ``chave_ano`` e só dimensões ``d_*`` de destino.

    ``credores`` também grava só ``d_*``, mas não tem ``chave_ano`` (não é do exercício) e fica na
    última fase, tratada no teste seguinte.
    """
    catalogos = {
        ep
        for ep in _EM_ESCOPO
        if ESPECIFICACOES[ep].origem is OrigemDado.SOF_API
        and ESPECIFICACOES[ep].chave_ano is not None
        and all(t.startswith("d_") for t in ESPECIFICACOES[ep].tabelas_destino)
    }
    assert len(catalogos) == 15
    assert Endpoint.CREDORES not in catalogos
    primeira_fase_painel = min(_fase(ep) for ep in _PAINEL)
    assert max(_fase(ep) for ep in catalogos) < primeira_fase_painel


def test_credores_e_a_ultima_fase_e_so_ele() -> None:
    """Fato do plano (consulta os credores inferidos pelos demais), não derivável do catálogo."""
    assert ORDEM_EXECUCAO[-1] == (Endpoint.CREDORES,)
    for endpoint in _EM_ESCOPO:
        if endpoint is not Endpoint.CREDORES:
            assert _fase(endpoint) < _fase(Endpoint.CREDORES)


def test_liquidacoes_e_compromissos_vem_depois_de_empenhos() -> None:
    assert _fase(Endpoint.LIQUIDACOES) > _fase(Endpoint.EMPENHOS)
    assert _fase(Endpoint.COMPROMISSOS_PAGAR) > _fase(Endpoint.EMPENHOS)


def test_painel_liquidacoes_vem_depois_de_painel_empenhos() -> None:
    assert _fase(Endpoint.PAINEL_LIQUIDACOES) > _fase(Endpoint.PAINEL_EMPENHOS)


def test_hierarquia_da_natureza_da_despesa_e_carregada_de_cima_para_baixo() -> None:
    cadeia = (
        Endpoint.CATEGORIAS,
        Endpoint.GRUPOS,
        Endpoint.MODALIDADES,
        Endpoint.ELEMENTOS,
        Endpoint.SUB_ELEMENTOS,
        Endpoint.ITENS_DESPESA,
    )
    fases = [_fase(ep) for ep in cadeia]
    assert fases == sorted(set(fases)), "cada nível deve vir numa fase estritamente posterior"
    for pai, filho in pairwise(cadeia):
        assert pai in DEPENDENCIAS[filho]


def test_ancestrais_exigidos_pelo_catalogo_vem_antes_do_endpoint() -> None:
    """Deriva do catálogo: um parâmetro ``codX`` obrigatório pede o endpoint do nível ``X``."""
    nivel_do_parametro = {
        "codCategoria": Endpoint.CATEGORIAS,
        "codGrupo": Endpoint.GRUPOS,
        "codModalidade": Endpoint.MODALIDADES,
        "codElemento": Endpoint.ELEMENTOS,
        "codSubElemento": Endpoint.SUB_ELEMENTOS,
    }
    verificados = 0
    for endpoint in _EM_ESCOPO:
        for parametro in ESPECIFICACOES[endpoint].parametros_obrigatorios:
            ancestral = nivel_do_parametro.get(parametro)
            if ancestral is None or ancestral is endpoint:
                continue
            verificados += 1
            assert ancestral in _fecho_transitivo(endpoint), (
                f"{endpoint.value} exige {parametro}, mas não depende de {ancestral.value}"
            )
            assert _fase(ancestral) < _fase(endpoint)
    # subElementos exige 4 ancestrais (categoria a elemento) e itensDespesa, 5 (até subelemento).
    assert verificados == 9


# --- PedidoCarga ----------------------------------------------------------------------------------


def test_pedido_de_arquivo_exige_arquivo() -> None:
    with pytest.raises(ValidationError, match="exige 'arquivo'"):
        PedidoCarga(endpoint=Endpoint.PAINEL_DOTACOES)
    pedido = PedidoCarga(endpoint=Endpoint.PAINEL_DOTACOES, arquivo=Path("dotacoes.csv"))
    assert pedido.arquivo == Path("dotacoes.csv")


def test_pedido_de_api_proibe_arquivo() -> None:
    with pytest.raises(ValidationError, match="não aceita 'arquivo'"):
        PedidoCarga(endpoint=Endpoint.EMPENHOS, arquivo=Path("x.csv"))
    assert PedidoCarga(endpoint=Endpoint.EMPENHOS).arquivo is None


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_regra_do_arquivo_acompanha_o_metodo_de_todos_os_endpoints(endpoint: Endpoint) -> None:
    if ESPECIFICACOES[endpoint].metodo is MetodoRequisicao.FILE:
        with pytest.raises(ValidationError):
            PedidoCarga(endpoint=endpoint)
        assert PedidoCarga(endpoint=endpoint, arquivo=Path("a.csv")).arquivo is not None
    else:
        with pytest.raises(ValidationError):
            PedidoCarga(endpoint=endpoint, arquivo=Path("a.csv"))
        assert PedidoCarga(endpoint=endpoint).arquivo is None


def test_pedido_tem_padroes_e_campos_opcionais() -> None:
    pedido = PedidoCarga(endpoint=Endpoint.EMPENHOS)
    assert pedido.finalidade is FinalidadeRequisicao.PUBLICACAO
    assert pedido.competencia is None
    assert pedido.data_extracao is None


def test_pedido_aceita_competencia_e_data_de_extracao() -> None:
    pedido = PedidoCarga(
        endpoint=Endpoint.PAINEL_EMPENHOS,
        competencia=Competencia(ano=2026, mes=3),
        arquivo=Path("empenhos.csv"),
        data_extracao=date(2026, 3, 31),
        finalidade=FinalidadeRequisicao.DIAGNOSTICO,
    )
    assert pedido.competencia == Competencia(ano=2026, mes=3)
    assert pedido.data_extracao == date(2026, 3, 31)
    assert pedido.finalidade is FinalidadeRequisicao.DIAGNOSTICO


def test_pedido_e_imutavel_e_hashable() -> None:
    pedido = PedidoCarga(endpoint=Endpoint.EMPENHOS)
    with pytest.raises(ValidationError):
        pedido.finalidade = FinalidadeRequisicao.DIAGNOSTICO  # type: ignore[misc]
    assert hash(pedido) == hash(PedidoCarga(endpoint=Endpoint.EMPENHOS))


def test_pedido_recusa_campo_extra() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        PedidoCarga.model_validate({"endpoint": Endpoint.EMPENHOS, "parametros": {}})


@pytest.mark.parametrize(
    "dados",
    [
        {"endpoint": "empenhos"},
        {"endpoint": Endpoint.EMPENHOS, "finalidade": "PUBLICACAO"},
        {"endpoint": Endpoint.EMPENHOS, "finalidade": "OUTRA"},
        {"endpoint": Endpoint.EMPENHOS, "data_extracao": "2026-03-31"},
        {"endpoint": Endpoint.EMPENHOS, "competencia": "2026-03"},
        {"endpoint": Endpoint.PAINEL_DOTACOES, "arquivo": "dotacoes.csv"},
        {"competencia": Competencia(ano=2026, mes=3)},
    ],
    ids=[
        "endpoint-como-texto",
        "finalidade-como-texto",
        "finalidade-desconhecida",
        "data-como-texto",
        "competencia-como-texto",
        "arquivo-como-texto",
        "sem-endpoint",
    ],
)
def test_pedido_modo_estrito_recusa_valores_invalidos(dados: Mapping[str, object]) -> None:
    with pytest.raises(ValidationError):
        PedidoCarga.model_validate(dados)


# --- Protocols de auditoria e de planejamento -----------------------------------------------------


def _gerenciador() -> GerenciadorAuditoria:
    return GerenciadorAuditoria(_fabrica_uow_proibida)


def test_gerenciador_satisfaz_o_protocol_registrador_carga() -> None:
    gerenciador = _gerenciador()
    assert _como_registrador(gerenciador) is gerenciador


def test_planejador_sof_satisfaz_o_protocol_planejador_requisicoes() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08", "34"))
    assert _como_planejador(planejador) is planejador


def test_construir_o_gerenciador_nao_chama_a_fabrica() -> None:
    chamadas: list[str] = []

    def fabrica() -> UnidadeDeTrabalho:
        chamadas.append("chamada")
        raise AssertionError("a fábrica não pode ser chamada ao construir")

    GerenciadorAuditoria(fabrica)
    assert chamadas == []


def test_validacoes_do_gerenciador_falham_antes_de_tocar_na_fabrica() -> None:
    """``ErroIntegridadeInterna`` (e não o ``AssertionError`` da fábrica) prova que nada abriu."""
    gerenciador = _gerenciador()
    with pytest.raises(ErroIntegridadeInterna):
        gerenciador.abrir(
            origem=OrigemDado.PAINEL,
            endpoint=Endpoint.EMPENHOS,
            competencia=Competencia(ano=2026, mes=3),
            tipo=_QUALQUER,
            janela=None,
            parametros={},
        )
    with pytest.raises(ErroIntegridadeInterna):
        gerenciador.registrar_pagina(_QUALQUER, _QUALQUER)
    with pytest.raises(ErroIntegridadeInterna):
        gerenciador.registrar_rejeitados(_QUALQUER, _QUALQUER, [])
    with pytest.raises(ErroIntegridadeInterna):
        gerenciador.finalizar(_QUALQUER)
    with pytest.raises(ErroIntegridadeInterna):
        gerenciador.encerrar_orfas(idade_maxima=timedelta(0))


def test_repr_do_gerenciador_mostra_so_a_quantidade_de_cargas_abertas() -> None:
    assert repr(_gerenciador()) == "GerenciadorAuditoria(cargas_abertas=0)"


def test_repr_do_planejador_mostra_so_o_escopo() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08", "34"))
    texto = repr(planejador)
    assert texto == "PlanejadorRequisicoesSof(cod_empresa='01', orgaos=('08', '34'))"
    for proibido in ("senha", "password", "token", "http", "postgres"):
        assert proibido not in texto.lower()


class _FonteFalsa:
    """``FonteDadosPlanejamento`` em memória."""

    def caminhos_natureza(self, ano: int, nivel: Dimensao) -> list[tuple[str, ...]]:
        _ = ano
        caminho = ("3", "3", "90", "39", "01", "99")
        profundidade = list(Dimensao).index(nivel) - list(Dimensao).index(
            Dimensao.CATEGORIA_DESPESA
        )
        return [caminho[: profundidade + 1]]

    def dotacoes_do_exercicio(self, ano: int, orgaos: Sequence[str]) -> list[tuple[str, ...]]:
        _ = ano
        if "08" not in orgaos:
            return []
        return [("08", "10", "14", "241", "4023", "2813", "3", "3", "50", "39", "08")]

    def empenhos_da_competencia(self, ano: int, mes: int) -> list[tuple[int, str, int]]:
        _ = (ano, mes)
        return [(2024, "01", 1234), (2026, "01", 77)]

    def contratos_do_exercicio(self, ano: int) -> list[tuple[int, str, int]]:
        return [(ano, "01", 5)]

    def credores_inferidos(self) -> list[str]:
        return ["50076064000144", "12345678909"]


_COMPETENCIA: Final = Competencia(ano=2026, mes=3)


def test_planejador_faz_uma_requisicao_por_orgao_preservando_zeros_a_esquerda() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08", "34"))
    pedidos = planejador.planejar(Endpoint.EMPENHOS, _COMPETENCIA)
    assert [p.parametros for p in pedidos] == [
        {"anoEmpenho": "2026", "mesEmpenho": "3", "codEmpresa": "01", "codOrgao": "08"},
        {"anoEmpenho": "2026", "mesEmpenho": "3", "codEmpresa": "01", "codOrgao": "34"},
    ]
    assert all(p.endpoint is Endpoint.EMPENHOS for p in pedidos)


@pytest.mark.parametrize(
    ("endpoint", "esperado"),
    [
        (Endpoint.EMPRESAS, [{"anoExercicio": "2026", "codEmpresa": "01"}]),
        (Endpoint.FUNCOES, [{"anoExercicio": "2026"}]),
        (Endpoint.CONTAS_RECEITA, [{"anoExercicio": "2026"}]),
        (
            Endpoint.MOVIMENTOS_RECEITA,
            [{"anoExercicio": "2026", "mesAteMovimento": "3", "codEmpresa": "01"}],
        ),
        (Endpoint.CONTRATOS, [{"anoContrato": "2026", "codEmpresa": "01", "codOrgao": "08"}]),
        (Endpoint.ORGAOS, [{"anoExercicio": "2026", "codEmpresa": "01", "codOrgao": "08"}]),
        (Endpoint.UNIDADES, [{"anoExercicio": "2026", "codEmpresa": "01", "codOrgao": "08"}]),
    ],
    ids=lambda v: v.value if isinstance(v, Endpoint) else "",
)
def test_planejador_sem_dependencia_de_dados(
    endpoint: Endpoint, esperado: list[dict[str, str]]
) -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",))
    assert [p.parametros for p in planejador.planejar(endpoint, _COMPETENCIA)] == esperado


def test_planejador_usa_a_fonte_de_dados_nos_endpoints_dependentes() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",), fonte=_FonteFalsa())

    def parametros(endpoint: Endpoint) -> list[dict[str, str]]:
        return [p.parametros for p in planejador.planejar(endpoint, _COMPETENCIA)]

    assert parametros(Endpoint.LIQUIDACOES) == [
        {"codEmpenho": "1234", "anoEmpenho": "2024", "codEmpresa": "01"},
        {"codEmpenho": "77", "anoEmpenho": "2026", "codEmpresa": "01"},
    ]
    assert parametros(Endpoint.COMPROMISSOS_PAGAR)[0] == {
        "anoEmpenho": "2024",
        "cdEmpresa": "01",
        "numeroEmpenho": "1234",
    }
    assert parametros(Endpoint.CREDORES_DE_CONTRATO) == [
        {"anoExercicio": "2026", "codEmpresa": "01", "codContrato": "5"}
    ]
    assert parametros(Endpoint.CREDORES) == [{"numCpfCnpj": "50076064000144"}]
    assert parametros(Endpoint.MODALIDADES) == [
        {"anoExercicio": "2026", "codCategoria": "3", "codGrupo": "3"}
    ]
    assert parametros(Endpoint.ITENS_DESPESA) == [
        {
            "anoExercicio": "2026",
            "codCategoria": "3",
            "codGrupo": "3",
            "codModalidade": "90",
            "codElemento": "39",
            "codSubElemento": "01",
        }
    ]
    assert parametros(Endpoint.DESPESAS) == [
        {
            "anoDotacao": "2026",
            "mesDotacao": "3",
            "codEmpresa": "01",
            "codOrgao": "08",
            "codUnidade": "10",
            "codFuncao": "14",
            "codSubFuncao": "241",
            "codPrograma": "4023",
            "codProjetoAtividade": "2813",
            "codCategoria": "3",
            "codGrupo": "3",
            "codModalidade": "50",
            "codElemento": "39",
            "codFonteRecurso": "08",
        }
    ]


def test_planejador_despesas_cai_para_orgao_sem_fonte_ou_sem_dotacoes() -> None:
    sem_fonte = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08", "34"))
    assert [p.parametros for p in sem_fonte.planejar(Endpoint.DESPESAS, _COMPETENCIA)] == [
        {"anoDotacao": "2026", "mesDotacao": "3", "codEmpresa": "01", "codOrgao": "08"},
        {"anoDotacao": "2026", "mesDotacao": "3", "codEmpresa": "01", "codOrgao": "34"},
    ]

    com_fonte_vazia = PlanejadorRequisicoesSof(
        cod_empresa="01", orgaos=("34",), fonte=_FonteFalsa()
    )
    assert [p.parametros for p in com_fonte_vazia.planejar(Endpoint.DESPESAS, _COMPETENCIA)] == [
        {"anoDotacao": "2026", "mesDotacao": "3", "codEmpresa": "01", "codOrgao": "34"},
    ]


class _FonteArvoreEmpenhos(_FonteFalsa):
    """Árvore de natureza com dois ramos para testar a subdivisão de ``empenhos`` (Opção A)."""

    _CAMINHOS: Final[tuple[tuple[str, ...], ...]] = (
        ("3", "3", "90", "39", "01", "1"),
        ("4", "4", "90", "52", "33", "1"),
        ("4", "4", "90", "52", "33", "99"),
        ("4", "4", "90", "52", "34", "1"),
    )

    def caminhos_natureza(self, ano: int, nivel: Dimensao) -> list[tuple[str, ...]]:
        _ = ano
        profundidade = (
            list(Dimensao).index(nivel) - list(Dimensao).index(Dimensao.CATEGORIA_DESPESA) + 1
        )
        vistos: dict[tuple[str, ...], None] = {}
        for caminho in self._CAMINHOS:
            vistos.setdefault(caminho[:profundidade], None)
        return list(vistos)


def test_planejador_subdivide_empenhos_nivel_a_nivel_ate_item_despesa() -> None:
    planejador = PlanejadorRequisicoesSof(
        cod_empresa="01", orgaos=("34",), fonte=_FonteArvoreEmpenhos()
    )
    comp = Competencia(ano=2021, mes=12)
    base = PedidoExtracao(
        endpoint=Endpoint.EMPENHOS,
        parametros={"anoEmpenho": "2021", "mesEmpenho": "12", "codEmpresa": "01", "codOrgao": "34"},
        pagina_inicial=64,
    )

    nivel1 = planejador.subdividir(base, comp)
    assert [p.parametros["codCategoria"] for p in nivel1] == ["3", "4"]
    assert all(p.pagina_inicial == 1 for p in nivel1)

    cat4 = nivel1[1]
    nivel2 = planejador.subdividir(cat4, comp)
    assert [p.parametros["codGrupo"] for p in nivel2] == ["4"]
    nivel3 = planejador.subdividir(nivel2[0], comp)
    assert [p.parametros["codModalidade"] for p in nivel3] == ["90"]
    nivel4 = planejador.subdividir(nivel3[0], comp)
    assert [p.parametros["codElemento"] for p in nivel4] == ["52"]
    nivel5 = planejador.subdividir(nivel4[0], comp)
    assert [p.parametros["codSubElemento"] for p in nivel5] == ["33", "34"]
    nivel6 = planejador.subdividir(nivel5[0], comp)
    assert [p.parametros["codItemDespesa"] for p in nivel6] == ["1", "99"]
    # No último nível não há mais como subdividir.
    assert planejador.subdividir(nivel6[1], comp) == []

    # Outros endpoints (ou sem fonte) não subdividem.
    outro = PedidoExtracao(endpoint=Endpoint.CONTRATOS, parametros={"anoContrato": "2021"})
    assert planejador.subdividir(outro, comp) == []
    assert PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("34",)).subdividir(base, comp) == []


@pytest.mark.parametrize(
    "endpoint",
    [ep for ep in _EM_ESCOPO if ESPECIFICACOES[ep].origem is OrigemDado.SOF_API],
    ids=lambda e: e.value,
)
def test_todo_pedido_planejado_tem_os_parametros_obrigatorios_do_catalogo(
    endpoint: Endpoint,
) -> None:
    planejador = PlanejadorRequisicoesSof(
        cod_empresa="01", orgaos=("08", "34"), fonte=_FonteFalsa()
    )
    pedidos = planejador.planejar(endpoint, _COMPETENCIA)
    assert pedidos
    for pedido in pedidos:
        assert set(ESPECIFICACOES[endpoint].parametros_obrigatorios) <= set(pedido.parametros)


@pytest.mark.parametrize(
    "endpoint",
    [
        Endpoint.LIQUIDACOES,
        Endpoint.COMPROMISSOS_PAGAR,
        Endpoint.CREDORES_DE_CONTRATO,
        Endpoint.CREDORES,
        Endpoint.GRUPOS,
        Endpoint.ITENS_DESPESA,
    ],
    ids=lambda e: e.value,
)
def test_planejador_sem_fonte_recusa_endpoint_que_depende_do_banco(endpoint: Endpoint) -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",))
    with pytest.raises(ErroConfiguracao):
        planejador.planejar(endpoint, _COMPETENCIA)


@pytest.mark.parametrize("endpoint", _PAINEL, ids=lambda e: e.value)
def test_planejador_recusa_fontes_de_arquivo(endpoint: Endpoint) -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",))
    with pytest.raises(ErroIntegridadeInterna):
        planejador.planejar(endpoint, _COMPETENCIA)


# --- Fluxo de executar com registrador, extrator e unidade de trabalho em memória --------------


class _RegistradorFalso:
    """``RegistradorCarga`` em memória; o status final usa ``calcular_status``."""

    def __init__(self) -> None:
        self.paginas: list[PaginaBruta] = []
        self.rejeitados: list[RegistroRejeitado] = []
        self.avisos: list[RegistroRejeitado] = []
        self.finalizacoes: list[dict[str, Any]] = []
        self.contexto: ContextoCarga | None = None

    def abrir(
        self,
        *,
        origem: OrigemDado,
        endpoint: Endpoint,
        competencia: Competencia | None,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> ContextoCarga:
        _ = (tipo, janela, parametros)
        self.contexto = ContextoCarga(
            id_carga=7,
            origem=origem,
            endpoint=endpoint,
            competencia=competencia,
            codigo_execucao="X:Y:Z:00000000",
        )
        return self.contexto

    def registrar_pagina(
        self, contexto: ContextoCarga, pagina: PaginaBruta
    ) -> ReferenciaRequisicao:
        # Como uq_requisicao_pagina no banco: a mesma página que estava ERRO_HTTP é substituída.
        for indice, anterior in enumerate(self.paginas):
            if (
                anterior.status_sof is StatusSof.ERRO_HTTP
                and anterior.pedido.parametros == pagina.pedido.parametros
                and anterior.num_pagina == pagina.num_pagina
            ):
                self.paginas[indice] = pagina
                return ReferenciaRequisicao(id_requisicao=indice + 1, id_carga=contexto.id_carga)
        self.paginas.append(pagina)
        return ReferenciaRequisicao(id_requisicao=len(self.paginas), id_carga=contexto.id_carga)

    def registrar_rejeitados(
        self,
        contexto: ContextoCarga,
        referencia: ReferenciaRequisicao,
        rejeitados: Sequence[RegistroRejeitado],
    ) -> int:
        _ = (contexto, referencia)
        self.rejeitados.extend(rejeitados)
        return len(rejeitados)

    def registrar_avisos(
        self,
        contexto: ContextoCarga,
        referencia: ReferenciaRequisicao,
        avisos: Sequence[RegistroRejeitado],
    ) -> int:
        _ = (contexto, referencia)
        self.avisos.extend(avisos)
        return len(avisos)

    def finalizar(
        self,
        contexto: ContextoCarga,
        *,
        linhas_inseridas: int = 0,
        linhas_atualizadas: int = 0,
        erro: BaseException | None = None,
    ) -> ResumoCarga:
        self.finalizacoes.append(
            {"inseridas": linhas_inseridas, "atualizadas": linhas_atualizadas, "erro": erro}
        )
        por_status: dict[StatusSof, int] = {}
        for pagina in self.paginas:
            por_status[pagina.status_sof] = por_status.get(pagina.status_sof, 0) + 1
        status = calcular_status(
            paginas_por_status=por_status,
            qtd_rejeitados=len(self.rejeitados),
            houve_excecao=erro is not None,
        )
        return ResumoCarga(
            id_carga=contexto.id_carga,
            status=status,
            codigos_execucao=[contexto.codigo_execucao],
            contagens=ContagensCarga(
                qtd_requisicoes=len(self.paginas),
                qtd_linhas_inseridas=linhas_inseridas,
                qtd_linhas_atualizadas=linhas_atualizadas,
                qtd_linhas_rejeitadas=len(self.rejeitados),
            ),
            mensagens=[] if erro is None else [str(erro)],
        )

    def encerrar_orfas(self, *, idade_maxima: timedelta) -> int:
        _ = idade_maxima
        return 0


class _DimensoesFalsas:
    def __init__(self) -> None:
        self.membros: list[MembroDimensao] = []
        self._sks: dict[ChaveNatural, int] = {}

    def resolver(
        self, membros: Sequence[MembroDimensao], *, id_carga: int
    ) -> Mapping[ChaveNatural, int]:
        _ = id_carga
        self.membros.extend(membros)
        sks: dict[ChaveNatural, int] = {}

        def visitar(chave: ChaveNatural) -> None:
            sks[chave] = self._sks.setdefault(chave, len(self._sks) + 100)
            for valor in chave.valores:
                if isinstance(valor, ChaveNatural):
                    visitar(valor)

        for membro in membros:
            visitar(membro.chave)
        return sks


class _FatosFalsos:
    def __init__(self) -> None:
        self.inseridas: list[tuple[str, list[dict[str, Any]]]] = []
        self.pontes: list[tuple[str, list[dict[str, Any]], tuple[str, ...]]] = []

    def inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int:
        self.inseridas.append((tabela, [dict(li) for li in linhas]))
        return len(linhas)

    def sincronizar_ponte(
        self,
        tabela: str,
        linhas: Sequence[Mapping[str, Any]],
        *,
        id_carga: int,
        colunas_grupo: Sequence[str],
        grupos: Sequence[Mapping[str, Any]] | None = None,
    ) -> int:
        _ = (id_carga, grupos)
        self.pontes.append((tabela, [dict(li) for li in linhas], tuple(colunas_grupo)))
        return len(linhas)


class _UnidadeFalsa:
    def __init__(self) -> None:
        self.dimensoes = _DimensoesFalsas()
        self.fatos = _FatosFalsos()
        self.carga: Any = None
        self.commits = 0

    def __enter__(self) -> _UnidadeFalsa:
        return self

    def __exit__(self, *exc: object) -> None:
        if not exc or exc[0] is None:
            self.commits += 1


class _ExtratorFalso:
    """Devolve as páginas montadas pelo teste; um ``ErroRequisicao`` na lista é levantado."""

    def __init__(self, respostas: Mapping[str, list[dict[str, ValorJson]] | ErroRequisicao]):
        self._respostas = respostas

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        resposta = self._respostas[str(sorted(pedido.parametros.items()))]
        if isinstance(resposta, ErroRequisicao):
            raise resposta
        agora = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)
        yield PaginaBruta(
            pedido=pedido,
            num_pagina=1,
            metodo=MetodoRequisicao.GET,
            url_sem_credencial="https://sof.exemplo.invalid/v4",
            http_status=200,
            status_sof=StatusSof.OK if resposta else StatusSof.SEM_REGISTROS,
            mensagem_sof=None,
            qtd_paginas=1,
            payload={"itens": list(resposta)},
            registros=resposta,
            iniciado_em=agora,
            finalizado_em=agora,
        )


def _pipeline_com_fakes(
    classe: type[PipelineBase],
    *,
    extratores: Mapping[OrigemDado, Extrator],
    planejador: PlanejadorRequisicoes | None = None,
    **extras: Any,
) -> tuple[Pipeline, _RegistradorFalso, _UnidadeFalsa]:
    registrador = _RegistradorFalso()
    unidade = _UnidadeFalsa()
    pipeline = classe(
        registrador=registrador,
        fabrica_uow=lambda: cast("UnidadeDeTrabalho", unidade),
        extratores=extratores,
        planejador=planejador or PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",)),
        cod_empresa_escopo="01",
        relogio=lambda: datetime(2026, 3, 31, 12, 0, tzinfo=UTC),
        **extras,
    )
    return cast("Pipeline", pipeline), registrador, unidade


def test_executar_painel_liquidacoes_grava_as_linhas_com_sk_resolvida_e_contexto() -> None:
    arquivo = Path(__file__).parents[1] / "fixtures" / "painel" / "liquidacoes.csv"
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineLiquidacoes,
        extratores={OrigemDado.PAINEL: LeitorArquivoPainel(Configuracao(_env_file=None))},
    )
    resumo = pipeline.executar(
        PedidoCarga(
            endpoint=Endpoint.PAINEL_LIQUIDACOES, arquivo=arquivo, data_extracao=date(2099, 4, 30)
        )
    )

    assert resumo.status is StatusCarga.SUCESSO
    assert registrador.contexto is not None
    assert registrador.contexto.competencia == Competencia(ano=2099, mes=4)
    [pagina] = registrador.paginas
    assert pagina.pedido.parametros == {"anoReferencia": "2099"}
    [(tabela, linhas)] = unidade.fatos.inseridas
    assert tabela == "f_liquidacao"
    assert len(linhas) == 3
    for linha in linhas:
        assert isinstance(linha["sk_empenho"], int)
        assert (linha["id_carga"], linha["id_requisicao"]) == (7, 1)
        assert linha["cod_origem_dado"] == "PAINEL"
        assert linha["extraido_em"] == pagina.finalizado_em
    assert unidade.commits == 1
    assert registrador.finalizacoes == [{"inseridas": 3, "atualizadas": 0, "erro": None}]


def test_executar_credores_de_contrato_sincroniza_a_ponte_por_contrato() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",), fonte=_FonteFalsa())
    pedido_planejado = planejador.planejar(Endpoint.CREDORES_DE_CONTRATO, _COMPETENCIA)[0]
    extrator = _ExtratorFalso(
        {
            str(sorted(pedido_planejado.parametros.items())): [
                {"numCpfCnpj": "50076064000144", "txtRazaoSocial": "ACME", "txtTipoNatureza": "J"},
                {"numCpfCnpj": "123"},
            ]
        }
    )
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineContratos, extratores={OrigemDado.SOF_API: extrator}, planejador=planejador
    )
    resumo = pipeline.executar(
        PedidoCarga(endpoint=Endpoint.CREDORES_DE_CONTRATO, competencia=_COMPETENCIA)
    )

    assert resumo.status is StatusCarga.PARCIAL
    assert [r.categoria_erro for r in registrador.rejeitados] == [CategoriaErro.NORMALIZACAO_VALOR]
    [(tabela, linhas, grupo)] = unidade.fatos.pontes
    assert tabela == "b_contrato_credor"
    assert grupo == ("sk_contrato", "cod_origem_dado")
    assert linhas == [
        {
            "sk_contrato": linhas[0]["sk_contrato"],
            "sk_credor": linhas[0]["sk_credor"],
            "cod_origem_dado": "SOF_API",
            "id_carga": 7,
        }
    ]
    assert {m.chave.dimensao for m in unidade.dimensoes.membros} == {
        Dimensao.CONTRATO,
        Dimensao.CREDOR,
    }


def test_falha_de_requisicao_vira_pagina_erro_http_e_a_carga_segue() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    pedidos = [
        PedidoExtracao(endpoint=Endpoint.FUNCOES, parametros={"anoExercicio": "2026"}),
        PedidoExtracao(
            endpoint=Endpoint.FUNCOES, parametros={"anoExercicio": "2026", "codFuncao": "14"}
        ),
    ]
    planejador.planejar.return_value = pedidos
    extrator = _ExtratorFalso(
        {
            str(sorted(pedidos[0].parametros.items())): ErroRequisicao("HTTP 503 persistente"),
            str(sorted(pedidos[1].parametros.items())): [
                {"codFuncao": "14", "txtDescricaoFuncao": "DIREITOS DA CIDADANIA"}
            ],
        }
    )
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineCatalogos, extratores={OrigemDado.SOF_API: extrator}, planejador=planejador
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.PARCIAL
    assert [p.status_sof for p in registrador.paginas] == [StatusSof.ERRO_HTTP, StatusSof.OK]
    assert registrador.paginas[0].mensagem_sof == "HTTP 503 persistente"
    [membro] = unidade.dimensoes.membros
    assert membro.atributos == {"desc_funcao": "DIREITOS DA CIDADANIA"}
    assert registrador.finalizacoes[-1]["atualizadas"] == 1


# --- Repescagem dos pedidos com falha transitória ------------------------------------------------

_INSTANTE_ERRO: Final = datetime(2026, 3, 31, 11, 59, tzinfo=UTC)
_URL_ERRO: Final = "https://sof.exemplo.invalid/v4/funcoes?anoExercicio=2026&numPagina=1"


def _erro(http_status: int | None, mensagem: str = "falha simulada") -> ErroRequisicao:
    return ErroRequisicao(
        mensagem,
        url_sem_credencial=_URL_ERRO,
        http_status=http_status,
        iniciado_em=_INSTANTE_ERRO,
        finalizado_em=_INSTANTE_ERRO + timedelta(seconds=30),
    )


class _ExtratorSequencial:
    """Cada chamada a ``extrair`` consome a próxima sequência de páginas do pedido.

    Uma sequência é a lista das páginas a partir de ``pedido.pagina_inicial``: cada item é a
    lista de registros da página ou um ``ErroRequisicao``, levantado naquela página.
    """

    def __init__(
        self, roteiro: Mapping[str, list[list[list[dict[str, ValorJson]] | ErroRequisicao]]]
    ) -> None:
        self._roteiro = {chave: list(sequencias) for chave, sequencias in roteiro.items()}
        self.chamadas: list[tuple[str, int]] = []

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        chave = str(sorted(pedido.parametros.items()))
        self.chamadas.append((chave, pedido.pagina_inicial))
        paginas = self._roteiro[chave].pop(0)
        agora = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)
        for deslocamento, item in enumerate(paginas):
            if isinstance(item, ErroRequisicao):
                raise item
            yield PaginaBruta(
                pedido=pedido,
                num_pagina=pedido.pagina_inicial + deslocamento,
                metodo=MetodoRequisicao.GET,
                url_sem_credencial="https://sof.exemplo.invalid/v4",
                http_status=200,
                status_sof=StatusSof.OK,
                mensagem_sof=None,
                qtd_paginas=9,
                payload={"itens": list(item)},
                registros=item,
                iniciado_em=agora,
                finalizado_em=agora,
            )


def _pedidos_funcoes(planejador: MagicMock, *codigos: str) -> list[PedidoExtracao]:
    pedidos = [
        PedidoExtracao(
            endpoint=Endpoint.FUNCOES, parametros={"anoExercicio": "2026", "codFuncao": codigo}
        )
        for codigo in codigos
    ]
    planejador.planejar.return_value = pedidos
    return pedidos


def _funcao(codigo: str) -> list[dict[str, ValorJson]]:
    return [{"codFuncao": codigo, "txtDescricaoFuncao": f"FUNCAO {codigo}"}]


def test_pagina_erro_http_guarda_url_status_e_instantes_do_erro() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    [pedido] = _pedidos_funcoes(planejador, "14")
    extrator = _ExtratorSequencial({str(sorted(pedido.parametros.items())): [[_erro(404)]]})
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineCatalogos, extratores={OrigemDado.SOF_API: extrator}, planejador=planejador
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.ERRO
    [pagina] = registrador.paginas
    assert (pagina.status_sof, pagina.http_status, pagina.url_sem_credencial) == (
        StatusSof.ERRO_HTTP,
        404,
        _URL_ERRO,
    )
    assert (pagina.iniciado_em, pagina.finalizado_em) == (
        _INSTANTE_ERRO,
        _INSTANTE_ERRO + timedelta(seconds=30),
    )


def test_repescagem_recupera_falha_transitoria_e_a_carga_fica_sucesso() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    pedido_a, pedido_b = _pedidos_funcoes(planejador, "08", "14")
    chave_a = str(sorted(pedido_a.parametros.items()))
    chave_b = str(sorted(pedido_b.parametros.items()))
    extrator = _ExtratorSequencial(
        {
            chave_a: [[_erro(500)], [_erro(None, "timeout")], [_funcao("08")]],
            chave_b: [[_funcao("14")]],
        }
    )
    esperas: list[float] = []
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        rodadas_repescagem=3,
        espera_repescagem_s=60.0,
        dormir=esperas.append,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.SUCESSO
    assert esperas == [60.0, 120.0]
    assert extrator.chamadas == [(chave_a, 1), (chave_b, 1), (chave_a, 1), (chave_a, 1)]
    assert [p.status_sof for p in registrador.paginas] == [StatusSof.OK, StatusSof.OK]
    assert len(unidade.dimensoes.membros) == 2


def test_repescagem_nao_repete_http_4xx_nem_passa_do_limite_de_rodadas() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    pedido_404, pedido_503 = _pedidos_funcoes(planejador, "08", "14")
    chave_404 = str(sorted(pedido_404.parametros.items()))
    chave_503 = str(sorted(pedido_503.parametros.items()))
    extrator = _ExtratorSequencial(
        {chave_404: [[_erro(404)]], chave_503: [[_erro(503)], [_erro(503)], [_erro(503)]]}
    )
    esperas: list[float] = []
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        rodadas_repescagem=2,
        espera_repescagem_s=5.0,
        dormir=esperas.append,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.ERRO
    assert esperas == [5.0, 10.0]
    assert [chave for chave, _ in extrator.chamadas].count(chave_404) == 1
    assert [chave for chave, _ in extrator.chamadas].count(chave_503) == 3
    assert [(p.status_sof, p.http_status) for p in registrador.paginas] == [
        (StatusSof.ERRO_HTTP, 404),
        (StatusSof.ERRO_HTTP, 503),
    ]


def test_repescagem_retoma_o_pedido_paginado_na_pagina_que_falhou() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    [pedido] = _pedidos_funcoes(planejador, "08")
    chave = str(sorted(pedido.parametros.items()))
    extrator = _ExtratorSequencial(
        {chave: [[_funcao("08"), _erro(502)], [_funcao("08"), _funcao("08")]]}
    )
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        rodadas_repescagem=1,
        dormir=lambda _: None,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.SUCESSO
    assert extrator.chamadas == [(chave, 1), (chave, 2)]
    assert [(p.num_pagina, p.status_sof) for p in registrador.paginas] == [
        (1, StatusSof.OK),
        (2, StatusSof.OK),
        (3, StatusSof.OK),
    ]


class _ExtratorLento:
    """Demora em cada pedido e mede quantos downloads estiveram em andamento ao mesmo tempo."""

    def __init__(self, falhar: frozenset[str] = frozenset()) -> None:
        self._trava = threading.Lock()
        self._em_andamento = 0
        self.maximo_simultaneo = 0
        self._falhar = falhar

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        with self._trava:
            self._em_andamento += 1
            self.maximo_simultaneo = max(self.maximo_simultaneo, self._em_andamento)
        try:
            time.sleep(0.05)
            codigo = pedido.parametros["codFuncao"]
            if codigo in self._falhar:
                raise _erro(503)
        finally:
            with self._trava:
                self._em_andamento -= 1
        agora = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)
        registros = _funcao(codigo)
        yield PaginaBruta(
            pedido=pedido,
            num_pagina=1,
            metodo=MetodoRequisicao.GET,
            url_sem_credencial="https://sof.exemplo.invalid/v4",
            http_status=200,
            status_sof=StatusSof.OK,
            mensagem_sof=None,
            qtd_paginas=1,
            payload={"itens": list(registros)},
            registros=registros,
            iniciado_em=agora,
            finalizado_em=agora,
        )


def test_download_concorrente_grava_na_ordem_dos_pedidos() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    codigos = [f"{n:02d}" for n in range(1, 13)]
    _pedidos_funcoes(planejador, *codigos)
    extrator = _ExtratorLento()
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        concorrencia=4,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.SUCESSO
    assert 1 < extrator.maximo_simultaneo <= 4
    assert [p.pedido.parametros["codFuncao"] for p in registrador.paginas] == codigos
    assert len(unidade.dimensoes.membros) == len(codigos)


def test_download_concorrente_registra_falha_e_repesca() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    _pedidos_funcoes(planejador, "01", "02", "03")
    extrator = _ExtratorLento(falhar=frozenset({"02"}))
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        concorrencia=3,
        rodadas_repescagem=1,
        dormir=lambda _: None,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.FUNCOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.PARCIAL
    assert [(p.pedido.parametros["codFuncao"], p.status_sof) for p in registrador.paginas] == [
        ("01", StatusSof.OK),
        ("02", StatusSof.ERRO_HTTP),
        ("03", StatusSof.OK),
    ]
    assert registrador.paginas[1].http_status == 503


def test_concorrencia_menor_que_um_e_recusada() -> None:
    with pytest.raises(ErroIntegridadeInterna):
        _pipeline_com_fakes(PipelineCatalogos, extratores={}, concorrencia=0)


def test_repescagem_recusa_rodadas_ou_espera_negativas() -> None:
    with pytest.raises(ErroIntegridadeInterna):
        _pipeline_com_fakes(PipelineCatalogos, extratores={}, rodadas_repescagem=-1)
    with pytest.raises(ErroIntegridadeInterna):
        _pipeline_com_fakes(PipelineCatalogos, extratores={}, espera_repescagem_s=-1.0)


def test_aviso_de_qualidade_e_registrado_sem_tornar_a_carga_parcial() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    pedido = PedidoExtracao(endpoint=Endpoint.COMPROMISSOS_PAGAR, parametros={"anoEmpenho": "2026"})
    planejador.planejar.return_value = [pedido]
    extrator = _ExtratorFalso(
        {
            str(sorted(pedido.parametros.items())): [
                {
                    "anoEmpenho": 2026,
                    "numeroEmpenho": 10,
                    "codigoEmpresa": 1,
                    "numeroDocumento": "NF 1",
                    "dataEmissao": "10/11/2026 00:00:00",
                    "dataVencimento": "01/11/2026 00:00:00",
                    "valorPago": 100,
                }
            ]
        }
    )
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineCompromissos, extratores={OrigemDado.SOF_API: extrator}, planejador=planejador
    )
    resumo = pipeline.executar(
        PedidoCarga(endpoint=Endpoint.COMPROMISSOS_PAGAR, competencia=_COMPETENCIA)
    )

    assert resumo.status is StatusCarga.SUCESSO
    assert registrador.rejeitados == []
    [aviso] = registrador.avisos
    assert aviso.categoria_erro is CategoriaErro.AVISO_QUALIDADE
    [(tabela, linhas)] = unidade.fatos.inseridas
    assert (tabela, len(linhas)) == ("f_compromisso_pagar_snapshot", 1)
    compromisso = next(
        m for m in unidade.dimensoes.membros if m.chave.dimensao is Dimensao.COMPROMISSO_PAGAR
    )
    assert compromisso.atributos["data_vencimento"] is None


def test_erro_do_pacote_encerra_a_carga_como_erro_e_devolve_o_resumo() -> None:
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    planejador.planejar.side_effect = ErroConfiguracao("sem banco")
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineCatalogos,
        extratores={OrigemDado.SOF_API: MagicMock(spec=Extrator)},
        planejador=planejador,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.GRUPOS, competencia=_COMPETENCIA))
    assert resumo.status is StatusCarga.ERRO
    assert resumo.mensagens == ["sem banco"]
    assert isinstance(registrador.finalizacoes[0]["erro"], ErroConfiguracao)


def test_endpoint_sof_sem_competencia_e_recusado_antes_de_abrir_a_carga() -> None:
    pipeline, registrador, _ = _pipeline_com_fakes(
        PipelineEmpenhos, extratores={OrigemDado.SOF_API: MagicMock(spec=Extrator)}
    )
    with pytest.raises(ErroIntegridadeInterna):
        pipeline.executar(PedidoCarga(endpoint=Endpoint.EMPENHOS))
    assert registrador.contexto is None


def test_planejador_guarda_a_ordem_dos_orgaos() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("90", "08", "34"))
    assert "orgaos=('90', '08', '34')" in repr(planejador)


# --- Documentação ---------------------------------------------------------------------------------


def _endpoints_sof_api() -> Iterator[Endpoint]:
    return (ep for ep in Endpoint if ESPECIFICACOES[ep].origem is OrigemDado.SOF_API)


def test_a_tabela_do_planejador_cobre_os_24_endpoints_sof_api() -> None:
    sof_api = list(_endpoints_sof_api())
    assert len(sof_api) == 24
    documentacao = modulo_planejamento.__doc__
    assert documentacao is not None
    for endpoint in sof_api:
        padrao = rf"(?<![A-Za-z]){re.escape(endpoint.value)}(?![A-Za-z])"
        assert re.search(padrao, documentacao), (
            f"{endpoint.value} falta na docstring de planejamento"
        )


def test_a_docstring_do_planejador_tambem_cita_os_jsons_do_painel() -> None:
    documentacao = modulo_planejamento.__doc__
    assert documentacao is not None
    for endpoint in _PAINEL:
        assert endpoint.value in documentacao


@pytest.mark.parametrize(
    "termo",
    ["ERRO", "PARCIAL", "SUCESSO", "codigo_execucao", "chave_ano", "chave_mes"],
)
def test_a_docstring_de_audit_documenta_os_termos_centrais(termo: str) -> None:
    documentacao = modulo_audit.__doc__
    assert documentacao is not None
    assert termo in documentacao


class _ExtratorEmPaginas:
    """Devolve uma página por lista de registros, na ordem."""

    def __init__(self, paginas: list[list[dict[str, ValorJson]]]) -> None:
        self._paginas = paginas

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        agora = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)
        for numero, registros in enumerate(self._paginas, start=1):
            yield PaginaBruta(
                pedido=pedido,
                num_pagina=numero,
                metodo=MetodoRequisicao.GET,
                url_sem_credencial="https://sof.exemplo.invalid/v4",
                http_status=200,
                status_sof=StatusSof.OK,
                mensagem_sof=None,
                qtd_paginas=len(self._paginas),
                payload={"itens": list(registros)},
                registros=registros,
                iniciado_em=agora,
                finalizado_em=agora,
            )


def test_ordinal_registro_nao_reinicia_entre_paginas_da_mesma_carga() -> None:
    """Evita violar ``uq_liquidacao_natural``/``uq_fcs_snapshot``/``uq_fcps_snapshot``."""
    parametros = {"anoEmpenho": "2024", "codEmpenho": "9", "codEmpresa": "1"}
    pedido = PedidoExtracao(endpoint=Endpoint.LIQUIDACOES, parametros=parametros)
    planejador = MagicMock(spec=PlanejadorRequisicoes)
    planejador.planejar.return_value = [pedido]
    pagina: list[dict[str, ValorJson]] = [
        {"codLiquidacao": 1, "anoLiquidacao": 2024},
        {"codLiquidacao": 1, "anoLiquidacao": 2024},
    ]
    extrator = _ExtratorEmPaginas([pagina, pagina[:1]])
    pipeline, _, unidade = _pipeline_com_fakes(
        PipelineLiquidacoes, extratores={OrigemDado.SOF_API: extrator}, planejador=planejador
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.LIQUIDACOES, competencia=_COMPETENCIA))

    assert resumo.status is StatusCarga.SUCESSO
    ordinais = [
        [linha["ordinal_registro"] for linha in linhas] for _, linhas in unidade.fatos.inseridas
    ]
    assert ordinais == [[1, 2], [3]]


def _item_empenho(
    cod_empenho: int,
    *,
    cat: str = "3",
    grp: str = "3",
    mod: str = "90",
    ele: str = "39",
) -> dict[str, ValorJson]:
    return {
        "anoEmpenho": 2021,
        "mesEmpenho": 12,
        "codEmpresa": "01",
        "codOrgao": "34",
        "codUnidade": "10",
        "codFuncao": "14",
        "codSubFuncao": "422",
        "codPrograma": "3013",
        "codProjetoAtividade": "6178",
        "codEmpenho": cod_empenho,
        "codCategoria": cat,
        "codGrupo": grp,
        "codModalidade": mod,
        "codElemento": ele,
        "codFonteRecurso": "00",
    }


def test_empenhos_subdivide_pagina_com_502_isola_combinacao_quebrada_e_deduplica() -> None:
    """Opção A: após falhar na página 2, subdivide até isolar 4.4.90.52.33 item 99 e não duplica."""
    comp = Competencia(ano=2021, mes=12)
    planejador = PlanejadorRequisicoesSof(
        cod_empresa="01", orgaos=("34",), fonte=_FonteArvoreEmpenhos()
    )
    emp_pag1 = _item_empenho(100, cat="3", grp="3", mod="90", ele="39")
    emp_depois_cat3 = _item_empenho(200, cat="3", grp="3", mod="90", ele="39")
    emp_sub34 = _item_empenho(300, cat="4", grp="4", mod="90", ele="52")
    emp_sub33_item1 = _item_empenho(400, cat="4", grp="4", mod="90", ele="52")

    class _ExtratorEmpenhosQuebrado:
        def __init__(self) -> None:
            self.consultas: list[dict[str, str]] = []

        def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
            p = dict(pedido.parametros)
            self.consultas.append(p)
            agora = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)

            def _pag(num: int, itens: list[dict[str, ValorJson]], qtd: int = 1) -> PaginaBruta:
                return PaginaBruta(
                    pedido=pedido,
                    num_pagina=num,
                    metodo=MetodoRequisicao.GET,
                    url_sem_credencial="https://sof.exemplo.invalid/v4/empenhos",
                    http_status=200,
                    status_sof=StatusSof.OK if itens else StatusSof.SEM_REGISTROS,
                    mensagem_sof=None,
                    qtd_paginas=qtd,
                    payload={"lstEmpenhos": list(itens)},
                    registros=itens,
                    iniciado_em=agora,
                    finalizado_em=agora,
                )

            # Pedido inicial por órgão: página 1 entra (emp 100), página 2 dá 502 sempre.
            if "codCategoria" not in p:
                if pedido.pagina_inicial == 1:
                    yield _pag(1, [emp_pag1], qtd=2)
                raise _erro(502, "HTTP 502 persistente na página 2")

            # Ramo 3 (Despesas Correntes): repete emp 100 (já gravado) e traz o novo emp 200.
            if p["codCategoria"] == "3":
                yield _pag(1, [emp_pag1, emp_depois_cat3])
                return

            # Ramo 4.4.90.52.34: responde OK (emp 300).
            if p.get("codSubElemento") == "34":
                yield _pag(1, [emp_sub34])
                return

            # Ramo 4.4.90.52.33: item 1 responde OK (emp 400); item 99 (e ancestrais) dá 502.
            if p.get("codSubElemento") == "33" and p.get("codItemDespesa") == "1":
                yield _pag(1, [emp_sub33_item1])
                return

            raise _erro(502, "HTTP 502 persistente no registro quebrado")

    extrator = _ExtratorEmpenhosQuebrado()
    pipeline, registrador, unidade = _pipeline_com_fakes(
        PipelineEmpenhos,
        extratores={OrigemDado.SOF_API: extrator},
        planejador=planejador,
        rodadas_repescagem=1,
        dormir=lambda _: None,
    )
    resumo = pipeline.executar(PedidoCarga(endpoint=Endpoint.EMPENHOS, competencia=comp))

    assert resumo.status is StatusCarga.PARCIAL
    linhas = [linha for _, lote in unidade.fatos.inseridas for linha in lote]
    # 4 empenhos distintos gravados exatamente uma vez cada (emp 100 não foi duplicado).
    assert len(linhas) == 4
    assert len({linha["sk_empenho"] for linha in linhas}) == 4
    assert resumo.contagens.qtd_linhas_inseridas == 4
    # A folha quebrada (item 99 de 4.4.90.52.33) ficou registrada em etl_requisicao como ERRO_HTTP.
    folhas_erro = [
        pag.pedido.parametros
        for pag in registrador.paginas
        if pag.status_sof is StatusSof.ERRO_HTTP and pag.pedido.parametros.get("codItemDespesa")
    ]
    assert folhas_erro == [
        {
            "anoEmpenho": "2021",
            "mesEmpenho": "12",
            "codEmpresa": "01",
            "codOrgao": "34",
            "codCategoria": "4",
            "codGrupo": "4",
            "codModalidade": "90",
            "codElemento": "52",
            "codSubElemento": "33",
            "codItemDespesa": "99",
        }
    ]
