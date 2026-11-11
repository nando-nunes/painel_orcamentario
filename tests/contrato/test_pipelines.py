"""Contrato de ``pipelines`` (orquestrador, base, planejador) e de ``audit`` (sem banco, sem rede).

- ``PIPELINES``, ``DEPENDENCIAS`` e ``ORDEM_EXECUCAO`` cobrem exatamente os 30 endpoints com
  ``escopo_fase1=True`` de ``ESPECIFICACOES``; os três fora de escopo não aparecem.
- As 9 classes de pipeline satisfazem o ``Protocol`` ``Pipeline`` (conferido pelo mypy em
  ``_como_pipeline``), herdam de ``PipelineBase`` e têm ``executar`` stub.
- A ordem de execução respeita as dependências (fase estritamente anterior) e a estrutura das
  ondas do plano.
- ``PedidoCarga`` valida o arquivo conforme o método do endpoint e recusa valores inválidos.
- ``GerenciadorAuditoria`` e ``PlanejadorRequisicoesSof`` satisfazem os ``Protocol`` e têm stubs.

Um fixture automático bloqueia ``socket.connect`` e ``psycopg.Connection.connect``: se algum teste
tentasse conectar, falharia na hora.
"""

from __future__ import annotations

import re
import socket
from collections.abc import Iterable, Iterator, Mapping
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, cast
from unittest.mock import MagicMock

import pytest
from psycopg import Connection
from pydantic import ValidationError

import smdhc_etl.audit as modulo_audit
import smdhc_etl.pipelines.planejamento as modulo_planejamento
from smdhc_etl.audit import GerenciadorAuditoria, RegistradorCarga
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import FinalidadeRequisicao, MetodoRequisicao, OrigemDado
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.pipelines.base import PedidoCarga, Pipeline, PipelineBase
from smdhc_etl.pipelines.cartoes import PipelineCartoes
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
    PipelineCartoes,
)
_QUALQUER: Any = None
"""Argumento que os stubs nunca leem: eles levantam ``NotImplementedError`` antes de usá-lo."""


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
        return PedidoCarga(endpoint=endpoint, arquivo=Path("entrada.json"))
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


def test_catalogo_tem_30_endpoints_em_escopo_e_3_fora() -> None:
    assert len(_EM_ESCOPO) == 30
    assert set(Endpoint) - set(_EM_ESCOPO) == FORA_DO_ESCOPO_FASE1


def test_pipelines_cobre_exatamente_os_endpoints_em_escopo_na_ordem_de_endpoint() -> None:
    assert len(PIPELINES) == 30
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


def test_ha_nove_classes_de_pipeline_e_sao_as_do_mapa() -> None:
    assert len(_CLASSES) == 9
    assert len(set(_CLASSES)) == 9
    assert _como_objetos(PIPELINES.values()) == _como_objetos(_CLASSES)


# --- Classes: endpoints, Protocol, base, stub e repr ----------------------------------------------


def test_endpoints_das_classes_sao_disjuntos_e_a_uniao_sao_os_30() -> None:
    uniao: set[Endpoint] = set()
    for classe in _CLASSES:
        assert classe.endpoints, f"{classe.__name__} não declara endpoints"
        assert uniao.isdisjoint(classe.endpoints), f"{classe.__name__} repete endpoints"
        uniao |= classe.endpoints
    assert uniao == set(_EM_ESCOPO)
    assert sum(len(classe.endpoints) for classe in _CLASSES) == 30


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
        PipelineCartoes: {
            Endpoint.MOVIMENTO_CARTOES_DE_DESPESA,
            Endpoint.CARTOES_DE_DESPESAS,
        },
    }
    assert set(esperado) == set(_CLASSES)
    for classe, endpoints in esperado.items():
        assert set(classe.endpoints) == endpoints, classe.__name__


