"""As 24 views de ``api_smdhc`` em SQLAlchemy Core e o registro ``EspecView``.

Este módulo é declarativo e só descreve o que as consultas de leitura precisam: o nome de cada
view, suas colunas, na ordem exata do DDL, e o tipo SQL de cada uma. O arquivo
``referencias/ddl/dw_smdhc_v5.1.0.sql`` é a fonte única do esquema. O módulo não lê o DDL em
tempo de execução, não importa nada de ``tests/`` e não depende de ``schema_dw``, para que o
caminho de leitura (``db.repositorios.leitura`` e ``services.leitura``) fique sem o esquema de
escrita.

Tipos
-----
Cada coluna herda o tipo da coluna de origem no DDL: ``BIGINT`` vira ``BigInteger``, ``INT``
vira ``Integer``, ``SMALLINT`` vira ``SmallInteger``, ``NUMERIC(p, s)`` e o domínio
``valor_monetario`` viram ``Numeric(p, s)`` (``Numeric(18, 2)`` para valores monetários),
``DATE`` vira ``Date``, ``TIMESTAMPTZ`` vira ``DateTime(timezone=True)`` (só ``extraido_em`` de
``vw_compromisso_pagar_atual``), ``TEXT`` vira ``Text``, ``BOOLEAN`` vira ``Boolean`` e
``VARCHAR(n)`` e ``CHAR(n)`` viram ``String`` sem comprimento (as views só são lidas, nunca
criadas por este módulo). Nenhuma view expõe colunas ``JSONB`` ou ``UUID``.

Colunas de tipo inferido
------------------------
O PostgreSQL não grava o tipo das colunas de uma view no DDL. As colunas abaixo vêm de
expressões, e o tipo é o mais provável segundo as colunas de origem:

* ``vw_execucao_orgao``: ``vl_orcado_inicial``, ``vl_orcado_atualizado``, ``vl_congelado_liquido``,
  ``vl_disponivel``, ``vl_reservado_liquido``, ``vl_empenhado_liquido``, ``vl_liquidado``,
  ``vl_pago_exercicio`` e ``vl_saldo_dotacao`` são ``SUM`` de ``valor_monetario``
  (``Numeric(18, 2)``).
* ``vw_execucao_anual``: ``vl_inicial``, ``vl_atualizado``, ``vl_congelado``, ``vl_descongelado``,
  ``vl_empenhado``, ``vl_liquidado``, ``vl_pago`` e ``vl_saldo`` são ``SUM`` de
  ``valor_monetario`` (``Numeric(18, 2)``).
* ``vw_contrato_atual``: ``cnpjs_credores`` e ``credores_pessoa_juridica`` são ``string_agg`` de
  ``VARCHAR`` (``Text``).
* ``vw_compromisso_pagar_atual``: ``val_em_aberto`` é ``CASE`` com subtração de
  ``valor_monetario`` (``Numeric(18, 2)``).
* ``vw_cartao_despesa`` e ``vw_movimento_cartao``: ``nome_unidade_faturamento`` (e ``cod_orgao``
  em ``vw_movimento_cartao``) são ``COALESCE`` de ``VARCHAR`` de comprimentos diferentes
  (``String``).
* ``vw_catalogo_programatico``: ``tipo_classificador`` e ``tipo_pa`` são ``VARCHAR(30)``
  declarados por ``CAST``, e ``codigo`` une ``cod_funcao``, ``cod_subfuncao``, ``cod_programa`` e
  ``cod_projeto_atividade`` com ``UNION ALL`` (``String``).
* ``vw_catalogo_credor``: ``nome_fantasia_publico`` é ``CASE`` sobre ``txt_nome_fantasia``
  (``String``).
* ``vw_reconciliacao_painel_api_sof``: ``ano_referencia`` e ``mes_referencia`` (``COALESCE`` entre
  as duas CTEs, ``Integer`` e ``SmallInteger``), ``chave_comum_sof`` (``String``), todas as
  colunas ``painel_*``, ``sof_*`` e ``dif_*`` (``SUM`` ou diferença de ``valor_monetario``,
  ``Numeric(18, 2)``) e ``status_reconciliacao`` (``CASE`` com literais, ``Text``).

Nas demais views, as expressões têm tipo explícito no DDL ou herdam o tipo de uma única coluna:
``cnpj_credor`` é ``VARCHAR(14)`` e ``credor_exibicao`` é ``VARCHAR(255)`` (retorno das funções
``exibir_*``), ``is_emenda_parlamentar`` é ``Boolean``, ``ano_referencia`` e ``mes_numero`` de
``vw_contrato_mensal`` são ``INT`` (``EXTRACT(...)::INT``) e ``vw_empenho_atual`` repete as
colunas de ``vw_empenho_mensal`` (``SELECT m.*``).

Colunas filtráveis
------------------
``EspecView.colunas_filtraveis`` reúne todas as colunas cujo tipo **não** é ``Numeric``, na ordem
da view: inteiros (``Integer``, ``BigInteger`` e ``SmallInteger``, como ``ano_*``, ``mes_*``,
``sk_*`` e códigos inteiros), datas, timestamps, booleanos, strings e texto. Ficam de fora somente
as colunas ``Numeric``, que guardam valores monetários e decimais. Em SQLAlchemy ``Integer`` não é
subclasse de ``Numeric``; ``Float`` é. O filtro é de igualdade, e a coluna de valor decimal não
tem igualdade útil.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
)

from smdhc_etl.errors import ErroIntegridadeInterna

__all__ = ["METADATA", "SCHEMA_API", "VIEWS_API", "EspecView"]

SCHEMA_API: Final = "api_smdhc"
"""Nome do schema das views públicas."""

METADATA: Final = MetaData(schema=SCHEMA_API)
"""Metadados com as 24 views de ``api_smdhc`` (somente leitura, sem DDL)."""

_PREFIXO_VIEW: Final = "vw_"
_TIPOS_DECIMAIS: Final = (Numeric,)
"""Tipos excluídos dos filtros: ``Numeric`` e subclasses (``Float``); ``Integer`` não entra."""


@dataclass(frozen=True, slots=True)
class EspecView:
    """Especificação de uma view de ``api_smdhc`` exposta como ``GET /v1/<recurso>``.

    Atributos:
        nome: nome da view, como no banco (``vw_dotacao_atual``).
        recurso: nome do recurso HTTP, o nome da view sem o prefixo ``vw_`` (``dotacao_atual``).
        tabela_sa: ``Table`` do SQLAlchemy Core usada para montar o ``SELECT``.
        colunas: nomes das colunas, na ordem do DDL.
        colunas_filtraveis: colunas cujo tipo não é ``Numeric`` (inteiros, datas, booleanos,
            strings e texto), na ordem do DDL; aceitam filtro de igualdade.
        ordenacao_padrao: colunas que dão uma ordem estável e legível quando o cliente não pede
            ``ordenar_por``; todas existem em ``colunas``.
    """

    nome: str
    recurso: str
    tabela_sa: Table
    colunas: tuple[str, ...]
    colunas_filtraveis: tuple[str, ...]
    ordenacao_padrao: tuple[str, ...]


def _espec(tabela: Table, ordenacao_padrao: tuple[str, ...]) -> EspecView:
    """Monta a ``EspecView`` de uma ``Table``, derivando recurso, colunas e filtros.

    Levanta:
        ErroIntegridadeInterna: se o nome não começa com ``vw_`` ou se ``ordenacao_padrao`` cita
            coluna inexistente (erro de programação neste módulo).
    """
    if not tabela.name.startswith(_PREFIXO_VIEW):
        raise ErroIntegridadeInterna(f"view sem o prefixo {_PREFIXO_VIEW!r}: {tabela.name}")
    colunas = tuple(coluna.name for coluna in tabela.columns)
    ausentes = [nome for nome in ordenacao_padrao if nome not in colunas]
    if ausentes:
        raise ErroIntegridadeInterna(f"ordenacao_padrao de {tabela.name} cita {ausentes}")
    filtraveis = tuple(
        coluna.name for coluna in tabela.columns if not isinstance(coluna.type, _TIPOS_DECIMAIS)
    )
    return EspecView(
        nome=tabela.name,
        recurso=tabela.name.removeprefix(_PREFIXO_VIEW),
        tabela_sa=tabela,
        colunas=colunas,
        colunas_filtraveis=filtraveis,
        ordenacao_padrao=ordenacao_padrao,
    )


VW_DOTACAO_ATUAL: Final = Table(
    "vw_dotacao_atual",
    METADATA,
    Column("sk_fato_dotacao_sof", BigInteger),
    Column("cod_origem_dado", String),
    Column("ano_exercicio", Integer),
    Column("ano_execucao", Integer),
    Column("mes_referencia", SmallInteger),
    Column("data_competencia", Date),
    Column("data_inicial", Date),
    Column("data_final", Date),
    Column("data_extracao_fonte", Date),
    Column("nk_dotacao", String),
    Column("chave_comum_sof", String),
    Column("cod_dotacao_formatado", String),
    Column("dotacao_formatada_resumida", String),
    Column("dotacao_origem", String),
    Column("dotacao_resumida", String),
    Column("cod_idt_dota_sof", BigInteger),
    Column("dt_cria_dotacao", Date),
    Column("ind_actc_redc", String),
    Column("ind_cntr_cota_pesl", String),
    Column("ind_cota_pesl", String),
    Column("ind_dota_lqdd_pago", String),
    Column("ind_emnd_orcm", String),
    Column("ind_dvda_pubc", String),
    Column("ind_lanc_rcta", String),
    Column("cod_empresa", String),
    Column("nom_empresa", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cod_coordenacao", String),
    Column("desc_coordenacao", String),
    Column("cod_politica", String),
    Column("desc_politica", String),
    Column("cod_funcao", String),
    Column("desc_funcao", String),
    Column("cod_subfuncao", String),
    Column("desc_subfuncao", String),
    Column("cod_programa", String),
    Column("desc_programa", String),
    Column("cod_projeto_atividade", String),
    Column("desc_projeto_atividade", String),
    Column("cod_cta_desp_sof", String),
    Column("desc_natureza", String),
    Column("cod_categoria", String),
    Column("desc_categoria", String),
    Column("cod_grupo", String),
    Column("desc_grupo", String),
    Column("cod_modalidade", String),
    Column("desc_modalidade", String),
    Column("cod_elemento", String),
    Column("desc_elemento", String),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cod_exercicio_fonte", String),
    Column("cod_destinacao_recurso", String),
    Column("desc_destinacao_recurso", String),
    Column("cod_vinculacao_pmsp", String),
    Column("desc_vinculacao_pmsp", String),
    Column("cod_reduzido_fonte", String),
    Column("cod_tipo_credito_orcamentario", String),
    Column("desc_tipo_credito_orcamentario", String),
    Column("cod_orgao_origem", String),
    Column("desc_orgao_origem", String),
    Column("cod_unidade_origem", String),
    Column("desc_unidade_origem", String),
    Column("cod_funcao_origem", String),
    Column("desc_funcao_origem", String),
    Column("cod_subfuncao_origem", String),
    Column("desc_subfuncao_origem", String),
    Column("cod_programa_origem", String),
    Column("desc_programa_origem", String),
    Column("cod_projeto_atividade_origem", String),
    Column("desc_projeto_atividade_origem", String),
    Column("cod_cta_desp_sof_origem", String),
    Column("desc_natureza_origem", String),
    Column("cod_fonte_recurso_origem", String),
    Column("desc_fonte_recurso_origem", String),
    Column("cod_tipo_credito_orc_origem", String),
    Column("desc_tipo_credito_orc_origem", String),
    Column("cod_emenda", String),
    Column("desc_emenda", String),
    Column("tipo_emenda", String),
    Column("entidade_beneficiada", String),
    Column("nome_parlamentar", String),
    Column("is_emenda_parlamentar", Boolean),
    Column("desc_administracao", String),
    Column("pa", String),
    Column("papa", String),
    Column("proj_ativ_descricao", String),
    Column("vl_orcado_ano", Numeric(18, 2)),
    Column("vl_suplementado", Numeric(18, 2)),
    Column("vl_credito_especial", Numeric(18, 2)),
    Column("vl_credito_extraordinario", Numeric(18, 2)),
    Column("vl_reduzido", Numeric(18, 2)),
    Column("vl_suplementado_liquido", Numeric(18, 2)),
    Column("vl_suplementado_em_tramitacao", Numeric(18, 2)),
    Column("vl_reduzido_em_tramitacao", Numeric(18, 2)),
    Column("vl_orcado_atualizado", Numeric(18, 2)),
    Column("vl_congelado", Numeric(18, 2)),
    Column("vl_bloqueado_decreto", Numeric(18, 2)),
    Column("vl_descongelado", Numeric(18, 2)),
    Column("vl_congelado_liquido", Numeric(18, 2)),
    Column("vl_disponivel", Numeric(18, 2)),
    Column("vl_saldo_reserva_dotacao", Numeric(18, 2)),
    Column("vl_reservado_liquido", Numeric(18, 2)),
    Column("vl_saldo_reservado", Numeric(18, 2)),
    Column("vl_total_empenhado_bruto", Numeric(18, 2)),
    Column("vl_total_cancelado_empenho", Numeric(18, 2)),
    Column("vl_empenhado_liquido", Numeric(18, 2)),
    Column("vl_saldo_empenhado", Numeric(18, 2)),
    Column("vl_liquidado", Numeric(18, 2)),
    Column("vl_pago_exercicio", Numeric(18, 2)),
    Column("vl_saldo_dotacao", Numeric(18, 2)),
)

VW_EXECUCAO_ORGAO: Final = Table(
    "vw_execucao_orgao",
    METADATA,
    Column("ano_execucao", Integer),
    Column("mes_referencia", SmallInteger),
    Column("data_competencia", Date),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("vl_orcado_inicial", Numeric(18, 2)),
    Column("vl_orcado_atualizado", Numeric(18, 2)),
    Column("vl_congelado_liquido", Numeric(18, 2)),
    Column("vl_disponivel", Numeric(18, 2)),
    Column("vl_reservado_liquido", Numeric(18, 2)),
    Column("vl_empenhado_liquido", Numeric(18, 2)),
    Column("vl_liquidado", Numeric(18, 2)),
    Column("vl_pago_exercicio", Numeric(18, 2)),
    Column("vl_saldo_dotacao", Numeric(18, 2)),
)

VW_RESERVA_ATUAL: Final = Table(
    "vw_reserva_atual",
    METADATA,
    Column("sk_fato_reserva", BigInteger),
    Column("cod_origem_dado", String),
    Column("nk_reserva", String),
    Column("ano_reserva", Integer),
    Column("cod_reserva_sof", BigInteger),
    Column("data_efetivacao", Date),
    Column("ano_referencia", Integer),
    Column("mes_referencia", SmallInteger),
    Column("data_competencia", Date),
    Column("cod_processo", String),
    Column("processo_sof", BigInteger),
    Column("historico_reserva", Text),
    Column("dotacao_formatada", String),
    Column("dotacao_formatada_resumida", String),
    Column("dotacao_origem", String),
    Column("dotacao_resumida", String),
    Column("fonte_relatorio", String),
    Column("eixo_tematico", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cod_orgao_executor", String),
    Column("desc_orgao_executor", String),
    Column("cod_unidade_executora", String),
    Column("desc_unidade_executora", String),
    Column("cod_funcao", String),
    Column("desc_funcao", String),
    Column("cod_subfuncao", String),
    Column("desc_subfuncao", String),
    Column("cod_programa", String),
    Column("desc_programa", String),
    Column("cod_projeto_atividade", String),
    Column("desc_projeto_atividade", String),
    Column("cod_cta_desp_sof", String),
    Column("desc_natureza", String),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cod_vinculacao_pmsp", String),
    Column("cod_emenda", String),
    Column("desc_emenda", String),
    Column("nome_parlamentar", String),
    Column("is_emenda_parlamentar", Boolean),
    Column("cod_coordenacao", String),
    Column("desc_coordenacao", String),
    Column("cod_politica", String),
    Column("desc_politica", String),
    Column("vl_reservado", Numeric(18, 2)),
    Column("vl_transferido_reserva", Numeric(18, 2)),
    Column("vl_cancelado_reserva", Numeric(18, 2)),
    Column("vl_empenhado", Numeric(18, 2)),
    Column("vl_saldo_reserva", Numeric(18, 2)),
)

VW_DESPESA_SOF: Final = Table(
    "vw_despesa_sof",
    METADATA,
    Column("ano_dotacao", Integer),
    Column("mes_dotacao", SmallInteger),
    Column("data_competencia", Date),
    Column("chave_comum_sof", String),
    Column("cod_empresa", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("cod_unidade", String),
    Column("cod_funcao", String),
    Column("cod_subfuncao", String),
    Column("cod_programa", String),
    Column("cod_projeto_atividade", String),
    Column("cod_categoria", String),
    Column("cod_grupo", String),
    Column("cod_modalidade", String),
    Column("cod_elemento", String),
    Column("cod_fonte_recurso", String),
    Column("val_orcado_inicial", Numeric(18, 2)),
    Column("val_suplementado", Numeric(18, 2)),
    Column("val_reduzido", Numeric(18, 2)),
    Column("val_orcado_atualizado", Numeric(18, 2)),
    Column("val_congelado", Numeric(18, 2)),
    Column("val_descongelado", Numeric(18, 2)),
    Column("val_disponivel", Numeric(18, 2)),
    Column("val_reservado", Numeric(18, 2)),
    Column("val_cancelado_reserva", Numeric(18, 2)),
    Column("val_reservado_liquido", Numeric(18, 2)),
    Column("val_empenhado", Numeric(18, 2)),
    Column("val_anulado_empenho", Numeric(18, 2)),
    Column("val_empenhado_liquido", Numeric(18, 2)),
    Column("val_liquidado", Numeric(18, 2)),
    Column("val_pago_exercicio", Numeric(18, 2)),
    Column("val_pago_restos", Numeric(18, 2)),
)

VW_DESPESA_CREDOR: Final = Table(
    "vw_despesa_credor",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("mes_empenho", SmallInteger),
    Column("data_competencia", Date),
    Column("chave_comum_sof", String),
    Column("cod_empresa", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cod_funcao", String),
    Column("desc_funcao", String),
    Column("cod_subfuncao", String),
    Column("desc_subfuncao", String),
    Column("cod_programa", String),
    Column("desc_programa", String),
    Column("cod_projeto_atividade", String),
    Column("desc_projeto_atividade", String),
    Column("cod_categoria", String),
    Column("desc_categoria", String),
    Column("cod_grupo", String),
    Column("desc_grupo", String),
    Column("cod_modalidade", String),
    Column("desc_modalidade", String),
    Column("cod_elemento", String),
    Column("desc_elemento", String),
    Column("cod_subelemento", String),
    Column("desc_subelemento", String),
    Column("cod_item_despesa", String),
    Column("desc_item_despesa", String),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("val_total_empenhado", Numeric(18, 2)),
    Column("val_anulado_empenho", Numeric(18, 2)),
    Column("val_liquidado", Numeric(18, 2)),
    Column("val_liquidado_restos", Numeric(18, 2)),
    Column("val_empenhado_liquido", Numeric(18, 2)),
    Column("val_pago_exercicio", Numeric(18, 2)),
    Column("val_pago_restos", Numeric(18, 2)),
)

VW_EMPENHO_MENSAL: Final = Table(
    "vw_empenho_mensal",
    METADATA,
    Column("sk_fato_empenho", BigInteger),
    Column("cod_origem_dado", String),
    Column("nk_empenho", String),
    Column("ano_empenho", Integer),
    Column("cod_empenho", BigInteger),
    Column("cod_idt_empenho_sof", BigInteger),
    Column("cod_tipo_empenho_sof", String),
    Column("cod_tipo_documento", String),
    Column("cod_modalidade_licitacao_sof", Integer),
    Column("desc_modalidade_licitacao", String),
    Column("data_emissao", Date),
    Column("num_reserva", BigInteger),
    Column("ano_referencia", Integer),
    Column("mes_referencia", SmallInteger),
    Column("data_competencia", Date),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cod_orgao_executor", String),
    Column("sigla_orgao_executor", String),
    Column("desc_orgao_executor", String),
    Column("cod_unidade_executora", String),
    Column("desc_unidade_executora", String),
    Column("cod_funcao", String),
    Column("desc_funcao", String),
    Column("cod_subfuncao", String),
    Column("desc_subfuncao", String),
    Column("cod_programa", String),
    Column("desc_programa", String),
    Column("cod_projeto_atividade", String),
    Column("desc_projeto_atividade", String),
    Column("cod_cta_desp_sof", String),
    Column("desc_natureza", String),
    Column("cod_categoria", String),
    Column("desc_categoria", String),
    Column("cod_grupo", String),
    Column("desc_grupo", String),
    Column("cod_modalidade", String),
    Column("desc_modalidade", String),
    Column("cod_elemento", String),
    Column("desc_elemento", String),
    Column("cod_subelemento", String),
    Column("desc_subelemento", String),
    Column("cod_item_despesa", String),
    Column("desc_item_despesa", String),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cod_vinculacao_pmsp", String),
    Column("cod_fonte_recurso_exec", String),
    Column("desc_fonte_recurso_exec", String),
    Column("cod_emenda", String),
    Column("desc_emenda", String),
    Column("nome_parlamentar", String),
    Column("is_emenda_parlamentar", Boolean),
    Column("cod_coordenacao", String),
    Column("desc_coordenacao", String),
    Column("cod_politica", String),
    Column("desc_politica", String),
    Column("cod_dotacao_formatado", String),
    Column("dotacao_formatada_resumida", String),
    Column("dotacao_origem", String),
    Column("dotacao_resumida", String),
    Column("nk_dotacao_origem", String),
    Column("cod_processo", String),
    Column("processo_sof", BigInteger),
    Column("num_contrato", String),
    Column("ano_contrato", Integer),
    Column("objeto", Text),
    Column("situacao", String),
    Column("fonte_relatorio", String),
    Column("eixo_tematico", String),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("val_total_empenhado", Numeric(18, 2)),
    Column("val_anulado_empenho", Numeric(18, 2)),
    Column("val_empenhado_liquido", Numeric(18, 2)),
    Column("val_liquidado", Numeric(18, 2)),
    Column("val_liquidado_restos", Numeric(18, 2)),
    Column("val_pago_exercicio", Numeric(18, 2)),
    Column("val_pago_restos", Numeric(18, 2)),
    Column("val_a_liquidar", Numeric(18, 2)),
    Column("val_a_pagar", Numeric(18, 2)),
)

VW_EMPENHO_ATUAL: Final = Table(
    "vw_empenho_atual",
    METADATA,
    Column("sk_fato_empenho", BigInteger),
    Column("cod_origem_dado", String),
    Column("nk_empenho", String),
    Column("ano_empenho", Integer),
    Column("cod_empenho", BigInteger),
    Column("cod_idt_empenho_sof", BigInteger),
    Column("cod_tipo_empenho_sof", String),
    Column("cod_tipo_documento", String),
    Column("cod_modalidade_licitacao_sof", Integer),
    Column("desc_modalidade_licitacao", String),
    Column("data_emissao", Date),
    Column("num_reserva", BigInteger),
    Column("ano_referencia", Integer),
    Column("mes_referencia", SmallInteger),
    Column("data_competencia", Date),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cod_orgao_executor", String),
    Column("sigla_orgao_executor", String),
    Column("desc_orgao_executor", String),
    Column("cod_unidade_executora", String),
    Column("desc_unidade_executora", String),
    Column("cod_funcao", String),
    Column("desc_funcao", String),
    Column("cod_subfuncao", String),
    Column("desc_subfuncao", String),
    Column("cod_programa", String),
    Column("desc_programa", String),
    Column("cod_projeto_atividade", String),
    Column("desc_projeto_atividade", String),
    Column("cod_cta_desp_sof", String),
    Column("desc_natureza", String),
    Column("cod_categoria", String),
    Column("desc_categoria", String),
    Column("cod_grupo", String),
    Column("desc_grupo", String),
    Column("cod_modalidade", String),
    Column("desc_modalidade", String),
    Column("cod_elemento", String),
    Column("desc_elemento", String),
    Column("cod_subelemento", String),
    Column("desc_subelemento", String),
    Column("cod_item_despesa", String),
    Column("desc_item_despesa", String),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cod_vinculacao_pmsp", String),
    Column("cod_fonte_recurso_exec", String),
    Column("desc_fonte_recurso_exec", String),
    Column("cod_emenda", String),
    Column("desc_emenda", String),
    Column("nome_parlamentar", String),
    Column("is_emenda_parlamentar", Boolean),
    Column("cod_coordenacao", String),
    Column("desc_coordenacao", String),
    Column("cod_politica", String),
    Column("desc_politica", String),
    Column("cod_dotacao_formatado", String),
    Column("dotacao_formatada_resumida", String),
    Column("dotacao_origem", String),
    Column("dotacao_resumida", String),
    Column("nk_dotacao_origem", String),
    Column("cod_processo", String),
    Column("processo_sof", BigInteger),
    Column("num_contrato", String),
    Column("ano_contrato", Integer),
    Column("objeto", Text),
    Column("situacao", String),
    Column("fonte_relatorio", String),
    Column("eixo_tematico", String),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("val_total_empenhado", Numeric(18, 2)),
    Column("val_anulado_empenho", Numeric(18, 2)),
    Column("val_empenhado_liquido", Numeric(18, 2)),
    Column("val_liquidado", Numeric(18, 2)),
    Column("val_liquidado_restos", Numeric(18, 2)),
    Column("val_pago_exercicio", Numeric(18, 2)),
    Column("val_pago_restos", Numeric(18, 2)),
    Column("val_a_liquidar", Numeric(18, 2)),
    Column("val_a_pagar", Numeric(18, 2)),
)

VW_CONTRATO_ATUAL: Final = Table(
    "vw_contrato_atual",
    METADATA,
    Column("sk_contrato", BigInteger),
    Column("nk_contrato", String),
    Column("ano_contrato", Integer),
    Column("cod_empresa", String),
    Column("nom_empresa", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_contrato_sof", BigInteger),
    Column("numero_original_contrato", String),
    Column("cod_processo", String),
    Column("processo_sof", BigInteger),
    Column("objeto", Text),
    Column("produto", String),
    Column("status", String),
    Column("data_assinatura", Date),
    Column("data_publicacao", Date),
    Column("data_inicio_vigencia", Date),
    Column("data_fim_vigencia", Date),
    Column("cod_modalidade_licitacao", String),
    Column("desc_modalidade_licitacao", String),
    Column("cod_tipo_contrato", String),
    Column("desc_tipo_contrato", String),
    Column("desc_categoria_contrato", String),
    Column("desc_origem_contrato", String),
    Column("cod_origem_dado", String),
    Column("ordinal_registro", Integer),
    Column("cod_evento_sof", BigInteger),
    Column("data_referencia", Date),
    Column("cnpjs_credores", Text),
    Column("credores_pessoa_juridica", Text),
    Column("valor_principal", Numeric(18, 2)),
    Column("valor_aditamentos", Numeric(18, 2)),
    Column("valor_reajustes", Numeric(18, 2)),
    Column("valor_anulacao", Numeric(18, 2)),
    Column("valor_total_empenhado", Numeric(18, 2)),
    Column("valor_anulado_empenho", Numeric(18, 2)),
    Column("valor_empenhado_liquido", Numeric(18, 2)),
    Column("valor_liquidado", Numeric(18, 2)),
    Column("valor_pago", Numeric(18, 2)),
    Column("valor_assinado", Numeric(18, 2)),
    Column("valor_anual_assinado", Numeric(18, 2)),
    Column("valor_anual_corrigido", Numeric(18, 2)),
    Column("valor_caf", Numeric(18, 2)),
    Column("valor_total", Numeric(18, 2)),
)

VW_CONTRATO_MENSAL: Final = Table(
    "vw_contrato_mensal",
    METADATA,
    Column("sk_contrato", BigInteger),
    Column("nk_contrato", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("numero_original_contrato", String),
    Column("cod_processo", String),
    Column("processo_sof", BigInteger),
    Column("objeto", Text),
    Column("cod_origem_dado", String),
    Column("mes_referencia", Date),
    Column("ano_referencia", Integer),
    Column("mes_numero", Integer),
    Column("valor_mes", Numeric(18, 2)),
)

VW_CONTRATO_EVENTO: Final = Table(
    "vw_contrato_evento",
    METADATA,
    Column("sk_evento", BigInteger),
    Column("sk_contrato", BigInteger),
    Column("nk_contrato", String),
    Column("ano_contrato", Integer),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_contrato_sof", BigInteger),
    Column("numero_original_contrato", String),
    Column("cod_processo", String),
    Column("cod_origem_dado", String),
    Column("nk_evento", String),
    Column("cod_evento_sof", BigInteger),
    Column("tipo_evento", String),
    Column("data_evento", Date),
    Column("tipo_aditamento", String),
    Column("descricao", Text),
    Column("percentual", Numeric(12, 6)),
    Column("valor", Numeric(18, 2)),
    Column("novo_valor_anual", Numeric(18, 2)),
    Column("novo_valor_assinado", Numeric(18, 2)),
    Column("reforma", Boolean),
    Column("observacao", Text),
)

VW_CONTRATO_INDICE_ANUAL: Final = Table(
    "vw_contrato_indice_anual",
    METADATA,
    Column("sk_contrato_indice", BigInteger),
    Column("sk_contrato", BigInteger),
    Column("nk_contrato", String),
    Column("ano_contrato", Integer),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_contrato_sof", BigInteger),
    Column("numero_original_contrato", String),
    Column("cod_processo", String),
    Column("cod_origem_dado", String),
    Column("ano_referencia", Integer),
    Column("indice_reajuste", Numeric(12, 8)),
    Column("valor_anual_base", Numeric(18, 2)),
    Column("valor_anual_reajustado", Numeric(18, 2)),
)

VW_COMPROMISSO_PAGAR_ATUAL: Final = Table(
    "vw_compromisso_pagar_atual",
    METADATA,
    Column("sk_compromisso", BigInteger),
    Column("nk_compromisso", String),
    Column("ano_empenho", Integer),
    Column("cod_empenho", BigInteger),
    Column("identificador_empenho", BigInteger),
    Column("ano_nlp", Integer),
    Column("nr_nlp", BigInteger),
    Column("processo_empenho", String),
    Column("numero_documento", String),
    Column("tipo_documento", String),
    Column("tipo_pagamento", String),
    Column("data_emissao", Date),
    Column("data_vencimento", Date),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("val_documento", Numeric(18, 2)),
    Column("val_cancelado", Numeric(18, 2)),
    Column("val_pago", Numeric(18, 2)),
    Column("val_em_aberto", Numeric(18, 2)),
    Column("extraido_em", DateTime(timezone=True)),
)

VW_EXECUCAO_ANUAL: Final = Table(
    "vw_execucao_anual",
    METADATA,
    Column("ano_referencia", Integer),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("coordenacao_nome", String),
    Column("politica_nome", String),
    Column("programa_nome", String),
    Column("pa", String),
    Column("pa_nome", String),
    Column("detalhe", Text),
    Column("rubrica_nome", String),
    Column("fonte_nome", String),
    Column("tipo_pa", String),
    Column("vinculacao_pmsp", String),
    Column("vl_inicial", Numeric(18, 2)),
    Column("vl_atualizado", Numeric(18, 2)),
    Column("vl_congelado", Numeric(18, 2)),
    Column("vl_descongelado", Numeric(18, 2)),
    Column("vl_empenhado", Numeric(18, 2)),
    Column("vl_liquidado", Numeric(18, 2)),
    Column("vl_pago", Numeric(18, 2)),
    Column("vl_saldo", Numeric(18, 2)),
)

VW_LIQUIDACAO: Final = Table(
    "vw_liquidacao",
    METADATA,
    Column("sk_liquidacao", BigInteger),
    Column("cod_origem_dado", String),
    Column("ano_empenho", Integer),
    Column("cod_empenho", BigInteger),
    Column("cod_processo", String),
    Column("cod_processo_ne", String),
    Column("processo_sof", BigInteger),
    Column("processo_sof_ne", BigInteger),
    Column("ano_liquidacao", Integer),
    Column("cod_liquidacao", BigInteger),
    Column("cod_idt_eph_mvto", BigInteger),
    Column("cod_nlp", BigInteger),
    Column("cod_nlp_canc", BigInteger),
    Column("situacao_nlp", String),
    Column("data_movimento", Date),
    Column("data_inicio_realizacao", Date),
    Column("data_fim_realizacao", Date),
    Column("data_previsao_pagamento", Date),
    Column("data_pagamento", Date),
    Column("orgao_unidade_origem", String),
    Column("orgao_unidade_executora", String),
    Column("cod_conta_despesa", String),
    Column("cod_subelemento_despesa", Integer),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("val_transacao", Numeric(18, 2)),
    Column("val_estorno_movimento", Numeric(18, 2)),
    Column("vl_inss", Numeric(18, 2)),
    Column("vl_irrf", Numeric(18, 2)),
    Column("vl_iss", Numeric(18, 2)),
    Column("vl_outros", Numeric(18, 2)),
    Column("vl_liquido", Numeric(18, 2)),
    Column("vl_liquido_canc", Numeric(18, 2)),
    Column("valor_bruto_canc", Numeric(18, 2)),
    Column("val_bruto_pagamento", Numeric(18, 2)),
    Column("val_desconto_pagamento", Numeric(18, 2)),
    Column("codigo_retencao_ir", Integer),
    Column("descricao_retencao_ir", String),
    Column("codigo_motivo_isencao_ir", Integer),
    Column("texto_motivo_isencao_ir", String),
)

VW_MOVIMENTO_RECEITA: Final = Table(
    "vw_movimento_receita",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("mes_ate_movimento", SmallInteger),
    Column("data_competencia", Date),
    Column("cod_empresa", String),
    Column("nom_empresa", String),
    Column("cod_receita", String),
    Column("desc_receita", String),
    Column("cod_movimento_receita", String),
    Column("desc_movimento_receita", String),
    Column("val_orcado_inicial", Numeric(18, 2)),
    Column("val_realizado", Numeric(18, 2)),
)

VW_CARTAO_DESPESA: Final = Table(
    "vw_cartao_despesa",
    METADATA,
    Column("sk_cartao_despesa", BigInteger),
    Column("nk_cartao", String),
    Column("num_cartao_mascarado", String),
    Column("ultimos_quatro_cartao", String),
    Column("cpf_portador_mascarado", String),
    Column("nome_portador", String),
    Column("cod_convenio", String),
    Column("nome_convenio", String),
    Column("cod_centro_custo", String),
    Column("nome_centro_custo", String),
    Column("cod_unidade_faturamento", String),
    Column("nome_unidade_faturamento", String),
    Column("cod_orgao", String),
    Column("nome_orgao", String),
    Column("cnpj_estabelecimento", String),
    Column("nome_estabelecimento", String),
)

VW_MOVIMENTO_CARTAO: Final = Table(
    "vw_movimento_cartao",
    METADATA,
    Column("sk_movimento_cartao", BigInteger),
    Column("nk_movimento", String),
    Column("data_transacao", Date),
    Column("tipo_transacao", String),
    Column("nome_portador", String),
    Column("cpf_portador_mascarado", String),
    Column("num_cartao_mascarado", String),
    Column("cod_convenio", String),
    Column("nome_convenio", String),
    Column("cod_centro_custo", String),
    Column("nome_centro_custo", String),
    Column("cod_unidade_faturamento", String),
    Column("nome_unidade_faturamento", String),
    Column("cod_orgao", String),
    Column("nome_orgao", String),
    Column("cnpj_estabelecimento", String),
    Column("nome_estabelecimento", String),
    Column("moeda", String),
    Column("valor_transacao", Numeric(18, 2)),
)

VW_CATALOGO_ORGAO_UNIDADE: Final = Table(
    "vw_catalogo_orgao_unidade",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("cod_empresa", String),
    Column("nom_empresa", String),
    Column("cod_orgao", String),
    Column("sigla_orgao", String),
    Column("desc_orgao", String),
    Column("cod_unidade", String),
    Column("desc_unidade", String),
)

VW_CATALOGO_PROGRAMATICO: Final = Table(
    "vw_catalogo_programatico",
    METADATA,
    Column("tipo_classificador", String),
    Column("ano_exercicio", Integer),
    Column("codigo", String),
    Column("descricao", String),
    Column("tipo_pa", String),
)

VW_CATALOGO_NATUREZA_DESPESA: Final = Table(
    "vw_catalogo_natureza_despesa",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("nk_natureza", String),
    Column("cod_cta_desp_sof", String),
    Column("desc_natureza", String),
    Column("cod_categoria", String),
    Column("desc_categoria", String),
    Column("cod_grupo", String),
    Column("desc_grupo", String),
    Column("cod_modalidade", String),
    Column("desc_modalidade", String),
    Column("cod_elemento", String),
    Column("desc_elemento", String),
    Column("cod_subelemento", String),
    Column("desc_subelemento", String),
    Column("cod_item_despesa", String),
    Column("desc_item_despesa", String),
)

VW_CATALOGO_FONTE_RECURSO: Final = Table(
    "vw_catalogo_fonte_recurso",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("cod_fonte_recurso", String),
    Column("desc_fonte_recurso", String),
    Column("cod_exercicio_fonte", String),
    Column("desc_exercicio_fonte", String),
    Column("cod_referencia", String),
    Column("cod_destinacao_recurso", String),
    Column("desc_destinacao_recurso", String),
    Column("cod_vinculacao_recurso", String),
    Column("cod_vinculacao_pmsp", String),
    Column("desc_vinculacao_pmsp", String),
    Column("cod_reduzido_fonte", String),
    Column("desc_reduzido_fonte", String),
)

VW_CATALOGO_CONTA_RECEITA: Final = Table(
    "vw_catalogo_conta_receita",
    METADATA,
    Column("ano_exercicio", Integer),
    Column("cod_receita", String),
    Column("desc_receita", String),
)

VW_CATALOGO_CREDOR: Final = Table(
    "vw_catalogo_credor",
    METADATA,
    Column("sk_credor", Integer),
    Column("cnpj_credor", String),
    Column("credor_exibicao", String),
    Column("nome_fantasia_publico", String),
    Column("txt_tipo_natureza", String),
    Column("versao", Integer),
    Column("versao_ativa", Boolean),
)

VW_RECONCILIACAO_PAINEL_API_SOF: Final = Table(
    "vw_reconciliacao_painel_api_sof",
    METADATA,
    Column("ano_referencia", Integer),
    Column("mes_referencia", SmallInteger),
    Column("chave_comum_sof", String),
    Column("painel_orcado_inicial", Numeric(18, 2)),
    Column("sof_orcado_inicial", Numeric(18, 2)),
    Column("dif_orcado_inicial", Numeric(18, 2)),
    Column("painel_suplementado", Numeric(18, 2)),
    Column("sof_suplementado", Numeric(18, 2)),
    Column("dif_suplementado", Numeric(18, 2)),
    Column("painel_reduzido", Numeric(18, 2)),
    Column("sof_reduzido", Numeric(18, 2)),
    Column("dif_reduzido", Numeric(18, 2)),
    Column("painel_orcado_atualizado", Numeric(18, 2)),
    Column("sof_orcado_atualizado", Numeric(18, 2)),
    Column("dif_orcado_atualizado", Numeric(18, 2)),
    Column("painel_congelado", Numeric(18, 2)),
    Column("sof_congelado", Numeric(18, 2)),
    Column("dif_congelado", Numeric(18, 2)),
    Column("painel_descongelado", Numeric(18, 2)),
    Column("sof_descongelado", Numeric(18, 2)),
    Column("dif_descongelado", Numeric(18, 2)),
    Column("painel_disponivel", Numeric(18, 2)),
    Column("sof_disponivel", Numeric(18, 2)),
    Column("dif_disponivel", Numeric(18, 2)),
    Column("painel_reservado_liquido", Numeric(18, 2)),
    Column("sof_reservado_liquido", Numeric(18, 2)),
    Column("dif_reservado_liquido", Numeric(18, 2)),
    Column("painel_empenhado_liquido", Numeric(18, 2)),
    Column("sof_empenhado_liquido", Numeric(18, 2)),
    Column("dif_empenhado_liquido", Numeric(18, 2)),
    Column("painel_liquidado", Numeric(18, 2)),
    Column("sof_liquidado", Numeric(18, 2)),
    Column("dif_liquidado", Numeric(18, 2)),
    Column("painel_pago_exercicio", Numeric(18, 2)),
    Column("sof_pago_exercicio", Numeric(18, 2)),
    Column("dif_pago_exercicio", Numeric(18, 2)),
    Column("status_reconciliacao", Text),
)

_ESPECS: Final = (
    _espec(
        VW_DOTACAO_ATUAL,
        (
            "ano_execucao",
            "mes_referencia",
            "cod_orgao",
            "cod_unidade",
            "cod_dotacao_formatado",
            "sk_fato_dotacao_sof",
        ),
    ),
    _espec(VW_EXECUCAO_ORGAO, ("ano_execucao", "mes_referencia", "sigla_orgao")),
    _espec(VW_RESERVA_ATUAL, ("ano_referencia", "mes_referencia", "nk_reserva", "sk_fato_reserva")),
    _espec(VW_DESPESA_SOF, ("ano_dotacao", "mes_dotacao", "chave_comum_sof")),
    _espec(VW_DESPESA_CREDOR, ("ano_exercicio", "mes_empenho", "chave_comum_sof", "cnpj_credor")),
    _espec(
        VW_EMPENHO_MENSAL, ("ano_referencia", "mes_referencia", "nk_empenho", "sk_fato_empenho")
    ),
    _espec(VW_EMPENHO_ATUAL, ("ano_referencia", "mes_referencia", "nk_empenho", "sk_fato_empenho")),
    _espec(
        VW_CONTRATO_ATUAL, ("ano_contrato", "nk_contrato", "cod_origem_dado", "ordinal_registro")
    ),
    _espec(VW_CONTRATO_MENSAL, ("nk_contrato", "mes_referencia", "cod_origem_dado")),
    _espec(VW_CONTRATO_EVENTO, ("nk_contrato", "data_evento", "nk_evento")),
    _espec(VW_CONTRATO_INDICE_ANUAL, ("nk_contrato", "ano_referencia", "cod_origem_dado")),
    _espec(VW_COMPROMISSO_PAGAR_ATUAL, ("ano_empenho", "cod_empenho", "nk_compromisso")),
    _espec(VW_EXECUCAO_ANUAL, ("ano_referencia", "sigla_orgao", "pa", "detalhe")),
    _espec(
        VW_LIQUIDACAO,
        ("ano_empenho", "cod_empenho", "ano_liquidacao", "cod_liquidacao", "sk_liquidacao"),
    ),
    _espec(
        VW_MOVIMENTO_RECEITA,
        ("ano_exercicio", "mes_ate_movimento", "cod_receita", "cod_movimento_receita"),
    ),
    _espec(VW_CARTAO_DESPESA, ("nk_cartao",)),
    _espec(VW_MOVIMENTO_CARTAO, ("data_transacao", "nk_movimento")),
    _espec(VW_CATALOGO_ORGAO_UNIDADE, ("ano_exercicio", "cod_orgao", "cod_unidade")),
    _espec(VW_CATALOGO_PROGRAMATICO, ("tipo_classificador", "ano_exercicio", "codigo")),
    _espec(VW_CATALOGO_NATUREZA_DESPESA, ("ano_exercicio", "nk_natureza")),
    _espec(
        VW_CATALOGO_FONTE_RECURSO, ("ano_exercicio", "cod_fonte_recurso", "cod_exercicio_fonte")
    ),
    _espec(VW_CATALOGO_CONTA_RECEITA, ("ano_exercicio", "cod_receita")),
    _espec(VW_CATALOGO_CREDOR, ("sk_credor",)),
    _espec(
        VW_RECONCILIACAO_PAINEL_API_SOF, ("ano_referencia", "mes_referencia", "chave_comum_sof")
    ),
)

VIEWS_API: Final[Mapping[str, EspecView]] = MappingProxyType({e.nome: e for e in _ESPECS})
"""As 24 views de ``api_smdhc`` por nome (``vw_...``), na ordem do DDL; somente leitura."""
