"""Property 27: conservação por página, na lista e nos empenhos de um fornecedor.

Percorre a Lista_Filtrada (``montar_lista_fornecedores``) e os ``empenhos`` de um fornecedor
(``paginar_empenhos_fornecedor``) do começo ao fim, com ``limite`` diferente a cada página, e
confere que a soma de ``empenhado``, ``liquidado`` e ``pago`` das páginas é igual a ``totais`` (ou
a ``resumo``, no detalhe) e à soma das Regras_Dinheiro sobre o Recorte.

A soma de referência é escrita aqui, em ``Decimal`` e sobre as linhas brutas que geram o catálogo.
Ela não chama ``empenhado_liquido_da_linha``, ``liquidado_da_linha``, ``pago_da_linha`` nem
``chave_credor``. O agrupamento por credor e os filtros também são refeitos no teste. A única
exceção é a busca ``q`` por nome: o conjunto de credores que casam vem das páginas, e o teste só
confere que cada nome devolvido contém ``q`` e que as somas fecham sobre exatamente esses credores.

**Validates: Requirements 12.16**
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    CNPJS_DO_POOL,
    COD_ELEMENTO_NAO_INFORMADO,
    COD_ELEMENTOS,
    NOMES_CREDOR,
    CasoCatalogo,
    anos_empenho_st,
    catalogo_de,
    cnpj_credor_st,
    linha_empenho,
    linha_empenho_st,
    linhas_empenho_st,
)
from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from smdhc_etl.services.dashboard_fornecedores import (
    LIMITE_EMPENHOS_FORNECEDOR_MAXIMO,
    LIMITE_LISTA_MAXIMO,
    NOME_GRUPO_PESSOA_FISICA,
    PaginaEmpenhosFornecedor,
    RespostaListaFornecedores,
    ResumoFornecedor,
    filtrar_por_ano,
    linhas_do_cnpj,
    montar_lista_fornecedores,
    montar_resumo_fornecedor,
    paginar_empenhos_fornecedor,
    todas_as_linhas,
)
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO, LinhaEmpenho

TTL_S: Final = 300.0
_ZERO: Final = Decimal(0)
_CNPJ_14: Final = re.compile(r"[0-9]{14}")

type Valores = tuple[Decimal, Decimal, Decimal]
"""``(empenhado, liquidado, pago)``."""

# --- Soma de referência, independente do código sob teste ------------------------------------


def _valor(coluna: object) -> Decimal:
    """Coluna de valor de uma linha bruta; ``NULL`` vale zero."""
    if coluna is None:
        return _ZERO
    assert isinstance(coluna, Decimal)
    return coluna


def _empenhado(linha: Mapping[str, Any]) -> Decimal:
    if linha["val_empenhado_liquido"] is not None:
        return _valor(linha["val_empenhado_liquido"])
    return _valor(linha["val_total_empenhado"]) - _valor(linha["val_anulado_empenho"])


def _liquidado(linha: Mapping[str, Any]) -> Decimal:
    return _valor(linha["val_liquidado"]) + _valor(linha["val_liquidado_restos"])


def _pago(linha: Mapping[str, Any]) -> Decimal:
    return _valor(linha["val_pago_exercicio"]) + _valor(linha["val_pago_restos"])


def _valores_de_referencia(linhas: Iterable[Mapping[str, Any]]) -> Valores:
    """Soma das três regras de dinheiro sobre as linhas brutas."""
    empenhado = liquidado = pago = _ZERO
    for linha in linhas:
        empenhado += _empenhado(linha)
        liquidado += _liquidado(linha)
        pago += _pago(linha)
    return empenhado, liquidado, pago


def _valores_dos_textos(textos: Iterable[tuple[str, str, str]]) -> Valores:
    """Soma, em ``Decimal``, os valores que a API devolve (texto com 2 casas)."""
    empenhado = liquidado = pago = _ZERO
    for texto_empenhado, texto_liquidado, texto_pago in textos:
        empenhado += Decimal(texto_empenhado)
        liquidado += Decimal(texto_liquidado)
        pago += Decimal(texto_pago)
    return empenhado, liquidado, pago


def _chave_do_credor(linha: Mapping[str, Any]) -> str | None:
    """CNPJ de 14 dígitos; qualquer outro ``cnpj_credor`` cai no Grupo_Pessoa_Fisica (``None``)."""
    cnpj = linha["cnpj_credor"]
    if isinstance(cnpj, str) and _CNPJ_14.fullmatch(cnpj):
        return cnpj
    return None


def _chave_do_elemento(linha: Mapping[str, Any]) -> str:
    codigo = linha["cod_elemento"]
    return COD_ELEMENTO_NAO_INFORMADO if codigo is None else str(codigo)


def _normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com espaços colapsados."""
    decomposto = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


