"""Contrato de ``transformers.registro`` com o catálogo de endpoints e com ``Transformador``.

``TRANSFORMADORES`` tem uma classe para cada endpoint em escopo (28). Cada classe satisfaz o
``Protocol`` ``Transformador`` e declara o endpoint, as tabelas, os modelos de linha e as dimensões
que produz, tudo conferido contra ``ESPECIFICACOES`` (que já é conferida com o DDL). O
comportamento de cada transformador com dados está nas especificações e nos testes de fluxo.
"""

import inspect
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES, ChaveNatural, Dimensao
from smdhc_etl.domain.enums import CategoriaErro
from smdhc_etl.domain.modelos import ContextoTransformacao
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.transformers.base import Transformador
from smdhc_etl.transformers.facts import MODELOS_FATO, MODELOS_PONTE
from smdhc_etl.transformers.registro import TRANSFORMADORES, TransformadorLiquidacoesSof

FORA_DO_ESCOPO_FASE1 = {
    Endpoint.PAINEL_EXECUCAO,
    Endpoint.PAINEL_CONTRATOS,
    Endpoint.CADASTRO_CONTRATOS,
}
_EM_ESCOPO = tuple(e for e, spec in ESPECIFICACOES.items() if spec.escopo_fase1)
_PREFIXOS_DE_LINHA = ("f_", "b_")


def _aceita(transformador: Transformador[Any]) -> Transformador[Any]:
    """Só compila (mypy) se o argumento satisfizer o ``Protocol`` ``Transformador``."""
    return transformador


def _classe(endpoint: Endpoint) -> Any:
    """A classe registrada, vista como ``Any`` para ler ``ENDPOINT``, ``TABELAS_SAIDA`` e outros."""
    return TRANSFORMADORES[endpoint]


def _construir(endpoint: Endpoint) -> Transformador[Any]:
    return _aceita(TRANSFORMADORES[endpoint]())


def _contexto(endpoint: Endpoint) -> ContextoTransformacao:
    return ContextoTransformacao(id_carga=1, endpoint=endpoint, competencia=None)


def test_transformadores_tem_os_28_endpoints_em_escopo_na_ordem_do_catalogo() -> None:
    assert len(TRANSFORMADORES) == 28
    assert set(TRANSFORMADORES) == set(Endpoint) - FORA_DO_ESCOPO_FASE1
    assert tuple(TRANSFORMADORES) == _EM_ESCOPO


def test_transformadores_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        TRANSFORMADORES[Endpoint.EMPRESAS] = TRANSFORMADORES[Endpoint.ORGAOS]  # type: ignore[index]


def test_classe_concreta_satisfaz_o_protocol_transformador() -> None:
    """Conformidade estática de uma classe concreta, sem passar pelo registro."""
    assert _aceita(TransformadorLiquidacoesSof())


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_endpoint_da_classe_e_a_chave_do_registro(endpoint: Endpoint) -> None:
    assert _classe(endpoint).ENDPOINT is endpoint


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_classe_satisfaz_estruturalmente_o_protocol_transformador(endpoint: Endpoint) -> None:
    transformador = _construir(endpoint)
    assert isinstance(transformador, _classe(endpoint))
    assinatura = inspect.signature(transformador.transformar)
    assert list(assinatura.parameters) == ["registros", "contexto"]


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_construtor_nao_recebe_argumentos(endpoint: Endpoint) -> None:
    """A empresa do escopo vem de ``contexto.cod_empresa_escopo``, não do construtor."""
    construtor: Callable[..., Any] = TRANSFORMADORES[endpoint]
    assert construtor() is not None
    with pytest.raises(TypeError):
        construtor("01")
    with pytest.raises(TypeError):
        construtor(cod_empresa_escopo="01")


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_tabelas_de_saida_sao_as_tabelas_destino_do_catalogo(endpoint: Endpoint) -> None:
    saida = _classe(endpoint).TABELAS_SAIDA
    destino = ESPECIFICACOES[endpoint].tabelas_destino
    assert len(set(destino)) == len(destino)
    assert saida == set(destino)


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_modelos_de_linha_sao_as_tabelas_de_fato_e_ponte_da_saida(endpoint: Endpoint) -> None:
    classe = _classe(endpoint)
    modelos = classe.MODELOS_LINHA
    assert len(set(modelos)) == len(modelos)
    assert set(modelos) <= {*MODELOS_FATO, *MODELOS_PONTE}
    assert {m.TABELA for m in modelos} <= classe.TABELAS_SAIDA
    de_linha = {t for t in classe.TABELAS_SAIDA if t.startswith(_PREFIXOS_DE_LINHA)}
    assert {m.TABELA for m in modelos} == de_linha


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_dimensoes_de_saida_incluem_as_tabelas_d_da_saida(endpoint: Endpoint) -> None:
    classe = _classe(endpoint)
    tabelas_d = {t for t in classe.TABELAS_SAIDA if t.startswith("d_")}
    produzidas = {DIMENSOES[d].tabela for d in classe.DIMENSOES_SAIDA}
    assert tabelas_d <= produzidas
    if not classe.MODELOS_LINHA:
        assert tabelas_d, "endpoint de catálogo sem linhas deve produzir membros de uma dimensão"


