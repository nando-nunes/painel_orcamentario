"""Apoio de testes da tela Fornecedores (``/v1/dashboard/fornecedores*``).

Reúne o que os testes de ``tests/contrato/test_dashboard_fornecedores*.py`` repartem:

- ``linha_empenho`` e ``catalogo_de``: uma linha bruta de ``vw_empenho_atual`` (as 25 colunas do
  catálogo) e o ``CatalogoProcessos`` montado por ``construir_catalogo``, com a máscara de CPF.
- ``RepositorioProcessosFalso`` e ``RepositorioFornecedoresFalso``: repositórios em memória que
  respeitam os Protocols ``RepositorioProcessos`` e ``RepositorioFornecedores``, com contador de
  chamadas, falha injetável e, no de processos, um gancho para ``threading.Barrier``.
- Estratégias Hypothesis: CNPJs, ``cnpj_credor`` fora do padrão, ``Decimal`` de 2 casas, elemento
  de despesa, CPFs válidos, textos com CPF, linhas, listas de linhas e catálogos.

Os campos descritivos das linhas geradas (órgão, elemento, nome do credor, objeto) saem de
conjuntos pequenos e sem relação entre si, para que os desempates dos testes de propriedade
apareçam com frequência. Quem precisa de outra regra fixa o campo com ``.map`` sobre a linha, ou
passa a estratégia do campo a ``linha_empenho_st``.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Final

from hypothesis import strategies as st

from smdhc_etl.db.repositorios.dashboard import (
    COLUNAS_CATALOGO_EMPENHO,
    RepositorioFornecedores,
    RepositorioProcessos,
)
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoProcessos,
    construir_catalogo,
    normalizar_processo,
)
from smdhc_etl.utils.lgpd import cpf_valido

CARREGADO_EM: Final = datetime(2026, 11, 25, tzinfo=UTC)
COD_PROCESSO: Final = "6074202600047317"
CNPJ_PADRAO: Final = "12345678000199"
CPF_VALIDO: Final = "52998224725"
"""CPF com os dois dígitos verificadores corretos, para exemplos fixos."""

ESPERA_S: Final = 10.0
"""Teto de segurança das esperas (barreira e eventos); só estoura se houver defeito."""

# --- Linhas e catálogo ------------------------------------------------------------------------


def linha_empenho(**sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``vw_empenho_atual`` com as 25 colunas do catálogo, como o repositório a devolve."""
    base: dict[str, Any] = {
        "ano_empenho": 2026,
        "cod_empenho": 1,
        "data_emissao": date(2026, 3, 1),
        "num_reserva": None,
        "cod_processo": COD_PROCESSO,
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
        "cnpj_credor": CNPJ_PADRAO,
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


def catalogo_de(
    linhas: Iterable[Mapping[str, Any]], *, carregado_em: datetime = CARREGADO_EM
) -> CatalogoProcessos:
    """Snapshot das ``linhas`` brutas por ``construir_catalogo`` (máscara de CPF inclusive)."""
    return construir_catalogo(linhas, carregado_em=carregado_em)


# --- Repositórios falsos ----------------------------------------------------------------------


@dataclass
class RepositorioProcessosFalso:
    """``RepositorioProcessos`` em memória, com contador de chamadas por método.

    ``falhas`` mapeia o nome do método a uma exceção levantada quando ele é chamado (a chamada
    ainda é contada). As quatro seções sob demanda saem vazias por padrão.

    Gancho para ``threading.Barrier``: ``empenhos_para_catalogo`` sinaliza ``entrou`` e, se
    ``barreira`` estiver definida, espera nela antes de devolver as linhas (ou de levantar a
    falha). Com uma barreira de 2 partes, o teste fica com a outra: dispara as chamadas
    concorrentes, espera ``entrou``, dá uma janela às demais threads e só então chega à barreira
    para liberar a carga. Contadores e ``falhas`` são lidos e escritos sob trava, porque as
    chamadas concorrentes são o caso de uso.
    """

    empenhos: list[dict[str, Any]] = field(default_factory=list)
    reservas: list[dict[str, Any]] = field(default_factory=list)
    contratos: list[dict[str, Any]] = field(default_factory=list)
    liquidacoes: list[dict[str, Any]] = field(default_factory=list)
    compromissos: list[dict[str, Any]] = field(default_factory=list)
    falhas: dict[str, Exception] = field(default_factory=dict)
    chamadas: dict[str, int] = field(default_factory=dict)
    barreira: threading.Barrier | None = None
    entrou: threading.Event = field(default_factory=threading.Event)
    _trava: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def _registrar(self, metodo: str) -> Exception | None:
        """Conta a chamada e devolve a falha injetada para ``metodo``; quem chama a levanta."""
        with self._trava:
            self.chamadas[metodo] = self.chamadas.get(metodo, 0) + 1
            return self.falhas.get(metodo)

    def _secao(self, metodo: str, linhas: list[dict[str, Any]]) -> list[dict[str, Any]]:
        falha = self._registrar(metodo)
        if falha is not None:
            raise falha
        return list(linhas)

    @property
    def chamadas_catalogo(self) -> int:
        """Quantas vezes ``empenhos_para_catalogo`` foi chamado (cargas de ``vw_empenho_atual``)."""
        with self._trava:
            return self.chamadas.get("empenhos_para_catalogo", 0)

    @property
    def chamadas_externas(self) -> int:
        """Total de consultas às quatro seções sob demanda (tudo menos o catálogo)."""
        with self._trava:
            return sum(n for m, n in self.chamadas.items() if m != "empenhos_para_catalogo")

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        falha = self._registrar("empenhos_para_catalogo")
        self.entrou.set()
        if self.barreira is not None:
            self.barreira.wait(ESPERA_S)
        if falha is not None:
            raise falha
        return list(self.empenhos)

    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]:
        return self._secao("reservas_do_processo", self.reservas)

    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]:
        return self._secao("contratos_do_processo", self.contratos)

    def liquidacoes_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return self._secao("liquidacoes_do_processo", self.liquidacoes)

    def compromissos_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return self._secao("compromissos_do_processo", self.compromissos)