# --- Estratégias ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Filtros:
    """Filtros da lista. ``q`` só com dígitos é busca por CNPJ; com letras, por nome."""

    q: str | None = None
    cod_elemento: tuple[str, ...] = ()
    apenas_pagos: bool = False
    ano_empenho: int | None = None

    @property
    def busca_por_nome(self) -> bool:
        return self.q is not None and not self.q.isdigit()


@st.composite
def _q_cnpj_st(draw: st.DrawFn) -> str:
    """Trecho de 3 a 14 dígitos (nunca 11, que é o tamanho de um CPF) de um CNPJ do pool."""
    cnpj = draw(st.sampled_from(CNPJS_DO_POOL))
    tamanho = draw(st.sampled_from([n for n in range(3, 15) if n != 11]))
    inicio = draw(st.integers(0, len(cnpj) - tamanho))
    return cnpj[inicio : inicio + tamanho]


@st.composite
def _q_nome_st(draw: st.DrawFn) -> str:
    """Prefixo de 3 caracteres ou mais de um nome do conjunto (ou do grupo de pessoa física)."""
    nome = draw(st.sampled_from((*NOMES_CREDOR, NOME_GRUPO_PESSOA_FISICA)))
    prefixo = nome[: draw(st.integers(3, len(nome)))]
    return draw(st.sampled_from([prefixo, prefixo.lower(), prefixo.upper()]))


_codigos_elemento_st: st.SearchStrategy[tuple[str, ...]] = st.one_of(
    st.just(()),
    st.just(()),
    st.lists(
        st.sampled_from((*COD_ELEMENTOS, COD_ELEMENTO_NAO_INFORMADO)), min_size=1, max_size=3
    ).map(tuple),
)

filtros_st: st.SearchStrategy[Filtros] = st.builds(
    Filtros,
    q=st.one_of(st.none(), st.none(), st.none(), _q_cnpj_st(), _q_nome_st()),
    cod_elemento=_codigos_elemento_st,
    apenas_pagos=st.booleans(),
    ano_empenho=st.one_of(st.none(), st.none(), anos_empenho_st),
)
"""Cada filtro vale em cerca de metade dos casos ou menos, para a lista não esvaziar."""


@st.composite
def _casos_st(
    draw: st.DrawFn,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    *,
    min_linhas: int = 8,
    max_linhas: int = 20,
) -> CasoCatalogo:
    """Linhas brutas e o catálogo delas. Catálogos de ao menos ``min_linhas`` linhas, para a
    lista ter vários credores (e várias páginas com ``limite`` pequeno)."""
    linhas = draw(linhas_empenho_st(linha, min_size=min_linhas, max_size=max_linhas))
    return CasoCatalogo(linhas=tuple(linhas), catalogo=catalogo_de(linhas))


def _limites_st(maximo: int) -> st.SearchStrategy[list[int]]:
    """``limite`` de cada página, na ordem. Valores pequenos dominam, para haver várias páginas."""
    return st.lists(
        st.one_of(st.integers(1, 3), st.integers(1, 3), st.integers(1, maximo)),
        min_size=1,
        max_size=6,
    )


# --- Lista de fornecedores --------------------------------------------------------------------


def _pedir_lista(
    caso: CasoCatalogo, filtros: Filtros, *, limite: int, deslocamento: int
) -> RespostaListaFornecedores:
    return montar_lista_fornecedores(
        caso.catalogo,
        q=filtros.q,
        cod_elemento=filtros.cod_elemento,
        apenas_pagos=filtros.apenas_pagos,
        ano_empenho=filtros.ano_empenho,
        limite=limite,
        deslocamento=deslocamento,
        ttl_s=TTL_S,
    )


def _percorrer_lista(
    caso: CasoCatalogo, filtros: Filtros, limites: Sequence[int]
) -> list[RespostaListaFornecedores]:
    """Páginas consecutivas, sem lacuna nem sobreposição, até o deslocamento passar do total.

    O ``limite`` da página ``n`` é ``limites[n]``; esgotada a lista, vale o último.
    """
    paginas: list[RespostaListaFornecedores] = []
    deslocamento = 0
    while True:
        limite = limites[min(len(paginas), len(limites) - 1)]
        pagina = _pedir_lista(caso, filtros, limite=limite, deslocamento=deslocamento)
        paginas.append(pagina)
        deslocamento += limite
        if deslocamento >= pagina.total:
            return paginas