def test_toda_tabela_de_fato_ou_ponte_dos_endpoints_em_escopo_tem_transformador() -> None:
    esperadas = {
        t
        for endpoint in _EM_ESCOPO
        for t in ESPECIFICACOES[endpoint].tabelas_destino
        if t.startswith(_PREFIXOS_DE_LINHA)
    }
    produzidas = {
        modelo.TABELA for endpoint in _EM_ESCOPO for modelo in _classe(endpoint).MODELOS_LINHA
    }
    assert esperadas
    assert esperadas <= produzidas
    assert produzidas == esperadas


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_transformar_sem_registros_devolve_resultado_vazio(endpoint: Endpoint) -> None:
    resultado = _construir(endpoint).transformar([], _contexto(endpoint))
    assert (resultado.membros, resultado.linhas, resultado.rejeitados) == ([], [], [])


def test_transformador_orgaos_usa_empresa_do_filtro_na_chave() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.ORGAOS,
        competencia=Competencia(ano=2026, mes=3),
        parametros={"anoExercicio": "2026", "codEmpresa": "1", "codOrgao": "8"},
    )
    resultado = TRANSFORMADORES[Endpoint.ORGAOS]().transformar(
        [{"codOrgao": "8", "txtDescricaoOrgao": "Fundo Municipal do Idoso"}], contexto
    )

    [membro] = resultado.membros
    assert membro.chave.dimensao is Dimensao.ORGAO
    assert membro.chave.valores[-1] == "08"
    empresa = membro.chave.valores[1]
    assert isinstance(empresa, ChaveNatural)
    assert empresa.valores == (2026, "01")
    assert membro.atributos == {"desc_orgao": "Fundo Municipal do Idoso"}


@pytest.mark.parametrize("endpoint", _EM_ESCOPO, ids=lambda e: e.value)
def test_transformar_recusa_contexto_de_outro_endpoint(endpoint: Endpoint) -> None:
    outro = next(e for e in _EM_ESCOPO if e is not endpoint)
    with pytest.raises(ErroIntegridadeInterna):
        _construir(endpoint).transformar([{}], _contexto(outro))


# Os itens de ``despesas`` e ``despesasCredor`` não têm identidade própria (só valores, todos
# opcionais): um item vazio é válido e vira uma linha.
_COM_IDENTIDADE = tuple(
    e for e in _EM_ESCOPO if e not in {Endpoint.DESPESAS, Endpoint.DESPESAS_CREDOR}
)


@pytest.mark.parametrize("endpoint", _COM_IDENTIDADE, ids=lambda e: e.value)
def test_registro_que_nao_e_do_endpoint_vira_um_rejeitado_e_nao_gera_linha_nem_membro(
    endpoint: Endpoint,
) -> None:
    """Um registro sem os campos da fonte é recusado, isolado, na tabela de rejeição da classe."""
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=endpoint,
        competencia=Competencia(ano=2026, mes=3),
        data_extracao=date(2026, 3, 31),
        parametros=_PARAMETROS_COMPLETOS,
    )
    registro: dict[str, ValorJson] = {"campo": object.__name__, "ANO_EPH": True}
    resultado = _construir(endpoint).transformar([registro], contexto)
    assert resultado.linhas == []
    assert resultado.membros == []
    [rejeitado] = resultado.rejeitados
    assert rejeitado.dados_rejeitados == registro
    assert rejeitado.tabela_destino == _classe(endpoint).TABELA_REJEICAO
    assert rejeitado.motivo_erro


_PARAMETROS_COMPLETOS: dict[str, str] = {
    "anoExercicio": "2026",
    "codCategoria": "3",
    "codGrupo": "3",
    "codModalidade": "90",
    "codElemento": "39",
    "codSubElemento": "1",
    "codOrgao": "8",
    "codEmpresa": "1",
    "codContrato": "5",
}