@dataclass
class RepositorioFornecedoresFalso:
    """``RepositorioFornecedores`` em memória: ``contratos_do_cnpj`` com contador e falha injetável.

    Devolve as linhas de ``contratos`` na ordem dada, cortadas em ``limite``, como o ``LIMIT`` do
    SQL. As colunas de janela (``total`` e ``qtd_suspeitos``) vêm nas próprias linhas, como no
    SQL, onde valem para o conjunto antes do corte. O fake não filtra por CNPJ: o filtro é do
    SQL, e a consulta é coberta em ``test_dashboard_fornecedores_sql.py``.

    ``falha`` é levantada em toda chamada (que ainda é contada). ``cnpjs_pedidos`` e
    ``limites_pedidos`` guardam os argumentos recebidos, na ordem das chamadas.
    """

    contratos: list[dict[str, Any]] = field(default_factory=list)
    falha: Exception | None = None
    chamadas: int = 0
    cnpjs_pedidos: list[str] = field(default_factory=list)
    limites_pedidos: list[int] = field(default_factory=list)
    _trava: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def contratos_do_cnpj(self, cnpj: str, *, limite: int) -> list[dict[str, Any]]:
        with self._trava:
            self.chamadas += 1
            self.cnpjs_pedidos.append(cnpj)
            self.limites_pedidos.append(limite)
            falha = self.falha
            linhas = [dict(linha) for linha in self.contratos[:limite]]
        if falha is not None:
            raise falha
        return linhas


def como_repositorio_processos(repositorio: RepositorioProcessosFalso) -> RepositorioProcessos:
    """Passa o fake como ``RepositorioProcessos``; o mypy confere o Protocol aqui."""
    return repositorio


def como_repositorio_fornecedores(
    repositorio: RepositorioFornecedoresFalso,
) -> RepositorioFornecedores:
    """Passa o fake como ``RepositorioFornecedores``; o mypy confere o Protocol aqui."""
    return repositorio


# --- Estratégias: CPF -------------------------------------------------------------------------


def _digitos_verificadores(base: list[int]) -> str:
    """Os 11 dígitos de um CPF a partir dos 9 primeiros, pela conta da Receita."""
    digitos = list(base)
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        digitos.append(soma * 10 % 11 % 10)
    return "".join(map(str, digitos))


def formatar_cpf(cpf: str) -> str:
    """``12345678901`` vira ``123.456.789-01``."""
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


cpfs_st: st.SearchStrategy[str] = (
    st.lists(st.integers(0, 9), min_size=9, max_size=9)
    .map(_digitos_verificadores)
    .filter(cpf_valido)  # recusa as sequências de um dígito só (111.111.111-11 e afins)
)
"""CPF com os dois dígitos verificadores corretos, só com dígitos."""

