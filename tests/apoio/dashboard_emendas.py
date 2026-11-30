"""Apoio de testes da tela Emendas (``GET /v1/dashboard/emendas/empenhos``).

Reaproveita, por import, o apoio de ``tests/apoio/dashboard_fornecedores.py`` (linhas e catálogo,
repositórios falsos, CPFs e as estratégias de linha, lista e caso de catálogo), que não é editado.
Os nomes reexportados estão em ``__all__``, e os testes de emendas importam tudo daqui.

Acrescenta só o que a feature precisa a mais:

- ``cod_projeto_atividade_st`` e ``desc_projeto_atividade_st``: poucos valores, para que os filtros
  por PA e os empates apareçam com frequência.
- ``linha_emenda_st``: uma linha que sorteia ``is_emenda_parlamentar`` verdadeiro e falso e
  ``cod_projeto_atividade``. ``linha_empenho_st`` também sorteia o primeiro, mas não deixa
  controlá-lo.
- ``casos_emenda_st`` e ``catalogos_emenda_st``: como ``casos_catalogo_st`` e ``catalogos_st``,
  com ao menos uma linha de emenda em cada catálogo.
- ``soma_regras_dinheiro``: soma de referência das Regras_Dinheiro, escrita fora do serviço.
- ``cliente_de``: ``TestClient`` sobre a aplicação com um ``ServicoDashboard`` dado.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Final, NamedTuple

from fastapi.testclient import TestClient
from hypothesis import strategies as st

from apoio.dashboard_fornecedores import (
    CasoCatalogo,
    RepositorioFornecedoresFalso,
    RepositorioProcessosFalso,
    casos_catalogo_st,
    catalogo_de,
    como_repositorio_fornecedores,
    como_repositorio_processos,
    cpfs_st,
    linha_empenho,
    linha_empenho_st,
    linhas_empenho_st,
    textos_com_cpf_st,
)
from smdhc_etl.api.app import create_app
from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.config import Configuracao
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ServicoDashboard, ServicoDashboardPadrao
from smdhc_etl.services.dashboard_processos import (
    CatalogoProcessos,
    LinhaEmpenho,
    empenhado_liquido_da_linha,
    liquidado_da_linha,
    pago_da_linha,
)
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

__all__ = [
    "COD_PROJETOS_ATIVIDADE",
    "DESC_PROJETOS_ATIVIDADE",
    "OPERADOR_DE_TESTE",
    "CasoCatalogo",
    "RepositorioFornecedoresFalso",
    "RepositorioProcessosFalso",
    "SomaDinheiro",
    "casos_catalogo_st",
    "casos_emenda_st",
    "catalogo_de",
    "catalogos_emenda_st",
    "cliente_de",
    "cod_projeto_atividade_st",
    "como_repositorio_fornecedores",
    "como_repositorio_processos",
    "cpfs_st",
    "desc_projeto_atividade_st",
    "linha_emenda_st",
    "linha_empenho",
    "linha_empenho_st",
    "linhas_empenho_st",
    "soma_regras_dinheiro",
    "textos_com_cpf_st",
]

OPERADOR_DE_TESTE: Final = Operador(identificador="teste@prefeitura.sp.gov.br")

# --- Estratégias: projeto/atividade e linhas de emenda ----------------------------------------

COD_PROJETOS_ATIVIDADE: Final = ("2001", "2002", "9234")
"""Códigos de PA sorteados nas linhas; todos atendem a ``^[0-9A-Za-z]{1,20}$`` do filtro."""

DESC_PROJETOS_ATIVIDADE: Final = ("Atividade A", "Atividade B", "Emenda Parlamentar")

cod_projeto_atividade_st: st.SearchStrategy[str | None] = st.sampled_from(
    [None, *COD_PROJETOS_ATIVIDADE]
)
"""``cod_projeto_atividade`` de uma linha: nulo ou um dos três PAs do conjunto."""

desc_projeto_atividade_st: st.SearchStrategy[str | None] = st.sampled_from(
    [None, *DESC_PROJETOS_ATIVIDADE]
)
"""``desc_projeto_atividade`` de uma linha, sorteada sem relação com o código do PA."""

_emenda_livre_st: st.SearchStrategy[bool] = st.booleans()


@st.composite
def linha_emenda_st(
    draw: st.DrawFn,
    *,
    emenda: st.SearchStrategy[bool] = _emenda_livre_st,
    cod_projeto_atividade: st.SearchStrategy[str | None] = cod_projeto_atividade_st,
    desc_projeto_atividade: st.SearchStrategy[str | None] = desc_projeto_atividade_st,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Linha bruta de ``vw_empenho_atual`` com ``is_emenda_parlamentar`` e PA controlados.

    ``linha`` (padrão: ``linha_empenho_st()``) gera os demais campos; as três estratégias daqui
    sobrescrevem ``is_emenda_parlamentar``, ``cod_projeto_atividade`` e
    ``desc_projeto_atividade`` da linha sorteada. Para fixar também ``cod_processo`` ou outro
    campo, passe ``linha=linha_empenho_st(cod_processo=...)`` ou use ``.map``.
    """
    base = draw(linha if linha is not None else linha_empenho_st())
    return {
        **base,
        "is_emenda_parlamentar": draw(emenda),
        "cod_projeto_atividade": draw(cod_projeto_atividade),
        "desc_projeto_atividade": draw(desc_projeto_atividade),
    }