def _linhas_por_credor(
    linhas: Iterable[Mapping[str, Any]], filtros: Filtros
) -> dict[str | None, list[Mapping[str, Any]]]:
    """Recorte (``ano_empenho`` e ``cod_elemento``) agrupado por credor, sem ``apenas_pagos``."""
    codigos = set(filtros.cod_elemento)
    grupos: defaultdict[str | None, list[Mapping[str, Any]]] = defaultdict(list)
    for linha in linhas:
        if filtros.ano_empenho is not None and linha["ano_empenho"] != filtros.ano_empenho:
            continue
        if codigos and _chave_do_elemento(linha) not in codigos:
            continue
        grupos[_chave_do_credor(linha)].append(linha)
    return dict(grupos)


def _credores_esperados(
    grupos: Mapping[str | None, list[Mapping[str, Any]]], filtros: Filtros
) -> set[str | None]:
    """Credores da Lista_Filtrada pelas regras de ``apenas_pagos`` e de ``q`` por CNPJ.

    Na busca por nome devolve os candidatos (o limite superior), e o teste confere o que sobra.
    """
    esperados = set(grupos)
    if filtros.apenas_pagos:
        esperados = {c for c in esperados if _valores_de_referencia(grupos[c])[2] > _ZERO}
    if filtros.q is not None and not filtros.busca_por_nome:
        esperados = {c for c in esperados if c is not None and filtros.q in c}
    return esperados


_LINHAS_EXEMPLO: Final = [
    linha_empenho(cod_empenho=1, cnpj_credor=CNPJ_PADRAO),
    linha_empenho(cod_empenho=2, cnpj_credor=None, credor_exibicao=None),
    linha_empenho(cod_empenho=3, cnpj_credor="123", cod_processo=SEM_PROCESSO),
    linha_empenho(cod_empenho=4, cnpj_credor=CNPJ_PADRAO, cod_processo=SEM_PROCESSO),
]


@settings(max_examples=100, deadline=None)
@example(
    caso=CasoCatalogo(linhas=tuple(_LINHAS_EXEMPLO), catalogo=catalogo_de(_LINHAS_EXEMPLO)),
    filtros=Filtros(apenas_pagos=True),
    limites=[1],
    outra_pagina=(1, 1),
)
@given(
    caso=_casos_st(),
    filtros=filtros_st,
    limites=_limites_st(LIMITE_LISTA_MAXIMO),
    outra_pagina=st.tuples(st.integers(1, LIMITE_LISTA_MAXIMO), st.integers(0, 60)),
)
def test_property_27_lista_conserva_valores_por_pagina(
    caso: CasoCatalogo, filtros: Filtros, limites: list[int], outra_pagina: tuple[int, int]
) -> None:
    """Property 27 (lista): a soma das páginas é igual a ``totais`` e à soma sobre o Recorte.

    **Validates: Requirements 12.16**
    """
    paginas = _percorrer_lista(caso, filtros, limites)
    primeira = paginas[0]
    total = primeira.total
    event(f"paginas={min(len(paginas), 4)}")
    event(f"credores={min(total, 5)}")

    # Cada página repete ``total`` e ``totais``, e o tamanho dela é o que sobra do deslocamento.
    for pagina in paginas:
        assert pagina.total == total
        assert pagina.totais == primeira.totais
        assert len(pagina.itens) == min(pagina.limite, max(total - pagina.deslocamento, 0))

    # Sem lacuna nem sobreposição: cada credor aparece uma vez, e o total fecha com as páginas.
    itens = [item for pagina in paginas for item in pagina.itens]
    credores = [item.cnpj for item in itens]
    assert len(credores) == len(set(credores)) == total
    if None in credores:
        event("grupo_pessoa_fisica")

    # Credores esperados: exatos sem busca por nome; com busca por nome, um subconjunto dos
    # candidatos em que todo nome devolvido contém ``q``.
    grupos = _linhas_por_credor(caso.linhas, filtros)
    candidatos = _credores_esperados(grupos, filtros)
    if filtros.busca_por_nome:
        assert filtros.q is not None
        assert set(credores) <= candidatos
        assert all(_normalizar(filtros.q) in _normalizar(item.nome) for item in itens)
    else:
        assert set(credores) == candidatos

    # Soma de referência sobre o Recorte dos credores que estão na lista.
    linhas_do_recorte = [linha for credor in credores for linha in grupos[credor]]
    referencia = _valores_de_referencia(linhas_do_recorte)

    por_pagina = _valores_dos_textos((i.empenhado, i.liquidado, i.pago) for i in itens)
    totais = primeira.totais
    assert por_pagina == referencia
    assert (
        Decimal(totais.empenhado),
        Decimal(totais.liquidado),
        Decimal(totais.pago),
    ) == referencia
    assert totais.quantidade_empenhos == len(linhas_do_recorte)
    assert totais.quantidade_credores == total
    assert sum(item.quantidade_empenhos for item in itens) == len(linhas_do_recorte)

    # Cada item também fecha com as linhas do credor dele.
    for item in itens:
        linhas_do_credor = grupos[item.cnpj]
        assert _valores_dos_textos(
            [(item.empenhado, item.liquidado, item.pago)]
        ) == _valores_de_referencia(linhas_do_credor)
        assert item.quantidade_empenhos == len(linhas_do_credor)

    # ``limite`` e ``deslocamento`` quaisquer não mudam ``total`` nem ``totais``.
    limite, deslocamento = outra_pagina
    outra = _pedir_lista(caso, filtros, limite=limite, deslocamento=deslocamento)
    assert outra.total == total
    assert outra.totais == totais