_letras_st = st.text(
    alphabet=st.characters(categories=("Lu", "Ll"), max_codepoint=0x24F), min_size=0, max_size=12
)
_separadores_st = st.sampled_from([" ", ", ", " - ", " / "])


@st.composite
def textos_com_cpf_st(draw: st.DrawFn, cpf: str) -> str:
    """Texto livre (nome de credor, objeto, descrição) com ``cpf`` no começo, no meio ou no fim.

    O CPF aparece com ou sem pontuação. Os textos ao redor só têm letras, então o CPF nunca fica
    colado em outro dígito.
    """
    escrito = draw(st.sampled_from([cpf, formatar_cpf(cpf)]))
    antes = draw(_letras_st)
    depois = draw(_letras_st)
    sep_antes = draw(_separadores_st) if antes else ""
    sep_depois = draw(_separadores_st) if depois else ""
    return f"{antes}{sep_antes}{escrito}{sep_depois}{depois}"


# --- Estratégias: CNPJ e credor ---------------------------------------------------------------

_DIGITOS: Final = "0123456789"

CNPJS_DO_POOL: Final = ("12345678000199", "98765432000110", "11222333000181", "55666777000102")
"""Poucos CNPJs fixos: sorteados em várias linhas, formam credores com mais de um empenho."""

cnpjs_14_st: st.SearchStrategy[str] = st.text(alphabet=_DIGITOS, min_size=14, max_size=14)
"""CNPJ com exatamente 14 dígitos numéricos."""

cnpjs_do_pool_st: st.SearchStrategy[str] = st.sampled_from(CNPJS_DO_POOL)

cnpjs_invalidos_st: st.SearchStrategy[str | None] = st.one_of(
    st.none(),
    st.just(""),
    st.text(alphabet=_DIGITOS, min_size=1, max_size=13),
    st.text(alphabet=_DIGITOS, min_size=15, max_size=20),
    st.text(alphabet=_DIGITOS, min_size=11, max_size=11),  # tamanho de um CPF
)
"""``cnpj_credor`` que não é de credor pessoa jurídica: nulo, vazio ou de tamanho errado."""


@st.composite
def _cnpj_credor(draw: st.DrawFn) -> str | None:
    # Metade do pool (credores com vários empenhos), um quarto de 14 dígitos quaisquer e um quarto
    # fora do padrão. ``st.one_of`` achata as ramificações de ``cnpjs_invalidos_st`` e daria às
    # linhas sem CNPJ válido a maior parte dos sorteios.
    tipo = draw(st.sampled_from(["pool", "pool", "14", "invalido"]))
    if tipo == "pool":
        return draw(cnpjs_do_pool_st)
    return draw(cnpjs_14_st if tipo == "14" else cnpjs_invalidos_st)


cnpj_credor_st: st.SearchStrategy[str | None] = _cnpj_credor()
"""``cnpj_credor`` de uma linha: do pool, de 14 dígitos qualquer, ou fora do padrão."""

NOMES_CREDOR: Final = (
    "Instituto Ação",
    "GRANTERRA LTDA",
    "Comércio Ágil ME",
    "Folha de Pagamento Executivo",
    "FOLHA DE PAGAMENTO - AUTARQUIA",
    "Associação Beneficente Vida",
)

nomes_credor_st: st.SearchStrategy[str | None] = st.one_of(
    st.none(),
    st.sampled_from(NOMES_CREDOR),
    st.text(
        alphabet=st.characters(categories=("Lu", "Ll"), max_codepoint=0x24F),
        min_size=1,
        max_size=20,
    ),
)
"""``credor_exibicao`` sem CPF: nulo, nome de um conjunto pequeno (acento e caixa) ou só letras."""

# --- Estratégias: dinheiro --------------------------------------------------------------------

ZERO: Final = Decimal("0.00")
TETO_VALOR: Final = Decimal("1000000.00")


def decimais_st(
    *, minimo: Decimal = ZERO, maximo: Decimal = TETO_VALOR
) -> st.SearchStrategy[Decimal]:
    """``Decimal`` finito com 2 casas, entre ``minimo`` e ``maximo``."""
    return st.decimals(
        min_value=minimo, max_value=maximo, places=2, allow_nan=False, allow_infinity=False
    )