# --- Estratégias: casos e catálogos -----------------------------------------------------------


@st.composite
def casos_emenda_st(
    draw: st.DrawFn,
    *,
    sem_processo: bool | None = None,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    max_linhas: int = 12,
) -> CasoCatalogo:
    """Linhas e catálogo com ao menos uma linha de emenda (``is_emenda_parlamentar`` verdadeiro).

    ``sem_processo`` controla ``linhas_sem_processo`` como em ``casos_catalogo_st``: ``None`` deixa
    por conta da linha sorteada, ``True`` garante ao menos uma linha sem processo (``000000000000``
    ou nulo) e ``False`` não deixa nenhuma. As linhas vêm de ``linha_emenda_st(linha=linha)``, com
    emenda verdadeira e falsa sorteadas. Só quando nenhuma linha saiu como emenda, uma linha de
    posição sorteada passa a ser, e o catálogo é refeito. O catálogo tem ao menos uma linha, então
    ``max_linhas`` é no mínimo 1.
    """
    if max_linhas < 1:
        raise ValueError("max_linhas deve ser pelo menos 1")
    caso = draw(
        casos_catalogo_st(
            sem_processo=sem_processo, linha=linha_emenda_st(linha=linha), max_linhas=max_linhas
        ).filter(lambda sorteado: len(sorteado.linhas) > 0)
    )
    posicao = draw(st.integers(0, len(caso.linhas) - 1))
    if any(item["is_emenda_parlamentar"] for item in caso.linhas):
        return caso
    linhas = list(caso.linhas)
    linhas[posicao] = {**linhas[posicao], "is_emenda_parlamentar": True}
    return CasoCatalogo(linhas=tuple(linhas), catalogo=catalogo_de(linhas))


def catalogos_emenda_st(
    *,
    sem_processo: bool | None = None,
    linha: st.SearchStrategy[dict[str, Any]] | None = None,
    max_linhas: int = 12,
) -> st.SearchStrategy[CatalogoProcessos]:
    """Só o catálogo de ``casos_emenda_st`` (mesmos argumentos)."""
    return casos_emenda_st(sem_processo=sem_processo, linha=linha, max_linhas=max_linhas).map(
        lambda caso: caso.catalogo
    )


# --- Soma de referência -----------------------------------------------------------------------


class SomaDinheiro(NamedTuple):
    """Somas em ``Decimal`` das Regras_Dinheiro de um conjunto de linhas.

    É uma tupla, então compara com ``(empenhado, liquidado, pago)`` e desempacota como ela.
    """

    empenhado: Decimal
    liquidado: Decimal
    pago: Decimal


def soma_regras_dinheiro(linhas: Iterable[LinhaEmpenho]) -> SomaDinheiro:
    """Soma ``empenhado_liquido_da_linha``, ``liquidado_da_linha`` e ``pago_da_linha`` das linhas.

    Referência dos testes para ``totais`` e para a soma das páginas. A soma é feita aqui, em
    ``Decimal``, sem passar por nenhuma função de ``services/dashboard_emendas.py``. Sem linhas,
    as três somas valem zero.
    """
    empenhado = liquidado = pago = Decimal(0)
    for linha in linhas:
        empenhado += empenhado_liquido_da_linha(linha)
        liquidado += liquidado_da_linha(linha)
        pago += pago_da_linha(linha)
    return SomaDinheiro(empenhado=empenhado, liquidado=liquidado, pago=pago)


# --- Cliente HTTP -----------------------------------------------------------------------------


class _ServicoLeituraNulo:
    """``ServicoLeitura`` vazio: os testes de emendas só usam ``/v1/dashboard``."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        return PaginaView(
            recurso=recurso, limite=consulta.limite, deslocamento=consulta.deslocamento
        )

    def descrever(self) -> list[DescricaoView]:
        return []

    def verificar_conexao(self) -> None:
        return None


@contextmanager
def cliente_de(servico: ServicoDashboard) -> Iterator[TestClient]:
    """``TestClient`` da aplicação, com ``servico`` como serviço do dashboard.

    O contexto usa ``Configuracao(_env_file=None)``, um ``ServicoLeitura`` nulo e o
    ``OPERADOR_DE_TESTE``. Ao sair, fecha o executor de ``ServicoDashboardPadrao``. Quem usa isola
    as variáveis ``SMDHC_*`` do ambiente e proíbe conexão de rede, como a fixture ``_sem_rede`` de
    ``test_dashboard_fornecedores_rotas.py``.
    """
    contexto = ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=OPERADOR_DE_TESTE,
        servico_dashboard=servico,
    )
    try:
        with TestClient(create_app(contexto=contexto)) as cliente:
            yield cliente
    finally:
        if isinstance(servico, ServicoDashboardPadrao):
            servico._executor.shutdown(wait=True)