def test_sub_elementos_aceita_aliases_e_desinverte_codigo_e_descricao() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.SUB_ELEMENTOS,
        competencia=Competencia(ano=2026, mes=3),
        parametros=_PARAMETROS_COMPLETOS,
    )
    registros: list[dict[str, ValorJson]] = [
        {"subElemento": "SERVICOS DE TERCEIROS", "txtDescricaoSubElemento": "05"},
        {"codSubElemento": 12, "txtDescricaoSubElemento": "LOCACAO DE IMOVEIS"},
    ]
    resultado = TRANSFORMADORES[Endpoint.SUB_ELEMENTOS]().transformar(registros, contexto)
    assert resultado.rejeitados == []
    assert len(resultado.membros) == 2
    assert resultado.membros[0].chave.valores[-1] == "05"
    assert resultado.membros[0].atributos == {"desc_subelemento": "SERVICOS DE TERCEIROS"}
    assert resultado.membros[1].chave.valores[-1] == "12"
    assert resultado.membros[1].atributos == {"desc_subelemento": "LOCACAO DE IMOVEIS"}


def test_compromissos_pagar_aceita_codigos_mistos_e_valores_com_ponto_decimal() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.COMPROMISSOS_PAGAR,
        competencia=Competencia(ano=2026, mes=3),
    )
    registro: dict[str, ValorJson] = {
        "anoEmpenho": "2026",
        "numeroEmpenho": "1234",
        "codigoEmpresa": "01",
        "numeroDocumento": "567",
        "dataEmissao": "29/01/2026 00:00:00",
        "valorDocumento": "1500.50",
        "valorCancelado": Decimal("10.25"),
        "valorPago": 400,
    }
    resultado = TRANSFORMADORES[Endpoint.COMPROMISSOS_PAGAR]().transformar([registro], contexto)
    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert linha.val_documento == Decimal("1500.50")
    assert linha.val_cancelado == Decimal("10.25")
    assert linha.val_pago == Decimal("400.00")


def _compromisso(**campos: ValorJson) -> dict[str, ValorJson]:
    return {"anoEmpenho": 2026, "numeroEmpenho": 1234, "codigoEmpresa": 1, **campos}


def _transformar_compromissos(registros: list[dict[str, ValorJson]]) -> Any:
    contexto = ContextoTransformacao(
        id_carga=1, endpoint=Endpoint.COMPROMISSOS_PAGAR, competencia=Competencia(ano=2026, mes=11)
    )
    return TRANSFORMADORES[Endpoint.COMPROMISSOS_PAGAR]().transformar(registros, contexto)


@pytest.mark.parametrize(
    ("bruto", "gravado"),
    [
        ("3ª Parcela ", "3ª Parcela"),
        ("19/07/36100078-3", "19/07/36100078-3"),
        ("22000052-0", "22000052-0"),
        (567, "567"),
    ],
)
def test_compromissos_pagar_aceita_numero_documento_textual_da_api(
    bruto: ValorJson, gravado: str
) -> None:
    resultado = _transformar_compromissos([_compromisso(numeroDocumento=bruto)])
    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert linha.sk_compromisso.valores == (f"2026|01|1234|{gravado}||",)
    membro = next(m for m in resultado.membros if m.chave == linha.sk_compromisso)
    assert membro.atributos["numero_documento"] == gravado


def test_compromissos_pagar_escapa_o_separador_na_chave_e_nlp_zero_vira_ausente() -> None:
    resultado = _transformar_compromissos(
        [
            _compromisso(numeroDocumento="SEI nº #{154547350|1"),
            _compromisso(numeroDocumento="A\\B"),
            _compromisso(numeroDocumento="NF 10", anoNLP=0, nrNLP=0),
        ]
    )
    assert resultado.rejeitados == []
    assert [linha.sk_compromisso.valores for linha in resultado.linhas] == [
        ("2026|01|1234|SEI nº #{154547350\\|1||",),
        ("2026|01|1234|A\\\\B||",),
        ("2026|01|1234|NF 10||",),
    ]
    membro = next(m for m in resultado.membros if m.chave == resultado.linhas[0].sk_compromisso)
    assert membro.atributos["numero_documento"] == "SEI nº #{154547350|1"