def test_cada_classe_satisfaz_o_protocol_pipeline() -> None:
    """Conformidade estática (mypy) das nove classes, sem passar pelo orquestrador."""
    classes = (
        _como_pipeline(PipelineCatalogos),
        _como_pipeline(PipelineDotacoes),
        _como_pipeline(PipelineReservas),
        _como_pipeline(PipelineEmpenhos),
        _como_pipeline(PipelineLiquidacoes),
        _como_pipeline(PipelineCompromissos),
        _como_pipeline(PipelineContratos),
        _como_pipeline(PipelineReceitas),
        _como_pipeline(PipelineCartoes),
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
def test_executar_e_stub_para_todos_os_endpoints_da_classe(classe: type[PipelineBase]) -> None:
    pipeline = _instanciar(classe)
    for endpoint in sorted(classe.endpoints):
        with pytest.raises(NotImplementedError):
            pipeline.executar(_pedido(endpoint))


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


def test_dependencias_tem_30_entradas_na_ordem_de_endpoint() -> None:
    assert len(DEPENDENCIAS) == 30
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
    assert len(todos) == 30
    assert len(set(todos)) == 30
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

    ``credores`` e ``cartoesDeDespesas`` também gravam só ``d_*``, mas não têm ``chave_ano`` (não
    são do exercício); ``credores`` fica na última fase, tratada no teste seguinte.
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
    assert Endpoint.CARTOES_DE_DESPESAS not in catalogos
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
    pedido = PedidoCarga(endpoint=Endpoint.PAINEL_DOTACOES, arquivo=Path("dotacoes.json"))
    assert pedido.arquivo == Path("dotacoes.json")


def test_pedido_de_api_proibe_arquivo() -> None:
    with pytest.raises(ValidationError, match="não aceita 'arquivo'"):
        PedidoCarga(endpoint=Endpoint.EMPENHOS, arquivo=Path("x.json"))
    assert PedidoCarga(endpoint=Endpoint.EMPENHOS).arquivo is None


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_regra_do_arquivo_acompanha_o_metodo_de_todos_os_endpoints(endpoint: Endpoint) -> None:
    if ESPECIFICACOES[endpoint].metodo is MetodoRequisicao.FILE:
        with pytest.raises(ValidationError):
            PedidoCarga(endpoint=endpoint)
        assert PedidoCarga(endpoint=endpoint, arquivo=Path("a.json")).arquivo is not None
    else:
        with pytest.raises(ValidationError):
            PedidoCarga(endpoint=endpoint, arquivo=Path("a.json"))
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
        arquivo=Path("empenhos.json"),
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
        {"endpoint": Endpoint.PAINEL_DOTACOES, "arquivo": "dotacoes.json"},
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


def test_metodos_de_io_do_gerenciador_sao_stubs_que_nao_tocam_na_fabrica() -> None:
    """``NotImplementedError`` (e não o ``AssertionError`` da fábrica) prova que nada foi aberto."""
    gerenciador = _gerenciador()
    with pytest.raises(NotImplementedError):
        gerenciador.abrir(
            origem=OrigemDado.SOF_API,
            endpoint=Endpoint.EMPENHOS,
            competencia=Competencia(ano=2026, mes=3),
            tipo=_QUALQUER,
            janela=None,
            parametros={},
        )
    with pytest.raises(NotImplementedError):
        gerenciador.registrar_pagina(_QUALQUER, _QUALQUER)
    with pytest.raises(NotImplementedError):
        gerenciador.registrar_rejeitados(_QUALQUER, _QUALQUER, [])
    with pytest.raises(NotImplementedError):
        gerenciador.finalizar(_QUALQUER)
    with pytest.raises(NotImplementedError):
        gerenciador.encerrar_orfas(idade_maxima=timedelta(hours=6))


def test_repr_do_gerenciador_mostra_so_a_quantidade_de_cargas_abertas() -> None:
    assert repr(_gerenciador()) == "GerenciadorAuditoria(cargas_abertas=0)"


def test_repr_do_planejador_mostra_so_o_escopo() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08", "34"))
    texto = repr(planejador)
    assert texto == "PlanejadorRequisicoesSof(cod_empresa='01', orgaos=('08', '34'))"
    for proibido in ("senha", "password", "token", "http", "postgres"):
        assert proibido not in texto.lower()


def test_planejar_e_stub() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("08",))
    with pytest.raises(NotImplementedError):
        planejador.planejar(Endpoint.EMPENHOS, Competencia(ano=2026, mes=3))


def test_planejador_guarda_a_ordem_dos_orgaos() -> None:
    planejador = PlanejadorRequisicoesSof(cod_empresa="01", orgaos=("90", "08", "34"))
    assert "orgaos=('90', '08', '34')" in repr(planejador)


# --- Documentação ---------------------------------------------------------------------------------


def _endpoints_sof_api() -> Iterator[Endpoint]:
    return (ep for ep in Endpoint if ESPECIFICACOES[ep].origem is OrigemDado.SOF_API)


def test_a_tabela_do_planejador_cobre_os_26_endpoints_sof_api() -> None:
    sof_api = list(_endpoints_sof_api())
    assert len(sof_api) == 26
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