decimais_ou_zero_st: st.SearchStrategy[Decimal] = st.one_of(st.just(ZERO), decimais_st())
"""Como ``decimais_st``, com zero sorteado com frequência (exercita ``apenas_pagos``)."""

decimais_opcionais_st: st.SearchStrategy[Decimal | None] = st.one_of(st.none(), decimais_ou_zero_st)
"""Coluna opcional de valor: nula, zero ou um ``Decimal`` de 2 casas."""


@st.composite
def valores_empenho_st(draw: st.DrawFn) -> dict[str, Decimal | None]:
    """As sete colunas de valor de uma linha.

    ``val_anulado_empenho`` não passa de ``val_total_empenhado``. ``val_empenhado_liquido``,
    ``val_liquidado_restos`` e ``val_pago_restos`` podem ser nulas, como nas linhas do PAINEL.
    """
    total = draw(decimais_st())
    return {
        "val_total_empenhado": total,
        "val_anulado_empenho": draw(decimais_st(maximo=total)),
        "val_empenhado_liquido": draw(st.one_of(st.none(), decimais_st(maximo=total))),
        "val_liquidado": draw(decimais_ou_zero_st),
        "val_liquidado_restos": draw(decimais_opcionais_st),
        "val_pago_exercicio": draw(decimais_ou_zero_st),
        "val_pago_restos": draw(decimais_opcionais_st),
    }


# --- Estratégias: elemento, órgão, processo e ano ---------------------------------------------

COD_ELEMENTO_NAO_INFORMADO: Final = "-1"
COD_ELEMENTOS: Final = ("33903900", "33903000", "33904000", "44905200")
DESC_ELEMENTOS: Final = ("Serviços de Terceiros", "Material de Consumo", "Obras e Instalações")
COD_ORGAOS: Final = ("10", "20", "30")
DESC_ORGAOS: Final = ("Secretaria A", "Secretaria B", "Fundação São José")
CODIGOS_PROCESSO: Final = ("6074202600047317", "1234202500000011", "9876202400000022")
CODIGOS_SEM_PROCESSO: Final[tuple[str | None, ...]] = (SEM_PROCESSO, None)
ANOS_EMPENHO: Final = (2023, 2024, 2025, 2026)

cod_elemento_st: st.SearchStrategy[str | None] = st.one_of(
    st.none(), st.just(COD_ELEMENTO_NAO_INFORMADO), st.sampled_from(COD_ELEMENTOS)
)
"""``cod_elemento`` de uma linha: nulo, ``"-1"`` (não informado) ou um dos códigos do conjunto."""

desc_elemento_st: st.SearchStrategy[str | None] = st.one_of(
    st.none(), st.sampled_from(DESC_ELEMENTOS)
)
cod_orgao_st: st.SearchStrategy[str | None] = st.one_of(st.none(), st.sampled_from(COD_ORGAOS))
desc_orgao_st: st.SearchStrategy[str | None] = st.one_of(st.none(), st.sampled_from(DESC_ORGAOS))
anos_empenho_st: st.SearchStrategy[int] = st.sampled_from(ANOS_EMPENHO)

codigos_com_processo_st: st.SearchStrategy[str | None] = st.sampled_from(CODIGOS_PROCESSO)
codigos_sem_processo_st: st.SearchStrategy[str | None] = st.sampled_from(CODIGOS_SEM_PROCESSO)
codigos_processo_st: st.SearchStrategy[str | None] = st.one_of(
    codigos_com_processo_st, codigos_sem_processo_st
)
"""``cod_processo`` de uma linha: processo de 16 dígitos, sentinela ``000000000000`` ou nulo."""

objetos_st: st.SearchStrategy[str | None] = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(categories=("Lu", "Ll"), max_codepoint=0x24F),
        min_size=1,
        max_size=30,
    ),
)

# --- Estratégias: linhas, listas e catálogos --------------------------------------------------


