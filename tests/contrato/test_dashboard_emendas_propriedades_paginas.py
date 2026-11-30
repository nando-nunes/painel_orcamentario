"""Property 7: conservação dos totais por página e pertencimento ao Recorte_Emendas.

Percorre ``montar_resposta_empenhos_emendas`` do começo ao fim, com ``limite`` diferente a cada
página, e confere que:

- os itens de todas as páginas são exatamente os Empenhos_Emenda do Recorte, sem repetição nem
  omissão, e nenhuma Linha_Empenho com ``is_emenda_parlamentar`` falso aparece;
- a soma de ``empenhado``, ``liquidado`` e ``pago`` das páginas, em ``Decimal``, é igual a
  ``totais`` e à soma das Regras_Dinheiro sobre o Recorte (``soma_regras_dinheiro``);
- ``totais.quantidade_empenhos`` é igual a ``total``, e o Recorte vazio dá ``"0.00"`` e 0.

Os Empenhos_Emenda esperados saem das linhas brutas que geram o catálogo (``is_emenda_parlamentar``,
``ano_empenho`` e ``cod_projeto_atividade`` lidos ali) e são identificados por
``(ano_empenho, cod_empenho)``, chave única das linhas geradas. Eles não passam por
``recorte_emendas``. O dinheiro de referência vem de ``soma_regras_dinheiro``, que soma as
Regras_Dinheiro das ``LinhaEmpenho`` do catálogo sem chamar nada de ``dashboard_emendas``.

**Validates: Requirements 1.11, 4.1, 4.2, 4.3, 4.5, 6.11**
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from apoio.dashboard_emendas import (
    CasoCatalogo,
    SomaDinheiro,
    casos_catalogo_st,
    casos_emenda_st,
    catalogo_de,
    linha_emenda_st,
    linha_empenho,
    linhas_empenho_st,
    soma_regras_dinheiro,
)
from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from smdhc_etl.services.dashboard_emendas import (
    ItemEmpenhoEmenda,
    RespostaEmpenhosEmendas,
    montar_resposta_empenhos_emendas,
)
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO, CatalogoProcessos, LinhaEmpenho

TTL_S: Final = 300.0
_ZERO: Final = Decimal(0)
LIMITE_MAXIMO: Final = 500
"""Maior ``limite`` aceito pela rota (requisito 1.7)."""

ANO_AUSENTE: Final = 2099
"""Ano válido para a rota que nenhuma linha gerada tem (``anos_empenho_st`` vai de 2023 a 2026)."""
PA_AUSENTE: Final = "0000"
"""PA válido para a rota que nenhuma linha gerada tem (``COD_PROJETOS_ATIVIDADE``)."""

type Chave = tuple[int, int]
"""``(ano_empenho, cod_empenho)``: único em cada lista gerada, porque ``cod_empenho`` é numerado."""

# --- Referência, independente do código sob teste ---------------------------------------------


def _chave_bruta(linha: Mapping[str, Any]) -> Chave:
    return (linha["ano_empenho"], linha["cod_empenho"])


def _esperadas(
    linhas: Iterable[Mapping[str, Any]],
    *,
    ano_empenho: int | None,
    cod_projeto_atividade: str | None,
) -> set[Chave]:
    """Empenhos_Emenda do Recorte: ``is_emenda_parlamentar`` verdadeiro e os dois filtros."""
    return {
        _chave_bruta(linha)
        for linha in linhas
        if linha["is_emenda_parlamentar"]
        and (ano_empenho is None or linha["ano_empenho"] == ano_empenho)
        and (
            cod_projeto_atividade is None or linha["cod_projeto_atividade"] == cod_projeto_atividade
        )
    }


def _linhas_do_catalogo(catalogo: CatalogoProcessos) -> dict[Chave, LinhaEmpenho]:
    """Toda ``LinhaEmpenho`` do catálogo (com e sem processo) pela chave ``(ano, cod_empenho)``."""
    todas = [linha for linhas in catalogo.linhas_por_processo.values() for linha in linhas]
    todas.extend(catalogo.linhas_sem_processo)
    return {(linha.ano_empenho, linha.cod_empenho): linha for linha in todas}


def _valores_dos_itens(itens: Iterable[ItemEmpenhoEmenda]) -> SomaDinheiro:
    """Soma, em ``Decimal``, os valores que a API devolve (texto com 2 casas)."""
    empenhado = liquidado = pago = _ZERO
    for item in itens:
        empenhado += Decimal(item.empenhado)
        liquidado += Decimal(item.liquidado)
        pago += Decimal(item.pago)
    return SomaDinheiro(empenhado=empenhado, liquidado=liquidado, pago=pago)


def _chaves_dos_itens(itens: Iterable[ItemEmpenhoEmenda]) -> list[Chave]:
    return [(item.ano_empenho, item.cod_empenho) for item in itens]


# --- Estratégias ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Cenario:
    """Catálogo, filtros e paginação de um exemplo.

    ``limites[n]`` é o ``limite`` da página ``n`` do percurso (esgotada a lista, vale o último), e
    ``outra_pagina`` é um par ``(limite, deslocamento)`` qualquer, fora do percurso.
    """

    caso: CasoCatalogo
    ano_empenho: int | None
    cod_projeto_atividade: str | None
    limites: tuple[int, ...]
    outra_pagina: tuple[int, int]


@st.composite
def _casos_grandes_st(draw: st.DrawFn) -> CasoCatalogo:
    """Catálogo de 6 a 16 linhas, com emenda e outras despesas, com e sem processo.

    ``casos_emenda_st`` gera listas de cerca de 5 linhas, e o Recorte quase nunca passa de uma
    página com ``limite`` 1 a 3. Aqui a lista é maior, para o percurso ter várias páginas.
    """
    linhas = draw(linhas_empenho_st(linha_emenda_st(), min_size=6, max_size=16))
    return CasoCatalogo(linhas=tuple(linhas), catalogo=catalogo_de(linhas))


_casos_st: st.SearchStrategy[CasoCatalogo] = st.one_of(
    casos_emenda_st(),
    casos_emenda_st(sem_processo=True),
    casos_emenda_st(sem_processo=False),
    _casos_grandes_st(),
    _casos_grandes_st(),
    _casos_grandes_st(),
    # Nenhuma linha de emenda: o Recorte é vazio mesmo sem filtro (o catálogo pode ser vazio).
    casos_catalogo_st(linha=linha_emenda_st(emenda=st.just(False))),
)
"""Catálogos com linhas de emenda e de outras despesas, com e sem processo, e sem emenda alguma."""

_limites_st: st.SearchStrategy[tuple[int, ...]] = st.lists(
    st.one_of(st.just(1), st.integers(1, 3), st.integers(1, LIMITE_MAXIMO)),
    min_size=1,
    max_size=6,
).map(tuple)
"""``limite`` de cada página. Valores pequenos dominam, para haver várias páginas."""

_outras_paginas_st: st.SearchStrategy[tuple[int, int]] = st.tuples(
    st.integers(1, LIMITE_MAXIMO),
    st.one_of(st.integers(0, 30), st.integers(0, 100_000)),
)
"""``(limite, deslocamento)`` quaisquer, inclusive com ``deslocamento`` muito além do ``total``."""


@st.composite
def _cenarios_st(draw: st.DrawFn) -> Cenario:
    """Caso e filtros. Cada filtro é ausente, um valor presente nas linhas ou um valor sem linha."""
    caso = draw(_casos_st)
    anos: set[int] = {linha["ano_empenho"] for linha in caso.linhas}
    pas: set[str] = {
        linha["cod_projeto_atividade"]
        for linha in caso.linhas
        if linha["cod_projeto_atividade"] is not None
    }
    opcoes_ano: list[int | None] = [*[None] * 8, ANO_AUSENTE, *sorted(anos)]
    opcoes_pa: list[str | None] = [*[None] * 8, PA_AUSENTE, *sorted(pas)]
    return Cenario(
        caso=caso,
        ano_empenho=draw(st.sampled_from(opcoes_ano)),
        cod_projeto_atividade=draw(st.sampled_from(opcoes_pa)),
        limites=draw(_limites_st),
        outra_pagina=draw(_outras_paginas_st),
    )


# --- Percurso ---------------------------------------------------------------------------------


def _pedir(cenario: Cenario, *, limite: int, deslocamento: int) -> RespostaEmpenhosEmendas:
    return montar_resposta_empenhos_emendas(
        cenario.caso.catalogo,
        ano_empenho=cenario.ano_empenho,
        cod_projeto_atividade=cenario.cod_projeto_atividade,
        limite=limite,
        deslocamento=deslocamento,
        ttl_s=TTL_S,
    )


def _percorrer(cenario: Cenario) -> list[RespostaEmpenhosEmendas]:
    """Páginas consecutivas, sem lacuna nem sobreposição, até o deslocamento passar do total."""
    limites: Sequence[int] = cenario.limites
    paginas: list[RespostaEmpenhosEmendas] = []
    deslocamento = 0
    while True:
        limite = limites[min(len(paginas), len(limites) - 1)]
        pagina = _pedir(cenario, limite=limite, deslocamento=deslocamento)
        paginas.append(pagina)
        deslocamento += limite
        if deslocamento >= pagina.total:
            return paginas


# --- Exemplos fixos ---------------------------------------------------------------------------

_LINHAS_EXEMPLO: Final = [
    linha_empenho(cod_empenho=1, is_emenda_parlamentar=True, cod_projeto_atividade="9234"),
    linha_empenho(
        cod_empenho=2,
        is_emenda_parlamentar=True,
        cod_processo=SEM_PROCESSO,
        cod_projeto_atividade="9234",
    ),
    linha_empenho(cod_empenho=3, is_emenda_parlamentar=True, cod_processo=None),
    linha_empenho(cod_empenho=4, is_emenda_parlamentar=False, cod_projeto_atividade="9234"),
    linha_empenho(cod_empenho=5, is_emenda_parlamentar=False, cod_processo=SEM_PROCESSO),
]
_CASO_EXEMPLO: Final = CasoCatalogo(
    linhas=tuple(_LINHAS_EXEMPLO), catalogo=catalogo_de(_LINHAS_EXEMPLO)
)


@settings(max_examples=100, deadline=None)
@example(
    cenario=Cenario(
        caso=_CASO_EXEMPLO,
        ano_empenho=None,
        cod_projeto_atividade=None,
        limites=(1,),
        outra_pagina=(2, 1),
    )
)
@example(
    cenario=Cenario(
        caso=_CASO_EXEMPLO,
        ano_empenho=None,
        cod_projeto_atividade="9234",
        limites=(2, 1),
        outra_pagina=(LIMITE_MAXIMO, 0),
    )
)
@example(
    cenario=Cenario(
        caso=_CASO_EXEMPLO,
        ano_empenho=ANO_AUSENTE,
        cod_projeto_atividade=None,
        limites=(3,),
        outra_pagina=(1, 100_000),
    )
)
@given(cenario=_cenarios_st())
def test_property_7_totais_conservam_valores_por_pagina_e_pertencem_ao_recorte(
    cenario: Cenario,
) -> None:
    """Property 7: itens e somas das páginas fecham com o Recorte, com ``totais`` e a referência.

    **Validates: Requirements 1.11, 4.1, 4.2, 4.3, 4.5, 6.11**
    """
    caso = cenario.caso
    linhas_do_catalogo = _linhas_do_catalogo(caso.catalogo)
    # Nenhuma linha bruta se perde nem se repete na construção do catálogo (a referência vale).
    assert len(linhas_do_catalogo) == len(caso.linhas)

    esperadas = _esperadas(
        caso.linhas,
        ano_empenho=cenario.ano_empenho,
        cod_projeto_atividade=cenario.cod_projeto_atividade,
    )
    fora_do_recorte = set(linhas_do_catalogo) - esperadas
    nao_emenda = {
        _chave_bruta(linha) for linha in caso.linhas if not linha["is_emenda_parlamentar"]
    }
    em_sem_processo = {
        (linha.ano_empenho, linha.cod_empenho) for linha in caso.catalogo.linhas_sem_processo
    }

    paginas = _percorrer(cenario)
    primeira = paginas[0]
    total = primeira.total
    totais = primeira.totais
    event(f"paginas={min(len(paginas), 4)}")
    event(f"empenhos_do_recorte={min(len(esperadas), 5)}")
    if esperadas & em_sem_processo:
        event("emenda_sem_processo")
    if nao_emenda:
        event("com_linha_de_outra_despesa")

    # ``total`` e ``totais`` cobrem o Recorte inteiro e se repetem em todas as páginas.
    for pagina in paginas:
        assert pagina.total == total
        assert pagina.totais == totais

    # Os itens de todas as páginas são os Empenhos_Emenda do Recorte, sem repetição nem omissão.
    itens = [item for pagina in paginas for item in pagina.itens]
    chaves = _chaves_dos_itens(itens)
    assert len(chaves) == len(set(chaves)), "empenho repetido entre páginas"
    assert set(chaves) == esperadas
    assert total == len(esperadas)
    # Nenhuma Linha_Empenho com is_emenda_parlamentar falso aparece.
    assert set(chaves).isdisjoint(nao_emenda)
    assert set(chaves).isdisjoint(fora_do_recorte)

    # Soma das páginas == totais == soma das Regras_Dinheiro sobre o Recorte.
    referencia = soma_regras_dinheiro(linhas_do_catalogo[chave] for chave in esperadas)
    por_pagina = _valores_dos_itens(itens)
    valores_totais = SomaDinheiro(
        empenhado=Decimal(totais.empenhado),
        liquidado=Decimal(totais.liquidado),
        pago=Decimal(totais.pago),
    )
    assert por_pagina == referencia
    assert valores_totais == referencia
    assert totais.quantidade_empenhos == total

    # Cada página fecha com as linhas dos próprios itens (a conservação vale página a página).
    for pagina in paginas:
        linhas_da_pagina = [linhas_do_catalogo[c] for c in _chaves_dos_itens(pagina.itens)]
        assert _valores_dos_itens(pagina.itens) == soma_regras_dinheiro(linhas_da_pagina)

    # Recorte vazio: uma só página, sem itens, com "0.00" e zero empenhos.
    if not esperadas:
        assert len(paginas) == 1
        assert primeira.itens == []
        assert total == 0
        assert (totais.empenhado, totais.liquidado, totais.pago) == ("0.00", "0.00", "0.00")
        assert totais.quantidade_empenhos == 0

    # ``limite`` e ``deslocamento`` quaisquer não mudam ``total`` nem ``totais``, e a página
    # devolvida só tem empenhos do Recorte, sem repetição, até ``limite``.
    limite, deslocamento = cenario.outra_pagina
    outra = _pedir(cenario, limite=limite, deslocamento=deslocamento)
    assert outra.total == total
    assert outra.totais == totais
    chaves_outra = _chaves_dos_itens(outra.itens)
    assert len(chaves_outra) <= limite
    assert len(chaves_outra) == len(set(chaves_outra))
    assert set(chaves_outra) <= esperadas
    assert _valores_dos_itens(outra.itens) == soma_regras_dinheiro(
        linhas_do_catalogo[c] for c in chaves_outra
    )
    if deslocamento >= total:
        assert outra.itens == []
