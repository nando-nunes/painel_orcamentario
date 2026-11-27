"""Propriedades do resumo financeiro de um processo (``resumir_financeiro``).

Este arquivo reúne as estratégias Hypothesis de linhas de empenho e de contratos que as
propriedades 5, 6, 7 e 13 compartilham. As tarefas 3.14 a 3.16 acrescentam suas propriedades abaixo
da Property 5, reaproveitando os helpers da seção "Estratégias".
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, NamedTuple, get_args, get_origin

from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import BaseModel
from pydantic.fields import FieldInfo
from test_dashboard_processos_catalogo import _linha

from smdhc_etl.services import dashboard_processos
from smdhc_etl.services.dashboard_processos import (
    LIMITE_VALOR_CONTRATO_PLAUSIVEL,
    CatalogoInfo,
    LinhaEmpenho,
    RespostaProcessoSei,
    SecaoCompromissos,
    SecaoContratos,
    SecaoLiquidacoes,
    SecaoReservas,
    mapear_compromissos,
    mapear_contratos,
    mapear_liquidacoes,
    mapear_reservas,
    montar_cabecalho,
    paginar_empenhos,
    resumir_financeiro,
    secao_compromissos_indisponivel,
    secao_contratos_indisponivel,
    secao_liquidacoes_indisponivel,
    secao_reservas_indisponivel,
)

COD_PROCESSO = "6074202600047317"
_CENTAVO = Decimal("0.01")

# --- Estratégias (reutilizadas pelas propriedades 6, 7 e 13) ----------------------------------


def dinheiro_st(*, minimo: int = 0, maximo: int = 10**11) -> st.SearchStrategy[Decimal]:
    """``Decimal`` com exatamente 2 casas, de ``minimo`` a ``maximo`` centavos."""
    return st.integers(min_value=minimo, max_value=maximo).map(lambda c: Decimal(c) * _CENTAVO)


def dinheiro_opcional_st(
    *, minimo: int = 0, maximo: int = 10**11
) -> st.SearchStrategy[Decimal | None]:
    """Como ``dinheiro_st``, com ``None`` (coluna nula da view) entre os valores."""
    return st.one_of(st.none(), dinheiro_st(minimo=minimo, maximo=maximo))


def linha_empenho(**sobrescritas: Any) -> LinhaEmpenho:
    """``LinhaEmpenho`` a partir do construtor de linhas brutas do teste do catálogo."""
    return LinhaEmpenho(**_linha(cod_processo=COD_PROCESSO, **sobrescritas))


@st.composite
def linhas_empenho_st(draw: st.DrawFn, *, cod_empenho: int = 1) -> LinhaEmpenho:
    """Um empenho com valores de 2 casas e as colunas opcionais ora nulas, ora preenchidas.

    ``val_empenhado_liquido`` aceita valor negativo (a coluna do SOF_API pode destoar da conta).
    """
    return linha_empenho(
        ano_empenho=draw(st.integers(min_value=2021, max_value=2026)),
        cod_empenho=cod_empenho,
        data_emissao=draw(st.one_of(st.none(), st.dates(date(2021, 1, 1), date(2026, 12, 31)))),
        cod_origem_dado=draw(st.sampled_from(["PAINEL", "SOF_API"])),
        val_total_empenhado=draw(dinheiro_st()),
        val_anulado_empenho=draw(dinheiro_st()),
        val_empenhado_liquido=draw(dinheiro_opcional_st(minimo=-(10**11))),
        val_liquidado=draw(dinheiro_st()),
        val_liquidado_restos=draw(dinheiro_opcional_st()),
        val_pago_exercicio=draw(dinheiro_st()),
        val_pago_restos=draw(dinheiro_opcional_st()),
    )


@st.composite
def linhas_do_processo_st(
    draw: st.DrawFn, *, min_size: int = 1, max_size: int = 12
) -> list[LinhaEmpenho]:
    """Empenhos de um mesmo processo, com ``cod_empenho`` distintos e anos variados."""
    quantidade = draw(st.integers(min_value=min_size, max_value=max_size))
    return [draw(linhas_empenho_st(cod_empenho=codigo)) for codigo in range(1, quantidade + 1)]


def contrato_bruto(**sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``vw_contrato_atual`` como o repositório a entrega a ``mapear_contratos``."""
    base: dict[str, Any] = {
        "nk_contrato": "1",
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
        "desc_orgao": "Secretaria A",
        "objeto": "Prestação de serviços",
        "data_assinatura": date(2026, 1, 10),
        "data_inicio_vigencia": date(2026, 1, 15),
        "data_fim_vigencia": date(2027, 1, 14),
        "valor_principal": Decimal("1000.00"),
        "valor_aditamentos": None,
        "valor_reajustes": None,
        "valor_anulacao": None,
    }
    base.update(sobrescritas)
    return base


