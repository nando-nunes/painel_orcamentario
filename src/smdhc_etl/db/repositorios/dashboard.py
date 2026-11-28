"""``RepositorioDashboard``: consultas agregadas da Visão Executiva sobre ``api_smdhc``.

``RepositorioDashboard`` lê só três views, pelo pool de leitura: ``vw_dotacao_atual`` (dotação do
PAINEL, uma competência por ano), ``vw_despesa_sof`` (totais da API-SOF por órgão e mês) e
``vw_catalogo_orgao_unidade`` (nome do órgão, que ``vw_despesa_sof`` não tem).

``RepositorioProcessos`` (tela Processo SEI) lê ``vw_empenho_atual``, ``vw_reserva_atual``,
``vw_contrato_atual``, ``vw_liquidacao`` e ``vw_compromisso_pagar_atual``, uma view por consulta.

``RepositorioFornecedores`` (tela Fornecedores) lê só ``vw_contrato_atual``, filtrada por
``cnpjs_credores``, sem junção com outra view.

Não importa ``db.schema_dw`` (contrato "caminho de leitura sem schema_dw" do import-linter): as
tabelas vêm de ``db.schema_api``. As somas ficam no banco (``SUM`` sobre ``NUMERIC``, exato), e os
valores voltam como ``Decimal``. A regra de negócio (fonte do ano, classificação Atividades,
Folha e Emendas, sobreposição de linhas) fica em ``services.dashboard``.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Final, Protocol

from sqlalchemy import and_, any_, desc, func, literal, select
from sqlalchemy.sql import ColumnElement, Select

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.schema_api import (
    VW_CATALOGO_ORGAO_UNIDADE,
    VW_COMPROMISSO_PAGAR_ATUAL,
    VW_CONTRATO_ATUAL,
    VW_DESPESA_SOF,
    VW_DOTACAO_ATUAL,
    VW_EMPENHO_ATUAL,
    VW_LIQUIDACAO,
    VW_RESERVA_ATUAL,
)
from smdhc_etl.db.sql import compilar

__all__ = [
    "COLUNAS_CATALOGO_EMPENHO",
    "COLUNAS_CHAVE_DESPESA_SOF",
    "COLUNAS_VALOR_ARVORE",
    "COLUNAS_VALOR_DESPESA_SOF",
    "COLUNAS_VALOR_DOTACAO",
    "LIMITE_VALOR_CONTRATO_PLAUSIVEL",
    "RepositorioDashboard",
    "RepositorioDashboardPsycopg",
    "RepositorioFornecedores",
    "RepositorioFornecedoresPsycopg",
    "RepositorioProcessos",
    "RepositorioProcessosPsycopg",
    "consulta_arvore_dotacao",
    "consulta_competencias_dotacao",
    "consulta_compromissos_processo",
    "consulta_contratos_por_cnpj",
    "consulta_contratos_processo",
    "consulta_empenhos_catalogo",
    "consulta_linhas_despesa_sof",
    "consulta_liquidacoes_processo",
    "consulta_meses_despesa_sof",
    "consulta_orgaos_despesa_sof",
    "consulta_orgaos_dotacao",
    "consulta_projetos_atividades_dotacao",
    "consulta_reservas_processo",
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

COLUNAS_CATALOGO_EMPENHO: Final = (
    "ano_empenho",
    "cod_empenho",
    "data_emissao",
    "num_reserva",
    "cod_processo",
    "cod_origem_dado",
    "cod_orgao",
    "desc_orgao",
    "desc_unidade",
    "cod_projeto_atividade",
    "desc_projeto_atividade",
    "cod_elemento",
    "desc_elemento",
    "desc_politica",
    "is_emenda_parlamentar",
    "cnpj_credor",
    "credor_exibicao",
    "objeto",
    "val_total_empenhado",
    "val_anulado_empenho",
    "val_empenhado_liquido",
    "val_liquidado",
    "val_liquidado_restos",
    "val_pago_exercicio",
    "val_pago_restos",
)
"""As 25 colunas de ``vw_empenho_atual`` que o catálogo de processos guarda em memória.