def test_compromissos_pagar_vencimento_anterior_a_emissao_grava_nulo_e_avisa() -> None:
    suspeito = _compromisso(
        numeroDocumento="1",
        dataEmissao="10/11/2026 00:00:00",
        dataVencimento="01/11/2026 00:00:00",
        valorPago=250,
    )
    normal = _compromisso(
        numeroDocumento="2",
        dataEmissao="10/11/2026 00:00:00",
        dataVencimento="20/11/2026 00:00:00",
    )
    resultado = _transformar_compromissos([suspeito, normal])

    assert resultado.rejeitados == []
    assert len(resultado.linhas) == 2
    assert resultado.linhas[0].val_pago == Decimal("250.00")
    por_documento = {
        m.atributos["numero_documento"]: m
        for m in resultado.membros
        if m.chave.dimensao is Dimensao.COMPROMISSO_PAGAR
    }
    assert por_documento["1"].atributos["data_vencimento"] is None
    assert por_documento["1"].atributos["data_emissao"] == "2026-11-10"
    assert por_documento["2"].atributos["data_vencimento"] == "2026-11-20"
    [aviso] = resultado.avisos
    assert aviso.categoria_erro is CategoriaErro.AVISO_QUALIDADE
    assert "chk_comp_vencimento" in aviso.motivo_erro
    assert "NULL" in aviso.motivo_erro
    assert aviso.dados_rejeitados["dataVencimento"] == "01/11/2026 00:00:00"
    assert aviso.chave_registro is not None
    assert "numeroDocumento=1" in aviso.chave_registro


def test_compromissos_pagar_vencimento_igual_ou_posterior_nao_gera_aviso() -> None:
    resultado = _transformar_compromissos(
        [
            _compromisso(
                numeroDocumento="1",
                dataEmissao="10/11/2026 00:00:00",
                dataVencimento="10/11/2026 00:00:00",
            )
        ]
    )
    assert resultado.avisos == []
    assert resultado.rejeitados == []


def test_empenhos_sof_popula_sk_funcao_e_sk_natureza_despesa_quando_presentes() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.EMPENHOS,
        competencia=Competencia(ano=2021, mes=12),
    )
    registro: dict[str, ValorJson] = {
        "anoEmpenho": 2021,
        "codEmpresa": "01",
        "codEmpenho": 3466,
        "codOrgao": "90",
        "codUnidade": "10",
        "codFuncao": "8",
        "codSubFuncao": "243",
        "codPrograma": "3013",
        "codProjetoAtividade": "6160",
        "codCategoria": "3",
        "codGrupo": "3",
        "codModalidade": "50",
        "codElemento": "39",
        "codFonteRecurso": "05",
    }
    resultado = TRANSFORMADORES[Endpoint.EMPENHOS]().transformar([registro], contexto)

    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert linha.sk_funcao == ChaveNatural(dimensao=Dimensao.FUNCAO, valores=(2021, "08"))
    assert linha.sk_natureza_despesa == ChaveNatural(
        dimensao=Dimensao.NATUREZA_DESPESA, valores=(2021, "33503900")
    )
    membro_nat = next(m for m in resultado.membros if m.chave.dimensao is Dimensao.NATUREZA_DESPESA)
    assert not membro_nat.inferido
    assert membro_nat.atributos["cod_cta_desp_sof"] == "33503900"
    assert membro_nat.atributos["sk_categoria_despesa"] == ChaveNatural(
        dimensao=Dimensao.CATEGORIA_DESPESA, valores=(2021, "3")
    )
    assert isinstance(membro_nat.atributos["sk_elemento"], ChaveNatural)
    assert membro_nat.atributos["sk_elemento"].valores[-1] == "39"
    assert any(m.chave == linha.sk_funcao and m.inferido for m in resultado.membros)


def test_empenhos_sof_mantem_none_para_virar_menos_um_quando_funcao_ou_natureza_ausente() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.EMPENHOS,
        competencia=Competencia(ano=2021, mes=12),
    )
    registro: dict[str, ValorJson] = {
        "anoEmpenho": 2021,
        "codEmpresa": "01",
        "codEmpenho": 9999,
        "codOrgao": "34",
        "codFuncao": "",
        "codCategoria": "3",
        "codGrupo": "3",
        "codModalidade": "90",
        # codElemento ausente -> natureza incompleta -> None (gravado -1)
    }
    resultado = TRANSFORMADORES[Endpoint.EMPENHOS]().transformar([registro], contexto)

    assert resultado.rejeitados == []
    [linha] = resultado.linhas
    assert linha.sk_funcao is None
    assert linha.sk_natureza_despesa is None
    assert not any(m.chave.dimensao is Dimensao.FUNCAO for m in resultado.membros)
    assert not any(m.chave.dimensao is Dimensao.NATUREZA_DESPESA for m in resultado.membros)
