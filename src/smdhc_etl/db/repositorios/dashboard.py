"""``RepositorioDashboard``: consultas agregadas da Visão Executiva sobre ``api_smdhc``.

Lê só três views, pelo pool de leitura: ``vw_dotacao_atual`` (dotação do PAINEL, uma competência
por ano), ``vw_despesa_sof`` (totais da API-SOF por órgão e mês) e ``vw_catalogo_orgao_unidade``
(nome do órgão, que ``vw_despesa_sof`` não tem).

Não importa ``db.schema_dw`` (contrato "caminho de leitura sem schema_dw" do import-linter): as
tabelas vêm de ``db.schema_api``. As somas ficam no banco (``SUM`` sobre ``NUMERIC``, exato), e os
valores voltam como ``Decimal``. A regra de negócio (fonte do ano, classificação Atividades,
Folha e Emendas, sobreposição de linhas) fica em ``services.dashboard``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final, Protocol

from sqlalchemy import and_, func, select
from sqlalchemy.sql import Select

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.schema_api import (
    VW_CATALOGO_ORGAO_UNIDADE,
    VW_DESPESA_SOF,
    VW_DOTACAO_ATUAL,
)
from smdhc_etl.db.sql import compilar

__all__ = [
    "COLUNAS_CHAVE_DESPESA_SOF",
    "COLUNAS_VALOR_ARVORE",
    "COLUNAS_VALOR_DESPESA_SOF",
    "COLUNAS_VALOR_DOTACAO",
    "RepositorioDashboard",
    "RepositorioDashboardPsycopg",
    "consulta_arvore_dotacao",
    "consulta_competencias_dotacao",
    "consulta_linhas_despesa_sof",
    "consulta_meses_despesa_sof",
    "consulta_orgaos_despesa_sof",
    "consulta_orgaos_dotacao",
    "consulta_projetos_atividades_dotacao",
    "consulta_totais_dotacao",
]

COLUNAS_VALOR_DOTACAO: Final = (
    "vl_orcado_ano",
    "vl_congelado_liquido",
    "vl_disponivel",
    "vl_orcado_atualizado",
    "vl_empenhado_liquido",
    "vl_liquidado",
    "vl_pago_exercicio",
    "vl_saldo_dotacao",
)
"""Colunas de ``vw_dotacao_atual`` somadas para os oito cartões da fonte ``dotacao``."""

COLUNAS_VALOR_ARVORE: Final = (
    "vl_orcado_atualizado",
    "vl_empenhado_liquido",
    "vl_liquidado",
    "vl_pago_exercicio",
    "vl_saldo_dotacao",
)
"""Colunas de ``vw_dotacao_atual`` somadas em cada nó da árvore PA → natureza."""

COLUNAS_VALOR_DESPESA_SOF: Final = (
    "val_orcado_inicial",
    "val_orcado_atualizado",
    "val_disponivel",
    "val_empenhado_liquido",
    "val_liquidado",
    "val_pago_exercicio",
)
"""Colunas de ``vw_despesa_sof`` que têm o mesmo significado no PAINEL e na API-SOF."""

COLUNAS_CHAVE_DESPESA_SOF: Final = (
    "chave_comum_sof",
    "cod_empresa",
    "cod_unidade",
    "cod_funcao",
    "cod_subfuncao",
    "cod_programa",
    "cod_projeto_atividade",
    "cod_categoria",
    "cod_grupo",
    "cod_modalidade",
    "cod_elemento",
    "cod_fonte_recurso",
)
"""Colunas de classificação de ``vw_despesa_sof``. Hoje vêm todas nulas (uma linha por órgão e
mês); o serviço as usa para confirmar que linhas do mesmo órgão e mês não se sobrepõem."""


class RepositorioDashboard(Protocol):
    """Consultas somente leitura que alimentam ``/v1/dashboard/*``.

    Cada método devolve uma lista de dicionários com as chaves dos rótulos do ``SELECT``.
    Listas vazias em ``cod_orgao`` e ``cod_projeto_atividade`` significam "sem filtro".
    """

    def competencias_dotacao(self, ano_execucao: int | None = None) -> list[dict[str, Any]]:
        """``ano_execucao``, ``mes_referencia``, ``data_extracao_fonte`` e ``quantidade``."""
        ...

    def meses_despesa_sof(self, ano: int | None = None) -> list[dict[str, Any]]:
        """Pares ``ano`` e ``mes`` com linhas em ``vw_despesa_sof``."""
        ...

    def orgaos_dotacao(self) -> list[dict[str, Any]]:
        """``ano_execucao``, ``cod_orgao`` e ``desc_orgao`` de ``vw_dotacao_atual``."""
        ...

    def projetos_atividades_dotacao(self) -> list[dict[str, Any]]:
        """PAs de cada ano e órgão (código, descrição e ``cod_orgao``)."""
        ...

    def orgaos_despesa_sof(self) -> list[dict[str, Any]]:
        """``ano``, ``cod_orgao`` e ``desc_orgao`` (nome vindo do catálogo do mesmo exercício)."""
        ...

    def totais_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        """Somas de ``COLUNAS_VALOR_DOTACAO`` por órgão, emenda e ``cod_grupo``."""
        ...

    def arvore_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        """Somas de ``COLUNAS_VALOR_ARVORE`` por PA e natureza (``cod_cta_desp_sof``)."""
        ...

    def linhas_despesa_sof(
        self, *, ano: int, mes: int, cod_orgao: Sequence[str]
    ) -> list[dict[str, Any]]:
        """Linhas de ``vw_despesa_sof`` do mês, com a chave de classificação e o nome do órgão."""
        ...


def _nomes_orgao_por_exercicio() -> Any:
    """Subconsulta ``(ano_exercicio, cod_orgao, desc_orgao)``, uma linha por órgão e exercício.

    ``vw_catalogo_orgao_unidade`` tem uma linha por unidade; o nome do órgão se repete nelas.
    """
    cat = VW_CATALOGO_ORGAO_UNIDADE
    return (
        select(
            cat.c.ano_exercicio,
            cat.c.cod_orgao,
            func.max(cat.c.desc_orgao).label("desc_orgao"),
        )
        .group_by(cat.c.ano_exercicio, cat.c.cod_orgao)
        .subquery("nome_orgao")
    )


def _filtrar_dotacao(
    stmt: Select[Any],
    *,
    ano_execucao: int,
    mes_referencia: int,
    cod_orgao: Sequence[str],
    cod_projeto_atividade: Sequence[str],
) -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    stmt = stmt.where(dt.c.ano_execucao == ano_execucao, dt.c.mes_referencia == mes_referencia)
    if cod_orgao:
        stmt = stmt.where(dt.c.cod_orgao.in_(list(cod_orgao)))
    if cod_projeto_atividade:
        stmt = stmt.where(dt.c.cod_projeto_atividade.in_(list(cod_projeto_atividade)))
    return stmt


def consulta_competencias_dotacao(ano_execucao: int | None = None) -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    stmt = (
        select(
            dt.c.ano_execucao,
            dt.c.mes_referencia,
            func.max(dt.c.data_extracao_fonte).label("data_extracao_fonte"),
            func.count().label("quantidade"),
        )
        .where(dt.c.ano_execucao.is_not(None), dt.c.mes_referencia.is_not(None))
        .group_by(dt.c.ano_execucao, dt.c.mes_referencia)
        .order_by(dt.c.ano_execucao, dt.c.mes_referencia)
    )
    if ano_execucao is not None:
        stmt = stmt.where(dt.c.ano_execucao == ano_execucao)
    return stmt


def consulta_meses_despesa_sof(ano: int | None = None) -> Select[Any]:
    ds = VW_DESPESA_SOF
    stmt = (
        select(ds.c.ano_dotacao.label("ano"), ds.c.mes_dotacao.label("mes"))
        .where(ds.c.ano_dotacao.is_not(None), ds.c.mes_dotacao.is_not(None))
        .group_by(ds.c.ano_dotacao, ds.c.mes_dotacao)
        .order_by(ds.c.ano_dotacao, ds.c.mes_dotacao)
    )
    if ano is not None:
        stmt = stmt.where(ds.c.ano_dotacao == ano)
    return stmt


def consulta_orgaos_dotacao() -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    return (
        select(
            dt.c.ano_execucao,
            dt.c.cod_orgao,
            func.max(dt.c.desc_orgao).label("desc_orgao"),
        )
        .where(dt.c.ano_execucao.is_not(None), dt.c.cod_orgao.is_not(None))
        .group_by(dt.c.ano_execucao, dt.c.cod_orgao)
        .order_by(dt.c.ano_execucao, dt.c.cod_orgao)
    )


def consulta_projetos_atividades_dotacao() -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    return (
        select(
            dt.c.ano_execucao,
            dt.c.cod_projeto_atividade,
            func.max(dt.c.desc_projeto_atividade).label("desc_projeto_atividade"),
            dt.c.cod_orgao,
        )
        .where(dt.c.ano_execucao.is_not(None), dt.c.cod_projeto_atividade.is_not(None))
        .group_by(dt.c.ano_execucao, dt.c.cod_projeto_atividade, dt.c.cod_orgao)
        .order_by(dt.c.ano_execucao, dt.c.cod_projeto_atividade, dt.c.cod_orgao)
    )


def consulta_orgaos_despesa_sof() -> Select[Any]:
    ds = VW_DESPESA_SOF
    nomes = _nomes_orgao_por_exercicio()
    return (
        select(
            ds.c.ano_dotacao.label("ano"),
            ds.c.cod_orgao,
            func.max(nomes.c.desc_orgao).label("desc_orgao"),
        )
        .select_from(
            ds.outerjoin(
                nomes,
                and_(
                    nomes.c.ano_exercicio == ds.c.ano_dotacao,
                    nomes.c.cod_orgao == ds.c.cod_orgao,
                ),
            )
        )
        .where(ds.c.ano_dotacao.is_not(None), ds.c.cod_orgao.is_not(None))
        .group_by(ds.c.ano_dotacao, ds.c.cod_orgao)
        .order_by(ds.c.ano_dotacao, ds.c.cod_orgao)
    )


def consulta_totais_dotacao(
    *,
    ano_execucao: int,
    mes_referencia: int,
    cod_orgao: Sequence[str],
    cod_projeto_atividade: Sequence[str],
) -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    stmt = (
        select(
            dt.c.cod_orgao,
            func.max(dt.c.desc_orgao).label("desc_orgao"),
            dt.c.is_emenda_parlamentar,
            dt.c.cod_grupo,
            func.count().label("quantidade"),
            *(func.sum(dt.c[coluna]).label(coluna) for coluna in COLUNAS_VALOR_DOTACAO),
        )
        .group_by(dt.c.cod_orgao, dt.c.is_emenda_parlamentar, dt.c.cod_grupo)
        .order_by(dt.c.cod_orgao, dt.c.is_emenda_parlamentar, dt.c.cod_grupo)
    )
    return _filtrar_dotacao(
        stmt,
        ano_execucao=ano_execucao,
        mes_referencia=mes_referencia,
        cod_orgao=cod_orgao,
        cod_projeto_atividade=cod_projeto_atividade,
    )


def consulta_arvore_dotacao(
    *,
    ano_execucao: int,
    mes_referencia: int,
    cod_orgao: Sequence[str],
    cod_projeto_atividade: Sequence[str],
) -> Select[Any]:
    dt = VW_DOTACAO_ATUAL
    stmt = (
        select(
            dt.c.cod_projeto_atividade,
            func.max(dt.c.desc_projeto_atividade).label("desc_projeto_atividade"),
            dt.c.cod_cta_desp_sof,
            func.max(dt.c.desc_natureza).label("desc_natureza"),
            func.count().label("quantidade"),
            *(func.sum(dt.c[coluna]).label(coluna) for coluna in COLUNAS_VALOR_ARVORE),
        )
        .group_by(dt.c.cod_projeto_atividade, dt.c.cod_cta_desp_sof)
        .order_by(dt.c.cod_projeto_atividade, dt.c.cod_cta_desp_sof)
    )
    return _filtrar_dotacao(
        stmt,
        ano_execucao=ano_execucao,
        mes_referencia=mes_referencia,
        cod_orgao=cod_orgao,
        cod_projeto_atividade=cod_projeto_atividade,
    )


def consulta_linhas_despesa_sof(*, ano: int, mes: int, cod_orgao: Sequence[str]) -> Select[Any]:
    ds = VW_DESPESA_SOF
    nomes = _nomes_orgao_por_exercicio()
    stmt = (
        select(
            ds.c.ano_dotacao.label("ano"),
            ds.c.mes_dotacao.label("mes"),
            ds.c.cod_orgao,
            nomes.c.desc_orgao,
            *(ds.c[coluna] for coluna in COLUNAS_CHAVE_DESPESA_SOF),
            *(ds.c[coluna] for coluna in COLUNAS_VALOR_DESPESA_SOF),
        )
        .select_from(
            ds.outerjoin(
                nomes,
                and_(
                    nomes.c.ano_exercicio == ds.c.ano_dotacao,
                    nomes.c.cod_orgao == ds.c.cod_orgao,
                ),
            )
        )
        .where(ds.c.ano_dotacao == ano, ds.c.mes_dotacao == mes)
        .order_by(ds.c.cod_orgao, *(ds.c[coluna] for coluna in COLUNAS_CHAVE_DESPESA_SOF))
    )
    if cod_orgao:
        stmt = stmt.where(ds.c.cod_orgao.in_(list(cod_orgao)))
    return stmt


class RepositorioDashboardPsycopg:
    """Implementação psycopg de ``RepositorioDashboard`` sobre o pool de **leitura**.

    Igual a ``RepositorioLeituraPsycopg``: pega uma conexão por chamada, executa um ``SELECT``
    montado com SQLAlchemy Core e compilado por ``db.sql.compilar`` (valores sempre como
    parâmetro), faz ``rollback`` e devolve a conexão. Nunca abre transação de escrita.
    """

    def __init__(self, pool: PoolConexoes) -> None:
        """Guarda o pool de leitura, sem abrir o pool nem conectar."""
        self._pool = pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool={self._pool.name!r})"

    def _ler(self, stmt: Select[Any]) -> list[dict[str, Any]]:
        nomes = list(stmt.selected_columns.keys())
        sql_txt, params = compilar(stmt)
        conexao = self._pool.getconn()
        try:
            with conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linhas = cur.fetchall()
        finally:
            try:
                conexao.rollback()
            finally:
                self._pool.putconn(conexao)
        return [dict(zip(nomes, linha, strict=True)) for linha in linhas]

    def competencias_dotacao(self, ano_execucao: int | None = None) -> list[dict[str, Any]]:
        return self._ler(consulta_competencias_dotacao(ano_execucao))

    def meses_despesa_sof(self, ano: int | None = None) -> list[dict[str, Any]]:
        return self._ler(consulta_meses_despesa_sof(ano))

    def orgaos_dotacao(self) -> list[dict[str, Any]]:
        return self._ler(consulta_orgaos_dotacao())

    def projetos_atividades_dotacao(self) -> list[dict[str, Any]]:
        return self._ler(consulta_projetos_atividades_dotacao())

    def orgaos_despesa_sof(self) -> list[dict[str, Any]]:
        return self._ler(consulta_orgaos_despesa_sof())

    def totais_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        return self._ler(
            consulta_totais_dotacao(
                ano_execucao=ano_execucao,
                mes_referencia=mes_referencia,
                cod_orgao=cod_orgao,
                cod_projeto_atividade=cod_projeto_atividade,
            )
        )

    def arvore_dotacao(
        self,
        *,
        ano_execucao: int,
        mes_referencia: int,
        cod_orgao: Sequence[str],
        cod_projeto_atividade: Sequence[str],
    ) -> list[dict[str, Any]]:
        return self._ler(
            consulta_arvore_dotacao(
                ano_execucao=ano_execucao,
                mes_referencia=mes_referencia,
                cod_orgao=cod_orgao,
                cod_projeto_atividade=cod_projeto_atividade,
            )
        )

    def linhas_despesa_sof(
        self, *, ano: int, mes: int, cod_orgao: Sequence[str]
    ) -> list[dict[str, Any]]:
        return self._ler(consulta_linhas_despesa_sof(ano=ano, mes=mes, cod_orgao=cod_orgao))