# --- Empenhos de um fornecedor ----------------------------------------------------------------

_CNPJS_FORNECEDOR: Final = CNPJS_DO_POOL[:2]
"""Dois CNPJs que dominam as linhas geradas, para o fornecedor ter vários empenhos."""


def _percorrer_empenhos(
    recorte: Sequence[LinhaEmpenho], limites: Sequence[int]
) -> list[PaginaEmpenhosFornecedor]:
    """Páginas consecutivas dos empenhos, sem lacuna nem sobreposição, até passar do total."""
    paginas: list[PaginaEmpenhosFornecedor] = []
    deslocamento = 0
    while True:
        limite = limites[min(len(paginas), len(limites) - 1)]
        pagina = paginar_empenhos_fornecedor(recorte, limite=limite, deslocamento=deslocamento)
        paginas.append(pagina)
        deslocamento += limite
        if deslocamento >= pagina.total:
            return paginas


def _valores_do_resumo(resumo: ResumoFornecedor) -> Valores:
    return _valores_dos_textos([(resumo.empenhado, resumo.liquidado, resumo.pago)])


@settings(max_examples=100, deadline=None)
@given(
    caso=_casos_st(
        linha_empenho_st(cnpj=st.one_of(st.sampled_from(_CNPJS_FORNECEDOR), cnpj_credor_st))
    ),
    cnpj=st.sampled_from(_CNPJS_FORNECEDOR),
    ano_empenho=st.one_of(st.none(), st.none(), anos_empenho_st),
    limites=_limites_st(LIMITE_EMPENHOS_FORNECEDOR_MAXIMO),
    outra_pagina=st.tuples(st.integers(1, LIMITE_EMPENHOS_FORNECEDOR_MAXIMO), st.integers(0, 60)),
)
def test_property_27_empenhos_do_fornecedor_conservam_valores_por_pagina(
    caso: CasoCatalogo,
    cnpj: str,
    ano_empenho: int | None,
    limites: list[int],
    outra_pagina: tuple[int, int],
) -> None:
    """Property 27 (detalhe): a soma dos ``empenhos`` é igual a ``resumo`` e à soma sobre o CNPJ.

    **Validates: Requirements 12.16**
    """
    # Mesma composição de ``ServicoDashboardPadrao.obter_fornecedor``.
    linhas_cnpj = linhas_do_cnpj(todas_as_linhas(caso.catalogo), cnpj)
    recorte = filtrar_por_ano(linhas_cnpj, ano_empenho)
    resumo = montar_resumo_fornecedor(cnpj, recorte)

    referencia = [
        linha
        for linha in caso.linhas
        if linha["cnpj_credor"] == cnpj
        and (ano_empenho is None or linha["ano_empenho"] == ano_empenho)
    ]
    valores_de_referencia = _valores_de_referencia(referencia)

    paginas = _percorrer_empenhos(recorte, limites)
    event(f"paginas={min(len(paginas), 4)}")

    for pagina in paginas:
        assert pagina.total == resumo.quantidade_empenhos == len(referencia)
        assert len(pagina.itens) == min(pagina.limite, max(pagina.total - pagina.deslocamento, 0))

    # Sem lacuna nem sobreposição: cada empenho do Recorte_Ano aparece uma única vez.
    itens = [item for pagina in paginas for item in pagina.itens]
    chaves = [(item.ano_empenho, item.cod_empenho) for item in itens]
    assert len(chaves) == len(set(chaves)) == len(referencia)
    assert set(chaves) == {(linha["ano_empenho"], linha["cod_empenho"]) for linha in referencia}

    por_pagina = _valores_dos_textos((i.empenhado, i.liquidado, i.pago) for i in itens)
    assert por_pagina == _valores_do_resumo(resumo) == valores_de_referencia

    # ``limite`` e ``deslocamento`` quaisquer não mudam ``total``.
    limite, deslocamento = outra_pagina
    outra = paginar_empenhos_fornecedor(recorte, limite=limite, deslocamento=deslocamento)
    assert outra.total == resumo.quantidade_empenhos