Ficam de fora ``num_contrato``, ``val_a_liquidar`` e ``val_a_pagar``: nada da tela Processo SEI as
lê (o contrato do processo vem de ``vw_contrato_atual``; o saldo a pagar é calculado no serviço)."""

LIMITE_VALOR_CONTRATO_PLAUSIVEL: Final = Decimal("1E10")
"""Teto de plausibilidade do valor atual de um contrato (R$ 10 bi). Acima dele, o valor é tratado
como dado inválido da fonte e fica fora de ``soma_valor`` (conta em ``qtd_suspeitos``). Espelha
``LIMITE_VALOR_CONTRATO_PLAUSIVEL`` de ``services.dashboard_processos``, que a camada ``db`` não
pode importar."""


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


def consulta_empenhos_catalogo() -> Select[Any]:
    """Carga única do catálogo de processos: as 25 colunas de ``COLUNAS_CATALOGO_EMPENHO``, sem
    filtro, ordem nem limite (o serviço guarda o resultado inteiro em memória)."""
    em = VW_EMPENHO_ATUAL
    return select(*(em.c[coluna] for coluna in COLUNAS_CATALOGO_EMPENHO))


def consulta_reservas_processo(codigos: Sequence[str]) -> Select[Any]:
    """Reservas do processo. ``codigos`` traz as duas formas do número (dígitos e formatado)."""
    rs = VW_RESERVA_ATUAL
    return (
        select(
            rs.c.ano_reserva,
            rs.c.cod_reserva_sof,
            rs.c.data_efetivacao,
            rs.c.desc_projeto_atividade,
            rs.c.vl_reservado,
            rs.c.vl_cancelado_reserva,
            rs.c.vl_empenhado,
            rs.c.vl_saldo_reserva,
            rs.c.historico_reserva,
        )
        .where(rs.c.cod_processo.in_(list(codigos)))
        .order_by(desc(rs.c.ano_reserva), desc(rs.c.cod_reserva_sof))
    )


def _valor_atual_contrato() -> ColumnElement[Any]:
    """``principal + aditamentos + reajustes - anulação``, com nulo contado como zero."""
    ct = VW_CONTRATO_ATUAL
    return (
        func.coalesce(ct.c.valor_principal, 0)
        + func.coalesce(ct.c.valor_aditamentos, 0)
        + func.coalesce(ct.c.valor_reajustes, 0)
        - func.coalesce(ct.c.valor_anulacao, 0)
    )


def consulta_contratos_processo(codigos: Sequence[str], limite: int) -> Select[Any]:
    """Contratos do processo, uma linha por ``nk_contrato``, até ``limite`` linhas.

    As colunas de janela cobrem todos os contratos do processo, não só a página: ``total``,
    ``soma_valor`` (soma do valor atual dos contratos até ``LIMITE_VALOR_CONTRATO_PLAUSIVEL``) e
    ``qtd_suspeitos`` (contratos acima do teto).
    """
    ct = VW_CONTRATO_ATUAL
    valor_atual = _valor_atual_contrato()
    suspeito = valor_atual > LIMITE_VALOR_CONTRATO_PLAUSIVEL
    return (
        select(
            ct.c.nk_contrato,
            ct.c.numero_original_contrato,
            ct.c.ano_contrato,
            ct.c.desc_orgao,
            ct.c.objeto,
            ct.c.data_assinatura,
            ct.c.data_inicio_vigencia,
            ct.c.data_fim_vigencia,
            ct.c.valor_principal,
            ct.c.valor_aditamentos,
            ct.c.valor_reajustes,
            ct.c.valor_anulacao,
            func.count().over().label("total"),
            func.sum(valor_atual).filter(~suspeito).over().label("soma_valor"),
            func.count().filter(suspeito).over().label("qtd_suspeitos"),
        )
        .where(ct.c.cod_processo.in_(list(codigos)))
        .order_by(desc(ct.c.ano_contrato), ct.c.nk_contrato)
        .limit(limite)
    )


def consulta_liquidacoes_processo(
    codigos: Sequence[str], *, ano_empenho: int, limite: int
) -> Select[Any]:
    """Liquidações dos empenhos do processo em ``ano_empenho``, até ``limite`` linhas.

    ``total`` (janela) conta todas as liquidações do processo e ano. Não há soma: ``val_transacao``
    não tem o mesmo significado nas duas origens (ver design, D7).
    """
    lq = VW_LIQUIDACAO
    return (
        select(
            lq.c.ano_empenho,
            lq.c.cod_empenho,
            lq.c.cod_liquidacao,
            lq.c.data_movimento,
            lq.c.data_pagamento,
            lq.c.val_transacao,
            lq.c.val_estorno_movimento,
            lq.c.vl_liquido,
            lq.c.credor_exibicao,
            lq.c.cnpj_credor,
            lq.c.cod_origem_dado,
            func.count().over().label("total"),
        )
        .where(lq.c.cod_processo.in_(list(codigos)), lq.c.ano_empenho == ano_empenho)
        .order_by(desc(lq.c.data_movimento), desc(lq.c.cod_liquidacao))
        .limit(limite)
    )


def consulta_compromissos_processo(
    codigos: Sequence[str], *, ano_empenho: int, limite: int
) -> Select[Any]:
    """Compromissos a pagar do processo em ``ano_empenho``, até ``limite`` linhas.

    Filtra por ``processo_empenho`` (a view não tem ``cod_processo``). ``total`` e
    ``soma_val_em_aberto`` (janela) cobrem todos os compromissos do processo e ano.
    """
    cp = VW_COMPROMISSO_PAGAR_ATUAL
    return (
        select(
            cp.c.ano_empenho,
            cp.c.cod_empenho,
            cp.c.numero_documento,
            cp.c.numero_sei,
            cp.c.tipo_documento,
            cp.c.data_emissao,
            cp.c.data_vencimento,
            cp.c.val_documento,
            cp.c.val_cancelado,
            cp.c.val_pago,
            cp.c.val_em_aberto,
            cp.c.credor_exibicao,
            cp.c.cnpj_credor,
            func.count().over().label("total"),
            func.sum(cp.c.val_em_aberto).over().label("soma_val_em_aberto"),
        )
        .where(cp.c.processo_empenho.in_(list(codigos)), cp.c.ano_empenho == ano_empenho)
        .order_by(cp.c.data_vencimento.desc().nulls_last(), cp.c.nk_compromisso)
        .limit(limite)
    )


def consulta_contratos_por_cnpj(cnpj: str, *, limite: int) -> Select[Any]:
    """Contratos cujo ``cnpjs_credores`` contém ``cnpj``, até ``limite`` linhas.

    ``cnpjs_credores`` é o ``string_agg(..., '; ')`` da origem. ``cnpj = ANY(string_to_array(...))``
    compara o CNPJ inteiro com cada elemento do texto separado, em vez de um ``LIKE`` por
    substring: um CNPJ nunca casa por acidente com outro texto que o contenha. ``cnpj`` e
    ``limite`` entram como parâmetros, nunca no texto do SQL.

    ``cnpjs_credores`` só aparece no ``WHERE``; a coluna e ``credores_pessoa_juridica`` ficam fora
    do ``SELECT``, então não chegam a nenhuma linha devolvida. Lê só ``vw_contrato_atual``, sem
    junção. As colunas de janela cobrem todos os contratos do CNPJ, não só a página: ``total`` e
    ``qtd_suspeitos`` (contratos com valor atual acima de ``LIMITE_VALOR_CONTRATO_PLAUSIVEL``).
    """
    ct = VW_CONTRATO_ATUAL
    valor_atual = _valor_atual_contrato()
    suspeito = valor_atual > LIMITE_VALOR_CONTRATO_PLAUSIVEL
    return (
        select(
            ct.c.nk_contrato,
            ct.c.numero_original_contrato,
            ct.c.ano_contrato,
            ct.c.cod_processo,
            ct.c.desc_orgao,
            ct.c.objeto,
            ct.c.data_assinatura,
            ct.c.data_inicio_vigencia,
            ct.c.data_fim_vigencia,
            ct.c.valor_principal,
            ct.c.valor_aditamentos,
            ct.c.valor_reajustes,
            ct.c.valor_anulacao,
            func.count().over().label("total"),
            func.count().filter(suspeito).over().label("qtd_suspeitos"),
        )
        .where(literal(cnpj) == any_(func.string_to_array(ct.c.cnpjs_credores, "; ")))
        .order_by(ct.c.data_fim_vigencia.desc().nulls_last(), ct.c.nk_contrato)
        .limit(limite)
    )


def _ler_do_pool(pool: PoolConexoes, stmt: Select[Any]) -> list[dict[str, Any]]:
    """Executa um ``SELECT`` no pool de leitura e devolve uma lista de dicionários.

    Pega uma conexão, executa o SQL compilado por ``db.sql.compilar`` (valores sempre como
    parâmetro), faz ``rollback`` e devolve a conexão ao pool. As chaves vêm dos rótulos do
    ``SELECT``.
    """
    nomes = list(stmt.selected_columns.keys())
    sql_txt, params = compilar(stmt)
    conexao = pool.getconn()
    try:
        with conexao.cursor() as cur:
            cur.execute(sql_txt, params)
            linhas = cur.fetchall()
    finally:
        try:
            conexao.rollback()
        finally:
            pool.putconn(conexao)
    return [dict(zip(nomes, linha, strict=True)) for linha in linhas]


class RepositorioProcessos(Protocol):
    """Consultas somente leitura da tela Processo SEI (``/v1/dashboard/processos*``).

    Fica separado de ``RepositorioDashboard`` para que os fakes da etapa 5 continuem válidos.
    ``codigos`` traz as duas formas do número do processo (16 dígitos e ``NNNN.NNNN/NNNNNNN-N``).
    Cada método lê uma única view, sem join. Devolve uma lista de dicionários com as chaves dos
    rótulos do ``SELECT``.
    """

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        """Todas as linhas de ``vw_empenho_atual`` (colunas de ``COLUNAS_CATALOGO_EMPENHO``)."""
        ...

    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]:
        """Reservas do processo, de ``vw_reserva_atual``."""
        ...

    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]:
        """Contratos do processo, com ``total``, ``soma_valor`` e ``qtd_suspeitos`` de janela."""
        ...

    def liquidacoes_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        """Liquidações do processo no ano do empenho, com ``total`` de janela."""
        ...

    def compromissos_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        """Compromissos a pagar do processo no ano, com ``total`` e ``soma_val_em_aberto``."""
        ...


class RepositorioFornecedores(Protocol):
    """Consulta somente leitura da tela Fornecedores (``/v1/dashboard/fornecedores/{cnpj}``).

    Fica separado de ``RepositorioProcessos`` para não misturar processo e fornecedor no mesmo
    Protocol, e para os fakes dos outros repositórios continuarem válidos. Lê uma única view
    (``vw_contrato_atual``), sem junção com outra view ou tabela.
    """

    def contratos_do_cnpj(self, cnpj: str, *, limite: int) -> list[dict[str, Any]]:
        """Contratos em que ``cnpj`` consta em ``cnpjs_credores``, com ``total`` e
        ``qtd_suspeitos`` de janela."""
        ...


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
        return _ler_do_pool(self._pool, stmt)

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


class RepositorioProcessosPsycopg:
    """Implementação psycopg de ``RepositorioProcessos`` sobre o pool de **leitura**.

    Mesmo funcionamento de ``RepositorioDashboardPsycopg``: uma conexão por chamada, um ``SELECT``
    de SQLAlchemy Core compilado por ``db.sql.compilar``, ``rollback`` e devolução da conexão.
    Nunca abre transação de escrita.
    """

    def __init__(self, pool: PoolConexoes) -> None:
        """Guarda o pool de leitura, sem abrir o pool nem conectar."""
        self._pool = pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool={self._pool.name!r})"

    def _ler(self, stmt: Select[Any]) -> list[dict[str, Any]]:
        return _ler_do_pool(self._pool, stmt)

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        return self._ler(consulta_empenhos_catalogo())

    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]:
        return self._ler(consulta_reservas_processo(codigos))

    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]:
        return self._ler(consulta_contratos_processo(codigos, limite))

    def liquidacoes_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return self._ler(
            consulta_liquidacoes_processo(codigos, ano_empenho=ano_empenho, limite=limite)
        )

    def compromissos_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        return self._ler(
            consulta_compromissos_processo(codigos, ano_empenho=ano_empenho, limite=limite)
        )


class RepositorioFornecedoresPsycopg:
    """Implementação psycopg de ``RepositorioFornecedores`` sobre o pool de **leitura**.

    Mesmo funcionamento de ``RepositorioProcessosPsycopg``: uma conexão por chamada, um ``SELECT``
    de SQLAlchemy Core compilado por ``db.sql.compilar``, ``rollback`` e devolução da conexão.
    Nunca abre transação de escrita.
    """

    def __init__(self, pool: PoolConexoes) -> None:
        """Guarda o pool de leitura, sem abrir o pool nem conectar."""
        self._pool = pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool={self._pool.name!r})"

    def _ler(self, stmt: Select[Any]) -> list[dict[str, Any]]:
        return _ler_do_pool(self._pool, stmt)

    def contratos_do_cnpj(self, cnpj: str, *, limite: int) -> list[dict[str, Any]]:
        return self._ler(consulta_contratos_por_cnpj(cnpj, limite=limite))
