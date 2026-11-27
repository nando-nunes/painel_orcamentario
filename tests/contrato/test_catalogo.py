"""Contrato de ``smdhc_etl.domain.catalogo`` com ``cfg_endpoint`` e as funções do DDL.

``ESPECIFICACOES`` deve repetir as linhas de ``cfg_endpoint``, as chaves ``v_chave_ano`` e
``v_chave_mes`` de ``validar_origem_requisicao()`` e os argumentos dos 13 triggers
``validar_contexto_fato``.
"""

import json
from dataclasses import FrozenInstanceError

import pytest
from apoio.ddl_catalogo import Catalogo, LinhaInsert, carregar_catalogo

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint, EspecificacaoEndpoint
from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado

FORA_DO_ESCOPO_FASE1 = {
    Endpoint.PAINEL_EXECUCAO,
    Endpoint.PAINEL_CONTRATOS,
    Endpoint.CADASTRO_CONTRATOS,
}


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _linhas(catalogo: Catalogo) -> dict[str, LinhaInsert]:
    return {str(linha["cod_endpoint"]): linha for linha in catalogo.endpoints}


def _lista_json(texto: object) -> tuple[str, ...]:
    assert isinstance(texto, str)
    lista = json.loads(texto)
    assert isinstance(lista, list)
    assert all(isinstance(item, str) for item in lista)
    return tuple(lista)


def test_endpoint_igual_aos_31_codigos_de_cfg_endpoint(catalogo: Catalogo) -> None:
    codigos = tuple(str(linha["cod_endpoint"]) for linha in catalogo.endpoints)
    assert len(codigos) == 31
    assert tuple(membro.value for membro in Endpoint) == codigos


def test_especificacoes_cobrem_todos_os_endpoints_na_ordem_do_ddl() -> None:
    assert len(ESPECIFICACOES) == 31
    assert tuple(ESPECIFICACOES) == tuple(Endpoint)
    assert all(chave is spec.endpoint for chave, spec in ESPECIFICACOES.items())


@pytest.mark.parametrize("endpoint", list(Endpoint), ids=lambda e: e.value)
def test_especificacao_igual_a_linha_de_cfg_endpoint(
    catalogo: Catalogo, endpoint: Endpoint
) -> None:
    linha = _linhas(catalogo)[endpoint.value]
    spec = ESPECIFICACOES[endpoint]
    cod_origem = linha["cod_origem_dado"]
    assert isinstance(cod_origem, str)
    assert spec.origem is OrigemDado(cod_origem)
    assert spec.caminho == linha["caminho"]
    assert spec.lista_retorno == linha["nome_lista_retorno"]
    assert spec.lista_alternativa == linha["nome_lista_alternativo"]
    assert spec.parametros_obrigatorios == _lista_json(linha["parametros_obrigatorios"])
    assert spec.parametros_ao_menos_um == _lista_json(linha["parametros_ao_menos_um"])
    assert spec.paginado is linha["paginado"]


@pytest.mark.parametrize("endpoint", list(Endpoint), ids=lambda e: e.value)
def test_metodo_e_get_so_com_base_url(catalogo: Catalogo, endpoint: Endpoint) -> None:
    """O DDL não tem coluna de método: endpoints de arquivo não têm ``base_url`` nem caminho."""
    linha = _linhas(catalogo)[endpoint.value]
    esperado = MetodoRequisicao.GET if linha["base_url"] is not None else MetodoRequisicao.FILE
    assert ESPECIFICACOES[endpoint].metodo is esperado
    assert (ESPECIFICACOES[endpoint].caminho is not None) is (esperado is MetodoRequisicao.GET)


def test_metodo_file_so_nas_fontes_de_arquivo() -> None:
    arquivos = {e for e, s in ESPECIFICACOES.items() if s.metodo is MetodoRequisicao.FILE}
    assert len(arquivos) == 7
    assert {ESPECIFICACOES[e].origem for e in arquivos} == {
        OrigemDado.PAINEL,
        OrigemDado.CADASTRO,
    }
    assert all(
        s.origem is OrigemDado.SOF_API for e, s in ESPECIFICACOES.items() if e not in arquivos
    )


@pytest.mark.parametrize("endpoint", list(Endpoint), ids=lambda e: e.value)
def test_chaves_de_ano_e_mes_iguais_as_de_validar_origem_requisicao(
    catalogo: Catalogo, endpoint: Endpoint
) -> None:
    assert catalogo.chave_ano is not None
    assert catalogo.chave_mes is not None
    spec = ESPECIFICACOES[endpoint]
    assert spec.chave_ano == catalogo.chave_ano.chave_para(endpoint.value)
    assert spec.chave_mes == catalogo.chave_mes.chave_para(endpoint.value)


def test_chaves_do_ddl_so_citam_endpoints_do_catalogo(catalogo: Catalogo) -> None:
    assert catalogo.chave_ano is not None
    assert catalogo.chave_mes is not None
    codigos = {e.value for e in Endpoint}
    assert {e for e, _ in catalogo.chave_ano.pares} <= codigos
    assert {e for e, _ in catalogo.chave_mes.pares} <= codigos


def test_treze_triggers_de_fato_e_cada_fato_so_nos_endpoints_que_ele_aceita(
    catalogo: Catalogo,
) -> None:
    triggers = catalogo.triggers_fato
    assert len(triggers) == 13
    for trigger in triggers:
        aceitos = {Endpoint(codigo) for codigo in trigger.argumentos}
        com_o_fato = {e for e, s in ESPECIFICACOES.items() if trigger.tabela in s.tabelas_destino}
        assert com_o_fato == aceitos, trigger.tabela


def test_toda_tabela_de_fato_nos_destinos_tem_trigger(catalogo: Catalogo) -> None:
    fatos = {t.tabela for t in catalogo.triggers_fato}
    destinos = {tab for s in ESPECIFICACOES.values() for tab in s.tabelas_destino}
    assert {tab for tab in destinos if tab.startswith("f_")} <= fatos
    assert fatos <= destinos


def test_tabelas_destino_existem_no_ddl(catalogo: Catalogo) -> None:
    existentes = {t.nome for t in catalogo.tabelas}
    for endpoint, spec in ESPECIFICACOES.items():
        assert spec.tabelas_destino, endpoint
        assert len(set(spec.tabelas_destino)) == len(spec.tabelas_destino), endpoint
        assert set(spec.tabelas_destino) <= existentes, endpoint


def test_vinte_e_oito_endpoints_no_escopo_da_fase_1() -> None:
    fora = {e for e, s in ESPECIFICACOES.items() if not s.escopo_fase1}
    assert sum(s.escopo_fase1 for s in ESPECIFICACOES.values()) == 28
    assert fora == FORA_DO_ESCOPO_FASE1


def test_especificacoes_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        ESPECIFICACOES[Endpoint.DESPESAS] = ESPECIFICACOES[Endpoint.EMPENHOS]  # type: ignore[index]
    with pytest.raises(TypeError):
        del ESPECIFICACOES[Endpoint.DESPESAS]  # type: ignore[attr-defined]


def test_especificacao_e_imutavel() -> None:
    spec: EspecificacaoEndpoint = ESPECIFICACOES[Endpoint.DESPESAS]
    with pytest.raises(FrozenInstanceError):
        spec.paginado = False  # type: ignore[misc]  # dataclass congelada