_TETO_CENTAVOS = int(LIMITE_VALOR_CONTRATO_PLAUSIVEL / _CENTAVO)


@st.composite
def contratos_brutos_st(
    draw: st.DrawFn, *, suspeitos: bool | None = None, max_size: int = 6
) -> list[dict[str, Any]]:
    """Linhas de contrato. ``suspeitos`` força (``True``), proíbe (``False``) ou mistura (``None``)
    valores de ``valor_principal`` acima do teto de plausibilidade."""
    plausivel = dinheiro_st(maximo=_TETO_CENTAVOS // 2)
    implausivel = dinheiro_st(minimo=_TETO_CENTAVOS * 2, maximo=_TETO_CENTAVOS * 1000)
    principal = {
        None: st.one_of(plausivel, implausivel),
        False: plausivel,
        True: implausivel,
    }[suspeitos]
    linhas: list[dict[str, Any]] = []
    for codigo in range(1, draw(st.integers(min_value=0, max_value=max_size)) + 1):
        linhas.append(
            contrato_bruto(
                nk_contrato=str(codigo),
                valor_principal=draw(principal),
                valor_aditamentos=draw(dinheiro_opcional_st(maximo=_TETO_CENTAVOS // 100)),
                valor_reajustes=draw(dinheiro_opcional_st(maximo=_TETO_CENTAVOS // 100)),
                valor_anulacao=draw(dinheiro_opcional_st(maximo=_TETO_CENTAVOS // 100)),
            )
        )
    return linhas


@st.composite
def secoes_contratos_st(draw: st.DrawFn, *, suspeitos: bool | None = None) -> SecaoContratos:
    """Seção de contratos já mapeada; ora indisponível, ora com 0 a 6 contratos."""
    if draw(st.integers(min_value=0, max_value=9)) == 0:
        return secao_contratos_indisponivel()
    return mapear_contratos(draw(contratos_brutos_st(suspeitos=suspeitos)))


# --- Referência em Decimal, escrita sem as funções auxiliares do módulo testado ---------------


class Totais(NamedTuple):
    total: Decimal
    anulado: Decimal
    liquido: Decimal
    liquidado: Decimal
    pago: Decimal


def somar_referencia(linhas: Sequence[LinhaEmpenho]) -> Totais:
    """Soma de referência, empenho a empenho, com as regras da tabela do modelo financeiro."""
    total = anulado = liquido = liquidado = pago = Decimal(0)
    for linha in linhas:
        total += linha.val_total_empenhado
        anulado += linha.val_anulado_empenho
        if linha.val_empenhado_liquido is None:
            liquido += linha.val_total_empenhado - linha.val_anulado_empenho
        else:
            liquido += linha.val_empenhado_liquido
        liquidado += linha.val_liquidado + (linha.val_liquidado_restos or Decimal(0))
        pago += linha.val_pago_exercicio + (linha.val_pago_restos or Decimal(0))
    return Totais(total, anulado, liquido, liquidado, pago)


# --- Property 5: Conservação financeira -------------------------------------------------------


@settings(max_examples=200, deadline=None)
@given(linhas=linhas_do_processo_st(), contratos=secoes_contratos_st())
def test_property_5_resumo_iguala_a_soma_de_referencia(
    linhas: list[LinhaEmpenho], contratos: SecaoContratos
) -> None:
    """**Validates: Design, Correctness Properties, Property 5**

    ``total_empenhado``, ``anulado``, ``empenhado_liquido``, ``liquidado`` e ``pago`` do resumo
    são a soma de referência em ``Decimal``, no centavo, com ou sem colunas opcionais nulas e com
    qualquer seção de contratos.
    """
    esperado = somar_referencia(linhas)
    resumo = resumir_financeiro(linhas, contratos)

    assert Decimal(resumo.total_empenhado) == esperado.total
    assert Decimal(resumo.anulado) == esperado.anulado
    assert Decimal(resumo.empenhado_liquido) == esperado.liquido
    assert Decimal(resumo.liquidado) == esperado.liquidado
    assert Decimal(resumo.pago) == esperado.pago


@settings(max_examples=200, deadline=None)
@given(linhas=linhas_do_processo_st())
def test_property_5_resumo_iguala_a_soma_dos_anos_do_cabecalho(
    linhas: list[LinhaEmpenho],
) -> None:
    """**Validates: Design, Correctness Properties, Property 5**

    Cada campo do resumo é a soma do mesmo campo em ``processo.anos_empenho``, no centavo.
    """
    resumo = resumir_financeiro(linhas, secao_contratos_indisponivel())
    anos = montar_cabecalho(COD_PROCESSO, linhas).anos_empenho

    assert sum(a.quantidade_empenhos for a in anos) == len(linhas)
    assert sum((Decimal(a.total_empenhado) for a in anos), Decimal(0)) == Decimal(
        resumo.total_empenhado
    )
    assert sum((Decimal(a.empenhado_liquido) for a in anos), Decimal(0)) == Decimal(
        resumo.empenhado_liquido
    )
    assert sum((Decimal(a.liquidado) for a in anos), Decimal(0)) == Decimal(resumo.liquidado)
    assert sum((Decimal(a.pago) for a in anos), Decimal(0)) == Decimal(resumo.pago)


@settings(max_examples=100, deadline=None)
@given(
    linhas=linhas_do_processo_st(),
    contratos=secoes_contratos_st(),
    outros=secoes_contratos_st(),
    semente=st.randoms(use_true_random=False),
)
def test_property_5_nao_depende_de_contratos_nem_da_ordem(
    linhas: list[LinhaEmpenho],
    contratos: SecaoContratos,
    outros: SecaoContratos,
    semente: Any,
) -> None:
    """**Validates: Design, Correctness Properties, Property 5**

    Os cinco totais não mudam com a seção de contratos nem com a ordem dos empenhos.
    """
    embaralhadas = list(linhas)
    semente.shuffle(embaralhadas)
    base = resumir_financeiro(linhas, contratos)
    outro = resumir_financeiro(embaralhadas, outros)

    for campo in ("total_empenhado", "anulado", "empenhado_liquido", "liquidado", "pago"):
        assert getattr(base, campo) == getattr(outro, campo)


def test_property_5_exemplo_com_todas_as_colunas_opcionais_nulas() -> None:
    """**Validates: Design, Correctness Properties, Property 5**"""
    linhas = [
        linha_empenho(
            cod_empenho=1,
            val_total_empenhado=Decimal("100.00"),
            val_anulado_empenho=Decimal("10.00"),
            val_empenhado_liquido=None,
            val_liquidado=Decimal("50.00"),
            val_liquidado_restos=None,
            val_pago_exercicio=Decimal("20.00"),
            val_pago_restos=None,
        ),
        linha_empenho(
            cod_empenho=2,
            ano_empenho=2025,
            val_total_empenhado=Decimal("300.00"),
            val_anulado_empenho=Decimal("0.00"),
            val_empenhado_liquido=Decimal("250.00"),  # a coluna da view vale mais que a conta
            val_liquidado=Decimal("100.00"),
            val_liquidado_restos=Decimal("5.50"),
            val_pago_exercicio=Decimal("0.00"),
            val_pago_restos=Decimal("1.25"),
        ),
    ]
    resumo = resumir_financeiro(linhas, secao_contratos_indisponivel())

    assert resumo.total_empenhado == "400.00"
    assert resumo.anulado == "10.00"
    assert resumo.empenhado_liquido == "340.00"  # 90 (total - anulado) + 250 (coluna da view)
    assert resumo.liquidado == "155.50"
    assert resumo.pago == "21.25"


# --- Property 6: Identidades derivadas --------------------------------------------------------


@settings(max_examples=200, deadline=None)
@given(linhas=linhas_do_processo_st(), contratos=secoes_contratos_st())
def test_property_6_saldo_a_pagar_e_pressao_seguem_as_identidades(
    linhas: list[LinhaEmpenho], contratos: SecaoContratos
) -> None:
    """**Validates: Design, Correctness Properties, Property 6**

    ``saldo_a_pagar = empenhado_liquido - pago`` sempre (inclusive negativo) e, com contrato,
    ``pressao = valor_contrato - empenhado_liquido``; sem contrato, os dois campos são ``None``.
    """
    resumo = resumir_financeiro(linhas, contratos)
    liquido = Decimal(resumo.empenhado_liquido)

    assert Decimal(resumo.saldo_a_pagar) == liquido - Decimal(resumo.pago)
    if resumo.valor_contrato is None:
        assert resumo.pressao is None
        assert resumo.percentual_empenhado_contrato is None
    else:
        assert resumo.pressao is not None
        assert Decimal(resumo.pressao) == Decimal(resumo.valor_contrato) - liquido


@settings(max_examples=200, deadline=None)
@given(
    linhas=linhas_do_processo_st(),
    contratos=secoes_contratos_st(suspeitos=False),
    soma=dinheiro_st(),
)
def test_property_6_pressao_com_soma_da_consulta_inteira(
    linhas: list[LinhaEmpenho], contratos: SecaoContratos, soma: Decimal
) -> None:
    """**Validates: Design, Correctness Properties, Property 6**

    Quando quem chama passa a soma da consulta inteira (seção truncada), ``valor_contrato`` é essa
    soma e a identidade da pressão continua valendo, com o líquido de referência.
    """
    resumo = resumir_financeiro(linhas, contratos, soma_valor_contratos=soma)
    liquido = somar_referencia(linhas).liquido
    pago = somar_referencia(linhas).pago

    assert Decimal(resumo.saldo_a_pagar) == liquido - pago
    if contratos.disponivel:
        assert resumo.valor_contrato is not None
        assert Decimal(resumo.valor_contrato) == soma
        assert resumo.pressao is not None
        assert Decimal(resumo.pressao) == soma - liquido
    else:
        assert resumo.pressao is None


def test_property_6_exemplo_com_saldo_negativo_e_pressao_negativa() -> None:
    """**Validates: Design, Correctness Properties, Property 6**"""
    linhas = [
        linha_empenho(
            val_total_empenhado=Decimal("500.00"),
            val_anulado_empenho=Decimal("0.00"),
            val_empenhado_liquido=None,
            val_pago_exercicio=Decimal("600.00"),
            val_pago_restos=None,
        )
    ]
    contratos = mapear_contratos([contrato_bruto(valor_principal=Decimal("300.00"))])
    resumo = resumir_financeiro(linhas, contratos)

    assert resumo.saldo_a_pagar == "-100.00"  # pago passa do empenhado líquido
    assert resumo.valor_contrato == "300.00"
    assert resumo.pressao == "-200.00"  # empenhado acima do contrato

    sem_contrato = resumir_financeiro(linhas, secao_contratos_indisponivel())
    assert sem_contrato.valor_contrato is None
    assert sem_contrato.pressao is None
    assert sem_contrato.saldo_a_pagar == "-100.00"


# --- Property 7: Dinheiro como texto ----------------------------------------------------------

_PADRAO_DINHEIRO = re.compile(r"^-?\d+\.\d{2}$")
_PADRAO_CAMPO_DINHEIRO = r"^-?\d+\.\d{2}$"  # o mesmo texto de ``Dinheiro`` e ``Percentual``


def _anotacao_e_dinheiro(anotacao: Any) -> bool:
    """Verdadeiro se a anotação (mesmo dentro de ``X | None``) é ``Dinheiro`` ou ``Percentual``."""
    if get_origin(anotacao) is Annotated:
        for meta in get_args(anotacao)[1:]:
            if isinstance(meta, FieldInfo) and any(
                getattr(m, "pattern", None) == _PADRAO_CAMPO_DINHEIRO for m in meta.metadata
            ):
                return True
    return any(_anotacao_e_dinheiro(arg) for arg in get_args(anotacao))


def _campos_monetarios() -> frozenset[str]:
    """Nomes dos campos ``Dinheiro``/``Percentual`` de todo DTO do módulo, lidos das anotações."""
    nomes: set[str] = set()
    for objeto in vars(dashboard_processos).values():
        if isinstance(objeto, type) and issubclass(objeto, BaseModel):
            for nome, campo in objeto.model_fields.items():
                padrao = any(
                    getattr(m, "pattern", None) == _PADRAO_CAMPO_DINHEIRO for m in campo.metadata
                )
                if padrao or _anotacao_e_dinheiro(campo.annotation):
                    nomes.add(nome)
    return frozenset(nomes)


CAMPOS_MONETARIOS = _campos_monetarios()


def _verificar_dinheiro_como_texto(no: Any, caminho: str = "$") -> int:
    """Percorre o JSON e confere os campos monetários. Devolve quantos valores textuais conferiu.

    Falha com o caminho do valor quando um campo monetário é número JSON ou texto fora do padrão.
    Também falha com qualquer número não inteiro (``float``) fora de um campo monetário, porque
    nenhum campo da resposta (sem ``catalogo``) é decimal.
    """
    conferidos = 0
    if isinstance(no, dict):
        for chave, valor in no.items():
            sub = f"{caminho}.{chave}"
            if chave == "regras":
                continue  # fórmulas em texto, indexadas pelo nome do campo (``resumo.regras``)
            if chave in CAMPOS_MONETARIOS:
                if valor is not None:
                    assert isinstance(valor, str), f"{sub} é {type(valor).__name__}, não texto"
                    assert _PADRAO_DINHEIRO.fullmatch(valor), f"{sub} fora do padrão: {valor!r}"
                    conferidos += 1
            else:
                conferidos += _verificar_dinheiro_como_texto(valor, sub)
    elif isinstance(no, list):
        for i, valor in enumerate(no):
            conferidos += _verificar_dinheiro_como_texto(valor, f"{caminho}[{i}]")
    else:
        assert not isinstance(no, float), f"{caminho} é número decimal JSON: {no!r}"
    return conferidos


# Valores brutos como o banco entrega: escalas e expoentes variados, inteiros e negativos.
@st.composite
def dinheiro_bruto_st(draw: st.DrawFn) -> Decimal | int:
    """``Decimal`` com 0 a 6 casas ou expoente positivo (``5E+2``), ou ``int``; ora negativo."""
    n = draw(st.integers(min_value=-(10**13), max_value=10**13))
    if draw(st.integers(min_value=0, max_value=5)) == 0:
        return n
    return Decimal(n).scaleb(draw(st.integers(min_value=-6, max_value=2)))


def dinheiro_bruto_opcional_st() -> st.SearchStrategy[Decimal | int | None]:
    return st.one_of(st.none(), dinheiro_bruto_st())


@st.composite
def reservas_brutas_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    return [
        {
            "ano_reserva": draw(st.integers(min_value=2021, max_value=2026)),
            "cod_reserva_sof": codigo,
            "data_efetivacao": draw(st.one_of(st.none(), st.dates())),
            "desc_projeto_atividade": draw(st.one_of(st.none(), st.text(max_size=20))),
            "vl_reservado": draw(dinheiro_bruto_opcional_st()),
            "vl_cancelado_reserva": draw(dinheiro_bruto_opcional_st()),
            "vl_empenhado": draw(dinheiro_bruto_opcional_st()),
            "vl_saldo_reserva": draw(dinheiro_bruto_opcional_st()),
            "historico_reserva": draw(st.one_of(st.none(), st.text(max_size=20))),
        }
        for codigo in range(1, draw(st.integers(min_value=0, max_value=4)) + 1)
    ]


@st.composite
def liquidacoes_brutas_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    linhas = [
        {
            "ano_empenho": 2026,
            "cod_empenho": 1,
            "cod_liquidacao": codigo,
            "data_movimento": draw(st.one_of(st.none(), st.dates())),
            "data_pagamento": draw(st.one_of(st.none(), st.dates())),
            "val_transacao": draw(dinheiro_bruto_opcional_st()),
            "val_estorno_movimento": draw(dinheiro_bruto_opcional_st()),
            "vl_liquido": draw(dinheiro_bruto_opcional_st()),
            "credor_exibicao": draw(st.one_of(st.none(), st.text(max_size=20))),
            "cnpj_credor": None,
            "cod_origem_dado": draw(st.sampled_from(["PAINEL", "SOF_API"])),
        }
        for codigo in range(1, draw(st.integers(min_value=0, max_value=4)) + 1)
    ]
    truncada = draw(st.booleans())
    if linhas and truncada:
        linhas[0]["total"] = len(linhas) + draw(st.integers(min_value=0, max_value=500))
    return linhas


@st.composite
def compromissos_brutos_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    linhas = [
        {
            "ano_empenho": 2026,
            "cod_empenho": 1,
            "numero_documento": str(codigo),
            "numero_sei": "1234567",
            "tipo_documento": "NF",
            "data_emissao": draw(st.one_of(st.none(), st.dates())),
            "data_vencimento": draw(st.one_of(st.none(), st.dates())),
            "val_documento": draw(dinheiro_bruto_opcional_st()),
            "val_cancelado": draw(dinheiro_bruto_opcional_st()),
            "val_pago": draw(dinheiro_bruto_opcional_st()),
            "val_em_aberto": draw(dinheiro_bruto_opcional_st()),
            "credor_exibicao": None,
            "cnpj_credor": None,
        }
        for codigo in range(1, draw(st.integers(min_value=0, max_value=4)) + 1)
    ]
    if linhas:
        linhas[0]["soma_val_em_aberto"] = draw(dinheiro_bruto_opcional_st())
        linhas[0]["total"] = len(linhas)
    return linhas


@st.composite
def contratos_brutos_variados_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    return [
        contrato_bruto(
            nk_contrato=str(codigo),
            valor_principal=draw(dinheiro_bruto_opcional_st()),
            valor_aditamentos=draw(dinheiro_bruto_opcional_st()),
            valor_reajustes=draw(dinheiro_bruto_opcional_st()),
            valor_anulacao=draw(dinheiro_bruto_opcional_st()),
        )
        for codigo in range(1, draw(st.integers(min_value=0, max_value=4)) + 1)
    ]


def _montar_resposta(
    linhas: list[LinhaEmpenho],
    *,
    reservas: SecaoReservas,
    liquidacoes: SecaoLiquidacoes,
    compromissos: SecaoCompromissos,
    contratos: SecaoContratos,
) -> RespostaProcessoSei:
    ano = linhas[0].ano_empenho
    return RespostaProcessoSei(
        processo=montar_cabecalho(COD_PROCESSO, linhas),
        ano_selecionado=ano,
        resumo=resumir_financeiro(linhas, contratos),
        empenhos=paginar_empenhos(linhas, ano_empenho=ano, limite=500, deslocamento=0),
        reservas=reservas,
        liquidacoes=liquidacoes,
        compromissos_a_pagar=compromissos,
        contratos=contratos,
        avisos=[],
        catalogo=CatalogoInfo(
            total_processos=1,
            total_empenhos=len(linhas),
            empenhos_sem_processo=0,
            carregado_em=datetime(2026, 11, 25, tzinfo=UTC),
            ttl_s=1800.0,
        ),
    )


def _json_da_resposta(resposta: RespostaProcessoSei) -> Any:
    """JSON como a API o serializa, sem ``catalogo`` (``ttl_s`` é decimal, mas não é dinheiro)."""
    return json.loads(resposta.model_dump_json(exclude={"catalogo"}))


def test_property_7_campos_monetarios_vem_das_anotacoes_dos_dtos() -> None:
    """**Validates: Design, Correctness Properties, Property 7**

    A lista de campos conferida é lida dos tipos ``Dinheiro``/``Percentual``; um campo novo entra
    sozinho, e os que o design cita estão nela.
    """
    esperados = {
        # ResumoFinanceiro
        "valor_contrato", "pressao", "saldo_a_pagar", "percentual_pago", "percentual_anulado",
        # ResumoAno, empenhos, cabeçalho
        "empenhado_liquido", "liquidado", "pago", "total_empenhado", "anulado",
        "liquidado_restos", "pago_restos",
        # reservas, liquidações, compromissos, contratos
        "vl_reservado", "vl_saldo_reserva", "valor_movimento", "vl_liquido", "val_em_aberto",
        "soma_val_em_aberto", "valor_principal", "valor_atual",
    }  # fmt: skip
    assert esperados <= CAMPOS_MONETARIOS
    assert not {"total", "ano_empenho", "cod_empenho", "quantidade_empenhos"} & CAMPOS_MONETARIOS


@settings(max_examples=100, deadline=None)
@given(
    linhas=linhas_do_processo_st(),
    reservas=reservas_brutas_st(),
    liquidacoes=liquidacoes_brutas_st(),
    compromissos=compromissos_brutos_st(),
    contratos=contratos_brutos_variados_st(),
)
def test_property_7_todo_campo_monetario_da_resposta_e_texto_ou_null(
    linhas: list[LinhaEmpenho],
    reservas: list[dict[str, Any]],
    liquidacoes: list[dict[str, Any]],
    compromissos: list[dict[str, Any]],
    contratos: list[dict[str, Any]],
) -> None:
    """**Validates: Design, Correctness Properties, Property 7**

    No JSON da resposta (resumo, cabeçalho, empenhos e as quatro seções), todo campo monetário é
    ``null`` ou texto com ``^-?\\d+\\.\\d{2}$`` e nenhum é número JSON, com valores brutos de
    escalas variadas, nulos, negativos e inteiros.
    """
    resposta = _montar_resposta(
        linhas,
        reservas=mapear_reservas(reservas),
        liquidacoes=mapear_liquidacoes(liquidacoes),
        compromissos=mapear_compromissos(compromissos),
        contratos=mapear_contratos(contratos),
    )
    conferidos = _verificar_dinheiro_como_texto(_json_da_resposta(resposta))

    assert conferidos > 0  # ao menos o resumo e o cabeçalho têm valores


@settings(max_examples=100, deadline=None)
@given(linhas=linhas_do_processo_st())
def test_property_7_secoes_indisponiveis_tambem_seguem_o_formato(
    linhas: list[LinhaEmpenho],
) -> None:
    """**Validates: Design, Correctness Properties, Property 7**

    Com as quatro seções indisponíveis, os campos monetários que sobram (``soma_val_em_aberto``
    nulo, resumo sem contrato) continuam ``null`` ou texto no padrão.
    """
    resposta = _montar_resposta(
        linhas,
        reservas=secao_reservas_indisponivel(),
        liquidacoes=secao_liquidacoes_indisponivel(),
        compromissos=secao_compromissos_indisponivel(),
        contratos=secao_contratos_indisponivel(),
    )
    json_resposta = _json_da_resposta(resposta)

    assert _verificar_dinheiro_como_texto(json_resposta) > 0
    assert json_resposta["resumo"]["valor_contrato"] is None
    assert json_resposta["compromissos_a_pagar"]["soma_val_em_aberto"] is None


def test_property_7_exemplo_arredondamento_e_zero_negativo() -> None:
    """**Validates: Design, Correctness Properties, Property 7**"""
    reservas = mapear_reservas(
        [
            {
                "ano_reserva": 2026,
                "cod_reserva_sof": 7,
                "data_efetivacao": None,
                "desc_projeto_atividade": None,
                "vl_reservado": Decimal("-0.004"),  # arredonda para zero: sem "-0.00"
                "vl_cancelado_reserva": Decimal("5E+2"),  # sem notação científica
                "vl_empenhado": 12,  # inteiro do banco vira texto com 2 casas
                "vl_saldo_reserva": Decimal("0.005"),  # meio centavo sobe
                "historico_reserva": None,
            }
        ]
    )
    item = json.loads(reservas.model_dump_json())["itens"][0]

    assert item["vl_reservado"] == "0.00"
    assert item["vl_cancelado_reserva"] == "500.00"
    assert item["vl_empenhado"] == "12.00"
    assert item["vl_saldo_reserva"] == "0.01"


# --- Property 13: Teto de contrato ------------------------------------------------------------


def _valor_atual_referencia(bruto: dict[str, Any]) -> Decimal:
    """principal + aditamentos + reajustes - anulação, com coluna nula valendo zero."""

    def valor(campo: str) -> Decimal:
        return bruto[campo] if bruto[campo] is not None else Decimal(0)

    return (
        valor("valor_principal")
        + valor("valor_aditamentos")
        + valor("valor_reajustes")
        - valor("valor_anulacao")
    )


@settings(max_examples=200, deadline=None)
@given(brutos=contratos_brutos_st(suspeitos=None), linhas=linhas_do_processo_st())
def test_property_13_suspeito_se_e_somente_se_acima_do_teto_e_fora_de_valor_contrato(
    brutos: list[dict[str, Any]], linhas: list[LinhaEmpenho]
) -> None:
    """**Validates: Design, Correctness Properties, Property 13**

    Com contratos plausíveis e implausíveis misturados, cada contrato sai com ``valor_suspeito``
    verdadeiro se e somente se o valor atual passa de ``LIMITE_VALOR_CONTRATO_PLAUSIVEL``, e
    ``valor_contrato`` soma só os plausíveis (``None`` quando não sobra nenhum).
    """
    secao = mapear_contratos(brutos)
    atuais = [_valor_atual_referencia(b) for b in brutos]
    plausiveis = [a for a in atuais if a <= LIMITE_VALOR_CONTRATO_PLAUSIVEL]

    assert [c.valor_suspeito for c in secao.itens] == [
        a > LIMITE_VALOR_CONTRATO_PLAUSIVEL for a in atuais
    ]
    assert secao.quantidade_suspeitos == len(atuais) - len(plausiveis)

    resumo = resumir_financeiro(linhas, secao)
    if plausiveis:
        assert resumo.valor_contrato is not None
        assert Decimal(resumo.valor_contrato) == sum(plausiveis, Decimal(0))
    else:
        assert resumo.valor_contrato is None
        assert resumo.pressao is None
        assert resumo.percentual_empenhado_contrato is None


@settings(max_examples=200, deadline=None)
@given(
    brutos=contratos_brutos_st(suspeitos=True).filter(bool),
    linhas=linhas_do_processo_st(),
)
def test_property_13_so_contratos_suspeitos_deixam_valor_contrato_nulo(
    brutos: list[dict[str, Any]], linhas: list[LinhaEmpenho]
) -> None:
    """**Validates: Design, Correctness Properties, Property 13**

    Quando todos os contratos passam do teto, todos saem suspeitos e o resumo fica sem
    ``valor_contrato``, ``pressao`` e percentual do contrato.
    """
    secao = mapear_contratos(brutos)
    resumo = resumir_financeiro(linhas, secao)

    assert all(c.valor_suspeito for c in secao.itens)
    assert secao.quantidade_suspeitos == len(brutos)
    assert resumo.valor_contrato is None
    assert resumo.pressao is None
    assert resumo.percentual_empenhado_contrato is None


@settings(max_examples=200, deadline=None)
@given(
    plausiveis=contratos_brutos_st(suspeitos=False),
    suspeitos=contratos_brutos_st(suspeitos=True),
    linhas=linhas_do_processo_st(),
)
def test_property_13_acrescentar_suspeitos_nao_altera_o_resumo(
    plausiveis: list[dict[str, Any]],
    suspeitos: list[dict[str, Any]],
    linhas: list[LinhaEmpenho],
) -> None:
    """**Validates: Design, Correctness Properties, Property 13**

    Juntar contratos acima do teto a um conjunto plausível não muda ``valor_contrato`` nem a
    pressão; só a contagem de suspeitos cresce.
    """
    suspeitos = [{**b, "nk_contrato": f"s{b['nk_contrato']}"} for b in suspeitos]
    base = mapear_contratos(plausiveis)
    misto = mapear_contratos([*plausiveis, *suspeitos])

    resumo_base = resumir_financeiro(linhas, base)
    resumo_misto = resumir_financeiro(linhas, misto)

    assert resumo_misto.valor_contrato == resumo_base.valor_contrato
    assert resumo_misto.pressao == resumo_base.pressao
    assert resumo_misto.percentual_empenhado_contrato == resumo_base.percentual_empenhado_contrato
    assert misto.quantidade_suspeitos == base.quantidade_suspeitos + len(suspeitos)


def test_property_13_exemplo_trilhoes_e_limite_exato() -> None:
    """**Validates: Design, Correctness Properties, Property 13**

    O contrato de R$ 4,3 trilhões da fonte é suspeito e fica fora de ``valor_contrato``; o valor
    exatamente igual ao teto ainda é plausível, e um centavo acima já é suspeito.
    """
    linhas = [linha_empenho(val_total_empenhado=Decimal("100.00"), val_anulado_empenho=Decimal(0))]
    brutos = [
        contrato_bruto(nk_contrato="1", valor_principal=Decimal("500.00")),
        contrato_bruto(nk_contrato="2", valor_principal=Decimal("4300000000000.00")),
        contrato_bruto(nk_contrato="3", valor_principal=LIMITE_VALOR_CONTRATO_PLAUSIVEL),
        contrato_bruto(nk_contrato="4", valor_principal=LIMITE_VALOR_CONTRATO_PLAUSIVEL + _CENTAVO),
    ]
    secao = mapear_contratos(brutos)

    assert [c.valor_suspeito for c in secao.itens] == [False, True, False, True]
    assert secao.quantidade_suspeitos == 2

    resumo = resumir_financeiro(linhas, secao)
    assert resumo.valor_contrato == "10000000500.00"  # 500,00 + o valor exatamente no teto
    assert resumo.pressao == "10000000400.00"