@st.composite
def linha_empenho_st(
    draw: st.DrawFn,
    *,
    cnpj: st.SearchStrategy[str | None] = cnpj_credor_st,
    cod_processo: st.SearchStrategy[str | None] = codigos_processo_st,
    ano_empenho: st.SearchStrategy[int] = anos_empenho_st,
    cod_orgao: st.SearchStrategy[str | None] = cod_orgao_st,
    cod_elemento: st.SearchStrategy[str | None] = cod_elemento_st,
    credor_exibicao: st.SearchStrategy[str | None] = nomes_credor_st,
    objeto: st.SearchStrategy[str | None] = objetos_st,
) -> dict[str, Any]:
    """Uma linha bruta de ``vw_empenho_atual``, com as sete estratégias de campo substituíveis.

    A data de emissão, quando existe, cai dentro do ``ano_empenho`` sorteado. ``cod_empenho`` sai
    de um intervalo largo; use ``linhas_empenho_st`` para uma lista com códigos únicos.
    """
    ano = draw(ano_empenho)
    emissao = draw(
        st.one_of(st.none(), st.dates(min_value=date(ano, 1, 1), max_value=date(ano, 12, 31)))
    )
    return linha_empenho(
        ano_empenho=ano,
        cod_empenho=draw(st.integers(1, 9999)),
        data_emissao=emissao,
        cod_processo=draw(cod_processo),
        cod_origem_dado=draw(st.sampled_from(["PAINEL", "SOF_API"])),
        cod_orgao=draw(cod_orgao),
        desc_orgao=draw(desc_orgao_st),
        cod_elemento=draw(cod_elemento),
        desc_elemento=draw(desc_elemento_st),
        is_emenda_parlamentar=draw(st.booleans()),
        cnpj_credor=draw(cnpj),
        credor_exibicao=draw(credor_exibicao),
        objeto=draw(objeto),
        **draw(valores_empenho_st()),
    )


def _numerar_empenhos(linhas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**linha, "cod_empenho": n} for n, linha in enumerate(linhas, start=1)]


def linhas_empenho_st(
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    *,
    min_size: int = 0,
    max_size: int = 12,
) -> st.SearchStrategy[list[dict[str, Any]]]:
    """Lista de linhas brutas de ``linha`` (padrão: ``linha_empenho_st()``), com ``cod_empenho``
    único (1, 2, 3, ...), como a chave ``(ano_empenho, cod_empenho)`` da view."""
    return st.lists(
        linha if linha is not None else linha_empenho_st(), min_size=min_size, max_size=max_size
    ).map(_numerar_empenhos)


@dataclass(frozen=True, slots=True)
class CasoCatalogo:
    """Linhas brutas geradas e o catálogo montado a partir delas.

    As linhas servem de referência independente do serviço (soma em ``Decimal`` escrita no teste);
    o catálogo é o que o serviço recebe.
    """

    linhas: tuple[dict[str, Any], ...]
    catalogo: CatalogoProcessos


def _sem_processo(cod_processo: object) -> bool:
    """A linha vai para ``linhas_sem_processo`` (nulo ou fora dos 16 dígitos)."""
    return cod_processo is None or normalizar_processo(str(cod_processo)) is None


@st.composite
def casos_catalogo_st(
    draw: st.DrawFn,
    *,
    sem_processo: bool | None = None,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    max_linhas: int = 12,
) -> CasoCatalogo:
    """Linhas e catálogo, com ``linhas_sem_processo`` controlado por ``sem_processo``.

    - ``None``: o que a estratégia de linha sortear.
    - ``True``: ao menos uma linha sem processo (``000000000000`` ou nulo); o catálogo tem ao
      menos uma linha.
    - ``False``: nenhuma linha sem processo (as sorteadas passam a ter ``COD_PROCESSO``).
    """
    linhas = draw(linhas_empenho_st(linha, min_size=1 if sem_processo else 0, max_size=max_linhas))
    if sem_processo is False:
        linhas = [
            {**item, "cod_processo": COD_PROCESSO} if _sem_processo(item["cod_processo"]) else item
            for item in linhas
        ]
    elif sem_processo is True:
        posicao = draw(st.integers(0, len(linhas) - 1))
        codigo = draw(codigos_sem_processo_st)
        linhas[posicao] = {**linhas[posicao], "cod_processo": codigo}
    return CasoCatalogo(linhas=tuple(linhas), catalogo=catalogo_de(linhas))


def catalogos_st(
    *,
    sem_processo: bool | None = None,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    max_linhas: int = 12,
) -> st.SearchStrategy[CatalogoProcessos]:
    """Só o catálogo de ``casos_catalogo_st`` (mesmos argumentos)."""
    return casos_catalogo_st(sem_processo=sem_processo, linha=linha, max_linhas=max_linhas).map(
        lambda caso: caso.catalogo
    )
