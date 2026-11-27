"""Propriedades da busca de processos.

Cobre ``classificar_consulta``, ``buscar`` e ``construir_catalogo``.

Os helpers (estratégias de linhas e de catálogo) são reaproveitados pelas propriedades 2 a 4.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st

from smdhc_etl.db.repositorios.dashboard import COLUNAS_CATALOGO_EMPENHO
from smdhc_etl.services.dashboard_processos import (
    CatalogoProcessos,
    buscar,
    classificar_consulta,
    construir_catalogo,
    formatar_numero_sei,
    normalizar_busca,
    normalizar_processo,
)

CARREGADO_EM = datetime(2026, 11, 25, tzinfo=UTC)

# --- Helpers reutilizáveis ------------------------------------------------------------------


def linha_empenho(**sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``vw_empenho_atual`` com as 25 colunas do catálogo."""
    base: dict[str, Any] = {
        "ano_empenho": 2026,
        "cod_empenho": 1,
        "data_emissao": date(2026, 3, 1),
        "num_reserva": None,
        "cod_processo": "6074202600047317",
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


codigos_processo = st.text(alphabet="0123456789", min_size=16, max_size=16)
"""``cod_processo`` de 16 dígitos (inclui zeros à esquerda)."""

_CREDORES = ("Instituto Ação", "Empresa Alfa Ltda", "Fundação Beta", "Cooperativa Gama")
_OBJETOS = (None, "Compra de água", "Serviço de limpeza", "Locação de imóvel")

_valores = st.decimals(min_value=0, max_value=10**6, places=2)


@st.composite
def linhas_empenho(
    draw: st.DrawFn, cod_processo: st.SearchStrategy[str] = codigos_processo
) -> dict[str, Any]:
    """Linha de empenho de um processo com número em 16 dígitos ou já formatado."""
    cod = draw(cod_processo)
    return linha_empenho(
        cod_processo=draw(st.sampled_from((cod, formatar_numero_sei(cod)))),
        ano_empenho=draw(st.integers(2021, 2026)),
        cod_empenho=draw(st.integers(1, 10**6)),
        data_emissao=draw(st.none() | st.dates(date(2021, 1, 1), date(2026, 12, 31))),
        credor_exibicao=draw(st.sampled_from(_CREDORES)),
        objeto=draw(st.sampled_from(_OBJETOS)),
        val_total_empenhado=draw(_valores),
        val_anulado_empenho=draw(_valores),
    )


@st.composite
def linhas_de_catalogo(draw: st.DrawFn, *, minimo: int = 1) -> list[dict[str, Any]]:
    """Linhas de vários processos (poucos códigos distintos, para haver processos com várias)."""
    codigos = draw(st.lists(codigos_processo, min_size=1, max_size=8, unique=True))
    return draw(st.lists(linhas_empenho(st.sampled_from(codigos)), min_size=minimo, max_size=30))


def catalogo_de(linhas: list[dict[str, Any]]) -> CatalogoProcessos:
    return construir_catalogo(linhas, carregado_em=CARREGADO_EM)


@st.composite
def catalogos_com_processo(draw: st.DrawFn) -> tuple[CatalogoProcessos, str]:
    """Catálogo e um ``cod_processo`` que existe nele."""
    catalogo = catalogo_de(draw(linhas_de_catalogo()))
    return catalogo, draw(st.sampled_from(sorted(catalogo.linhas_por_processo)))


def _todos(catalogo: CatalogoProcessos, q: str) -> tuple[list[str], int]:
    """``(cod_processo de todos os que casam, total)``, sem corte por ``limite``."""
    itens, total = buscar(catalogo, classificar_consulta(q), max(1, catalogo.total_processos))
    return [i.cod_processo for i in itens], total


# --- Property 1: equivalência de formatos ---------------------------------------------------


@given(cod=codigos_processo)
def test_property_1_normalizacao_ida_e_volta(cod: str) -> None:
    """**Validates: Design, Correctness Properties, Property 1**"""
    formatado = formatar_numero_sei(cod)
    assert normalizar_processo(formatado) == cod
    assert normalizar_processo(cod) == cod
    assert classificar_consulta(formatado) == classificar_consulta(cod)


@given(catalogo_e_cod=catalogos_com_processo())
def test_property_1_numero_completo_nos_dois_formatos_acha_o_processo(
    catalogo_e_cod: tuple[CatalogoProcessos, str],
) -> None:
    """**Validates: Design, Correctness Properties, Property 1**"""
    catalogo, cod = catalogo_e_cod
    for q in (cod, formatar_numero_sei(cod)):
        codigos, total = _todos(catalogo, q)
        assert cod in codigos
        assert total >= 1


@given(catalogo_e_cod=catalogos_com_processo(), dados=st.data())
def test_property_1_trecho_de_pelo_menos_3_digitos_acha_o_processo(
    catalogo_e_cod: tuple[CatalogoProcessos, str], dados: st.DataObject
) -> None:
    """**Validates: Design, Correctness Properties, Property 1**"""
    catalogo, cod = catalogo_e_cod
    # Trecho contíguo dos 16 dígitos, e trecho do número formatado (pode trazer `. / -`).
    inicio = dados.draw(st.integers(0, 13))
    fim = dados.draw(st.integers(inicio + 3, 16))
    formatado = formatar_numero_sei(cod)
    a = dados.draw(st.integers(0, len(formatado) - 1))
    b = dados.draw(st.integers(a + 1, len(formatado)))
    trecho_formatado = formatado[a:b]

    consultas = [cod[inicio:fim]]
    if sum(c.isdigit() for c in trecho_formatado) >= 3:
        consultas.append(trecho_formatado)

    for q in consultas:
        codigos, total = _todos(catalogo, q)
        assert cod in codigos
        assert total >= len(codigos) >= 1


# --- Property 2: número exato primeiro ------------------------------------------------------


@given(catalogo_e_cod=catalogos_com_processo(), limite=st.integers(1, 50))
def test_property_2_numero_completo_devolve_o_processo_em_primeiro(
    catalogo_e_cod: tuple[CatalogoProcessos, str], limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 2**"""
    catalogo, cod = catalogo_e_cod
    for q in (cod, formatar_numero_sei(cod)):
        itens, total = buscar(catalogo, classificar_consulta(q), limite)
        assert itens, "o processo existe e deveria casar"
        assert total >= len(itens)
        assert itens[0].cod_processo == cod
        assert itens[0].correspondencia == "numero_exato"


# --- Property 3: todo item casa -------------------------------------------------------------


def _credores_do_processo(catalogo: CatalogoProcessos, cod: str) -> list[str]:
    return [
        normalizar_busca(linha.credor_exibicao)
        for linha in catalogo.linhas_por_processo[cod]
        if linha.credor_exibicao
    ]


def _objetos_do_processo(catalogo: CatalogoProcessos, cod: str) -> list[str]:
    return [
        normalizar_busca(linha.objeto)
        for linha in catalogo.linhas_por_processo[cod]
        if linha.objeto
    ]


def _conferir_todo_item_casa(catalogo: CatalogoProcessos, q: str | None, limite: int) -> None:
    """Confere a regra de casamento de cada item, calculada a partir das linhas do catálogo."""
    consulta = classificar_consulta(q)
    itens, total = buscar(catalogo, consulta, limite)

    assert len(itens) <= limite
    assert total >= len(itens)
    codigos = [item.cod_processo for item in itens]
    assert len(set(codigos)) == len(codigos), "cada processo aparece uma vez"

    for item in itens:
        cod = item.cod_processo
        assert cod in catalogo.linhas_por_processo
        assert item.numero_sei == formatar_numero_sei(cod)
        match item.correspondencia:
            case "numero_exato":
                assert consulta.tipo == "numero"
                assert cod == consulta.digitos
            case "numero_parcial":
                assert consulta.tipo == "numero"
                assert consulta.digitos in cod
                assert cod != consulta.digitos
            case "credor":
                assert consulta.tipo == "texto"
                texto = consulta.texto_normalizado
                assert any(texto in nome for nome in _credores_do_processo(catalogo, cod))
            case "objeto":
                assert consulta.tipo == "texto"
                texto = consulta.texto_normalizado
                assert any(texto in obj for obj in _objetos_do_processo(catalogo, cod))
                # Primeira camada que casa: se o credor casasse, o item seria "credor".
                assert not any(texto in nome for nome in _credores_do_processo(catalogo, cod))
            case "recentes":
                assert consulta.tipo == "vazia"
            case other:  # pragma: no cover
                raise AssertionError(f"correspondência desconhecida: {other}")


@st.composite
def consultas_de_numero(draw: st.DrawFn, catalogo: CatalogoProcessos) -> str:
    """Trecho de um processo do catálogo (com ou sem formatação) ou dígitos soltos."""
    cod = draw(st.sampled_from(sorted(catalogo.linhas_por_processo)))
    inicio = draw(st.integers(0, 13))
    fim = draw(st.integers(inicio + 3, 16))
    soltos = st.text(alphabet="0123456789 ./-", min_size=3, max_size=20).filter(
        lambda s: sum(c.isdigit() for c in s) >= 3
    )
    return draw(st.sampled_from((cod[inicio:fim], cod, formatar_numero_sei(cod))) | soltos)


@st.composite
def consultas_de_texto(draw: st.DrawFn) -> str:
    """Trecho de credor ou de objeto (com caixa variada) ou texto livre."""
    nomes = [n for n in (*_CREDORES, *_OBJETOS) if n is not None]
    nome = draw(st.sampled_from(nomes))
    inicio = draw(st.integers(0, len(nome) - 3))
    fim = draw(st.integers(inicio + 3, len(nome)))
    caixas: list[Callable[[str], str]] = [str.lower, str.upper, str]
    trecho = draw(st.sampled_from(caixas))(nome[inicio:fim])
    livre = st.text(alphabet="abcdeilmnoçãu ", min_size=3, max_size=8)
    q = draw(st.just(trecho) | livre)
    # A consulta precisa ter 3 caracteres depois de normalizada (senão a API responde 422).
    assume(len(normalizar_busca(q)) >= 3)
    return q


@given(dados=st.data(), linhas=linhas_de_catalogo(), limite=st.integers(1, 50))
def test_property_3_todo_item_casa_com_consulta_de_numero(
    dados: st.DataObject, linhas: list[dict[str, Any]], limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 3**"""
    catalogo = catalogo_de(linhas)
    q = dados.draw(consultas_de_numero(catalogo))
    _conferir_todo_item_casa(catalogo, q, limite)


@given(linhas=linhas_de_catalogo(), q=consultas_de_texto(), limite=st.integers(1, 50))
def test_property_3_todo_item_casa_com_consulta_de_texto(
    linhas: list[dict[str, Any]], q: str, limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 3**"""
    _conferir_todo_item_casa(catalogo_de(linhas), q, limite)


@given(
    linhas=linhas_de_catalogo(),
    q=st.sampled_from((None, "", "   ")),
    limite=st.integers(1, 50),
)
def test_property_3_todo_item_casa_com_consulta_vazia(
    linhas: list[dict[str, Any]], q: str | None, limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 3**"""
    catalogo = catalogo_de(linhas)
    _conferir_todo_item_casa(catalogo, q, limite)
    itens, total = buscar(catalogo, classificar_consulta(q), limite)
    # Consulta vazia lista todos os processos, então `total` é o tamanho do catálogo.
    assert total == catalogo.total_processos
    assert len(itens) == min(limite, total)


# --- Property 4: total real -----------------------------------------------------------------


def _total_de_referencia(catalogo: CatalogoProcessos, q: str | None) -> int:
    """Conta os processos que casam, a partir das linhas do catálogo (sem usar ``buscar``)."""
    consulta = classificar_consulta(q)
    codigos = catalogo.linhas_por_processo
    if consulta.tipo == "vazia":
        return len(codigos)
    if consulta.tipo == "numero":
        return sum(1 for cod in codigos if consulta.digitos in cod)
    texto = consulta.texto_normalizado
    return sum(
        1
        for cod in codigos
        if any(texto in nome for nome in _credores_do_processo(catalogo, cod))
        or any(texto in obj for obj in _objetos_do_processo(catalogo, cod))
    )


def _conferir_total_real(catalogo: CatalogoProcessos, q: str | None, limites: list[int]) -> None:
    esperado = _total_de_referencia(catalogo, q)
    consulta = classificar_consulta(q)
    for limite in limites:
        itens, total = buscar(catalogo, consulta, limite)
        assert total == esperado
        assert len(itens) == min(limite, esperado)
    # Sem corte nenhum, o número de itens devolvidos é o próprio total.
    todos, total = buscar(catalogo, consulta, max(1, esperado))
    assert total == esperado
    assert len(todos) == esperado


_limites = st.lists(st.integers(1, 50), min_size=1, max_size=4)


@given(dados=st.data(), linhas=linhas_de_catalogo(), limites=_limites)
def test_property_4_total_real_com_consulta_de_numero(
    dados: st.DataObject, linhas: list[dict[str, Any]], limites: list[int]
) -> None:
    """**Validates: Design, Correctness Properties, Property 4**"""
    catalogo = catalogo_de(linhas)
    q = dados.draw(consultas_de_numero(catalogo))
    _conferir_total_real(catalogo, q, limites)


@given(linhas=linhas_de_catalogo(), q=consultas_de_texto(), limites=_limites)
def test_property_4_total_real_com_consulta_de_texto(
    linhas: list[dict[str, Any]], q: str, limites: list[int]
) -> None:
    """**Validates: Design, Correctness Properties, Property 4**"""
    _conferir_total_real(catalogo_de(linhas), q, limites)


@given(linhas=linhas_de_catalogo(), q=st.sampled_from((None, "", "   ")), limites=_limites)
def test_property_4_total_real_com_consulta_vazia(
    linhas: list[dict[str, Any]], q: str | None, limites: list[int]
) -> None:
    """**Validates: Design, Correctness Properties, Property 4**"""
    _conferir_total_real(catalogo_de(linhas), q, limites)


@given(
    codigos=st.lists(codigos_processo, min_size=2, max_size=60, unique=True),
    limite=st.integers(1, 5),
)
def test_property_4_total_passa_do_limite_quando_ha_mais_processos_que_o_limite(
    codigos: list[str], limite: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 4**"""
    catalogo = catalogo_de([linha_empenho(cod_processo=cod) for cod in codigos])
    # "Instituto Ação" é o credor de todos os processos: todos casam, mas só `limite` voltam.
    itens, total = buscar(catalogo, classificar_consulta("instituto"), limite)
    assert total == len(codigos)
    assert len(itens) == min(limite, len(codigos))
