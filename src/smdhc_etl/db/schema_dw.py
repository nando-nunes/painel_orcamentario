"""As 57 tabelas de ``dw_smdhc``, mais ``vw_qualidade_carga``, em SQLAlchemy Core.

Só monta SQL de escrita e fica fora do caminho de leitura.

O arquivo ``referencias/ddl/dw_smdhc_v5.1.0.sql`` é a fonte única do esquema. Este módulo o
espelha à mão e descreve só o que as consultas precisam: nome, tipo, ``nullable``, chave primária,
``Identity`` e ``Computed``. CHECKs, índices, triggers, DEFAULTs e chaves estrangeiras ficam no
DDL e não são repetidos aqui. Os domínios do DDL viram o tipo base: ``hash_sha512`` é
``String(128)`` e ``valor_monetario`` é ``Numeric(18, 2)``.

Exposição:

- ``METADATA``: ``MetaData(schema="dw_smdhc")`` com **exatamente as 57 tabelas**.
- Uma constante por tabela, com o nome do DDL em maiúsculas (``F_LIQUIDACAO``, ``D_EMPRESA``).
- ``TABELAS``: mapeamento somente leitura do nome da tabela (sem o schema) para o ``Table``.
- ``VIEW_QUALIDADE_CARGA``: a view ``dw_smdhc.vw_qualidade_carga`` (somente leitura), declarada
  num ``MetaData`` à parte (``METADATA_VIEWS``) para não entrar nas 57 tabelas nem em
  ``METADATA.create_all``. Suas colunas de contagem são ``BigInteger`` (resultado de ``COUNT``).
- ``valor_sk_ausente``: valor a gravar numa chave ``sk_*`` sem membro de dimensão.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    Column,
    Computed,
    Date,
    DateTime,
    Identity,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO
from smdhc_etl.errors import ErroIntegridadeInterna

SCHEMA_DW = "dw_smdhc"
"""Nome do schema das tabelas do data warehouse."""

METADATA = MetaData(schema=SCHEMA_DW)
"""Metadados das 57 tabelas de ``dw_smdhc`` (a view fica em ``METADATA_VIEWS``)."""

METADATA_VIEWS = MetaData(schema=SCHEMA_DW)
"""Metadados das views de ``dw_smdhc`` (hoje só ``vw_qualidade_carga``)."""


def _tabela(nome: str, *colunas: Column[Any]) -> Table:
    """Declara uma tabela de ``dw_smdhc`` em ``METADATA``."""
    return Table(nome, METADATA, *colunas)


# ---------------------------------------------------------------------------
# Controle, configuração e auditoria da carga
# ---------------------------------------------------------------------------
D_ORIGEM_DADO = _tabela(
    "d_origem_dado",
    Column("cod_origem_dado", String(20), primary_key=True),
    Column("desc_origem_dado", String(120), nullable=False),
    Column("ativo", Boolean, nullable=False),
)


CFG_ENDPOINT = _tabela(
    "cfg_endpoint",
    Column("cod_endpoint", String(60), primary_key=True),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("base_url", Text),
    Column("caminho", Text),
    Column("nome_lista_retorno", String(80)),
    Column("nome_lista_alternativo", String(80)),
    Column("parametros_obrigatorios", JSONB, nullable=False),
    Column("parametros_ao_menos_um", JSONB, nullable=False),
    Column("paginado", Boolean, nullable=False),
    Column("ativo", Boolean, nullable=False),
)


CONTROLE_CARGA = _tabela(
    "controle_carga",
    Column("id_carga", BigInteger, Identity(always=True), primary_key=True),
    Column("codigo_execucao", String(100), nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("iniciado_em", DateTime(timezone=True), nullable=False),
    Column("finalizado_em", DateTime(timezone=True)),
    Column("status", String(20), nullable=False),
    Column("tipo_carga", String(20), nullable=False),
    Column("janela_inicial", Date),
    Column("janela_final", Date),
    Column("parametros", JSONB, nullable=False),
    Column("qtd_requisicoes", BigInteger, nullable=False),
    Column("qtd_linhas_lidas", BigInteger, nullable=False),
    Column("qtd_linhas_inseridas", BigInteger, nullable=False),
    Column("qtd_linhas_atualizadas", BigInteger, nullable=False),
    Column("qtd_linhas_rejeitadas", BigInteger, nullable=False),
    Column("mensagem_erro", Text),
)


ETL_REQUISICAO = _tabela(
    "etl_requisicao",
    Column("id_requisicao", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("cod_endpoint", String(60), nullable=False),
    Column("metodo", String(8), nullable=False),
    Column("finalidade", String(20), nullable=False),
    Column("url_sem_credencial", Text),
    Column("parametros", JSONB, nullable=False),
    Column("hash_parametros", String(128), nullable=False),
    Column(
        "fingerprint_parametros",
        CHAR(128),
        Computed("dw_smdhc.gerar_fingerprint_jsonb(parametros)", persisted=True),
    ),
    Column("num_pagina", Integer, nullable=False),
    Column("ano_referencia", Integer),
    Column("mes_referencia", SmallInteger),
    Column("qtd_paginas", Integer),
    Column("http_status", SmallInteger),
    Column("status_sof", String(20), nullable=False),
    Column("mensagem_sof", Text),
    Column("qtd_registros", Integer),
    Column("iniciado_em", DateTime(timezone=True), nullable=False),
    Column("finalizado_em", DateTime(timezone=True)),
)


STG_RAW_JSON = _tabela(
    "stg_raw_json",
    Column("sk_staging", BigInteger, Identity(always=True), primary_key=True),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("hash_payload", String(128), nullable=False),
    Column(
        "fingerprint_payload",
        CHAR(128),
        Computed("dw_smdhc.gerar_fingerprint_jsonb(payload)", persisted=True),
    ),
    Column("ingerido_em", DateTime(timezone=True), nullable=False),
)


ERRO_REGISTRO_CARGA = _tabela(
    "erro_registro_carga",
    Column("id_erro", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger),
    Column("tabela_destino", String(120), nullable=False),
    Column("chave_registro", Text),
    Column("dados_rejeitados", JSONB, nullable=False),
    Column("motivo_erro", Text, nullable=False),
    Column("categoria_erro", String(40)),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("status_correcao", String(20), nullable=False),
    Column("corrigido_em", DateTime(timezone=True)),
    Column("id_carga_reprocessamento", BigInteger),
)


# ---------------------------------------------------------------------------
# Dimensões e tabelas-ponte
# ---------------------------------------------------------------------------
D_TEMPO = _tabela(
    "d_tempo",
    Column("data", Date, primary_key=True),
    Column(
        "sk_tempo",
        Integer,
        Computed(
            (
                "EXTRACT(YEAR FROM data)::INT * 10000 + EXTRACT(MONTH FROM "
                "data)::INT * 100 + EXTRACT(DAY FROM data)::INT"
            ),
            persisted=True,
        ),
    ),
    Column("ano", SmallInteger, Computed("EXTRACT(YEAR FROM data)::SMALLINT", persisted=True)),
    Column("mes", SmallInteger, Computed("EXTRACT(MONTH FROM data)::SMALLINT", persisted=True)),
    Column("dia", SmallInteger, Computed("EXTRACT(DAY FROM data)::SMALLINT", persisted=True)),
    Column(
        "nome_mes",
        String(20),
        Computed(
            (
                "CASE EXTRACT(MONTH FROM data)::INT WHEN 1 THEN 'Janeiro' "
                "WHEN 2 THEN 'Fevereiro' WHEN 3 THEN 'Marco' WHEN 4 THEN "
                "'Abril' WHEN 5 THEN 'Maio' WHEN 6 THEN 'Junho' WHEN 7 THEN "
                "'Julho' WHEN 8 THEN 'Agosto' WHEN 9 THEN 'Setembro' WHEN 10 "
                "THEN 'Outubro' WHEN 11 THEN 'Novembro' ELSE 'Dezembro' END"
            ),
            persisted=True,
        ),
    ),
    Column(
        "trimestre", SmallInteger, Computed("EXTRACT(QUARTER FROM data)::SMALLINT", persisted=True)
    ),
    Column(
        "semestre",
        SmallInteger,
        Computed(
            ("CASE WHEN EXTRACT(MONTH FROM data)::INT <= 6 THEN 1 ELSE 2 END"), persisted=True
        ),
    ),
)


D_EMPRESA = _tabela(
    "d_empresa",
    Column("sk_empresa", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_empresa", String(2), nullable=False),
    Column("nom_empresa", String(255)),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_ORGAO = _tabela(
    "d_orgao",
    Column("sk_orgao", Integer, Identity(always=False), primary_key=True),
    Column("sk_empresa", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_orgao", String(2), nullable=False),
    Column("sigla_orgao", String(30)),
    Column("desc_orgao", String(255)),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_UNIDADE = _tabela(
    "d_unidade",
    Column("sk_unidade", Integer, Identity(always=False), primary_key=True),
    Column("sk_orgao", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_unidade", String(2), nullable=False),
    Column("desc_unidade", String(255)),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_FUNCAO = _tabela(
    "d_funcao",
    Column("sk_funcao", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_funcao", String(2), nullable=False),
    Column("desc_funcao", String(255)),
    Column("cod_idt_funcao_sof", Integer),
)


D_SUBFUNCAO = _tabela(
    "d_subfuncao",
    Column("sk_subfuncao", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_subfuncao", String(3), nullable=False),
    Column("desc_subfuncao", String(255)),
    Column("cod_idt_subfuncao_sof", Integer),
)


D_PROGRAMA = _tabela(
    "d_programa",
    Column("sk_programa", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_programa", String(4), nullable=False),
    Column("desc_programa", String(255)),
    Column("cod_idt_programa_sof", Integer),
)


D_PROJETO_ATIVIDADE = _tabela(
    "d_projeto_atividade",
    Column("sk_projeto_atividade", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_projeto_atividade", String(4), nullable=False),
    Column("desc_projeto_atividade", String(500)),
    Column("tipo_pa", String(30)),
    Column("cod_idt_projeto_atividade_sof", Integer),
)


D_CATEGORIA_DESPESA = _tabela(
    "d_categoria_despesa",
    Column("sk_categoria_despesa", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_categoria", String(2), nullable=False),
    Column("desc_categoria", String(255)),
)


D_GRUPO_DESPESA = _tabela(
    "d_grupo_despesa",
    Column("sk_grupo_despesa", Integer, Identity(always=False), primary_key=True),
    Column("sk_categoria_despesa", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_grupo", String(2), nullable=False),
    Column("desc_grupo", String(255)),
)


D_MODALIDADE = _tabela(
    "d_modalidade",
    Column("sk_modalidade", Integer, Identity(always=False), primary_key=True),
    Column("sk_grupo_despesa", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_modalidade", String(2), nullable=False),
    Column("desc_modalidade", String(255)),
)


D_ELEMENTO = _tabela(
    "d_elemento",
    Column("sk_elemento", Integer, Identity(always=False), primary_key=True),
    Column("sk_modalidade", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_elemento", String(2), nullable=False),
    Column("desc_elemento", String(255)),
)


D_SUBELEMENTO = _tabela(
    "d_subelemento",
    Column("sk_subelemento", Integer, Identity(always=False), primary_key=True),
    Column("sk_elemento", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_subelemento", String(4), nullable=False),
    Column("desc_subelemento", String(255)),
    Column("cod_idt_subelemento_sof", Integer),
)


D_ITEM_DESPESA = _tabela(
    "d_item_despesa",
    Column("sk_item_despesa", Integer, Identity(always=False), primary_key=True),
    Column("sk_subelemento", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_item_despesa", String(20), nullable=False),
    Column("desc_item_despesa", String(255)),
    Column("cod_idt_item_despesa_sof", Integer),
)


D_NATUREZA_DESPESA = _tabela(
    "d_natureza_despesa",
    Column("sk_natureza_despesa", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("nk_natureza", String(180), nullable=False),
    Column("cod_cta_desp_sof", String(8)),
    Column("desc_natureza", String(500)),
    Column("cod_idt_cta_desp_sof", Integer),
    Column("ind_cta_sint_anlt", CHAR(1)),
    Column("cod_sub_elem_conta_desp", Integer),
    Column("sk_categoria_despesa", Integer, nullable=False),
    Column("sk_grupo_despesa", Integer, nullable=False),
    Column("sk_modalidade", Integer, nullable=False),
    Column("sk_elemento", Integer, nullable=False),
    Column("sk_subelemento", Integer, nullable=False),
    Column("sk_item_despesa", Integer),
)


D_FONTE_RECURSO = _tabela(
    "d_fonte_recurso",
    Column("sk_fonte_recurso", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_fonte_recurso", String(30), nullable=False),
    Column("desc_fonte_recurso", String(255)),
    Column("cod_idt_fonte_sof", Integer),
    Column("cod_exercicio_fonte", String(10)),
    Column("desc_exercicio_fonte", String(255)),
    Column("cod_referencia", String(10)),
    Column("cod_destinacao_recurso", String(10)),
    Column("desc_destinacao_recurso", String(255)),
    Column("cod_vinculacao_recurso", String(10)),
    Column("cod_vinculacao_pmsp", String(10)),
    Column("desc_vinculacao_pmsp", String(255)),
    Column("cod_reduzido_fonte", String(10)),
    Column("desc_reduzido_fonte", String(255)),
)


D_TIPO_CREDITO_ORCAMENTARIO = _tabela(
    "d_tipo_credito_orcamentario",
    Column("sk_tipo_credito_orc", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_tipo_credito_orcamentario", String(10), nullable=False),
    Column("desc_tipo_credito_orcamentario", String(255)),
)


D_EMENDA = _tabela(
    "d_emenda",
    Column("sk_emenda", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_emenda", String(40), nullable=False),
    Column("desc_emenda", String(500)),
    Column("nome_parlamentar", String(150)),
    Column("cod_vinculacao_pmsp", String(10)),
    Column("tipo_emenda", String(40)),
    Column("entidade_beneficiada", String(255)),
)


D_ADMINISTRACAO = _tabela(
    "d_administracao",
    Column("sk_administracao", Integer, Identity(always=False), primary_key=True),
    Column("cod_administracao", String(40), nullable=False),
    Column("desc_administracao", String(120), nullable=False),
)


D_CONTA_RECEITA = _tabela(
    "d_conta_receita",
    Column("sk_conta_receita", Integer, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("cod_receita", String(30), nullable=False),
    Column("desc_receita", String(255)),
)


D_CREDOR = _tabela(
    "d_credor",
    Column("sk_credor", Integer, Identity(always=False), primary_key=True),
    Column("num_cpf_cnpj", String(14), nullable=False),
    Column("cod_idt_credor_sof", BigInteger),
    Column("txt_razao_social", String(255)),
    Column("txt_nome_fantasia", String(255)),
    Column("txt_tipo_natureza", CHAR(1)),
    Column("versao", Integer, nullable=False),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("versao_ativa", Boolean, nullable=False),
    Column("hash_atributos", String(128)),
    Column("id_carga_inicio", BigInteger),
    Column("id_carga_fim", BigInteger),
)


D_COORDENACAO = _tabela(
    "d_coordenacao",
    Column("sk_coordenacao", Integer, Identity(always=False), primary_key=True),
    Column("cod_coordenacao", String(30), nullable=False),
    Column("desc_coordenacao", String(255), nullable=False),
    Column("ativo", Boolean, nullable=False),
)


D_POLITICA = _tabela(
    "d_politica",
    Column("sk_politica", Integer, Identity(always=False), primary_key=True),
    Column("cod_politica", String(60), nullable=False),
    Column("desc_politica", String(255), nullable=False),
    Column("ativo", Boolean, nullable=False),
)


D_TIPO_CONTRATO = _tabela(
    "d_tipo_contrato",
    Column("sk_tipo_contrato", Integer, Identity(always=False), primary_key=True),
    Column("cod_tipo_contrato", String(60), nullable=False),
    Column("desc_tipo_contrato", String(255), nullable=False),
)


D_CATEGORIA_CONTRATO = _tabela(
    "d_categoria_contrato",
    Column("sk_categoria_contrato", Integer, Identity(always=False), primary_key=True),
    Column("cod_categoria_contrato", String(80), nullable=False),
    Column("desc_categoria_contrato", String(255), nullable=False),
)


D_ORIGEM_CONTRATO = _tabela(
    "d_origem_contrato",
    Column("sk_origem_contrato", Integer, Identity(always=False), primary_key=True),
    Column("cod_origem_contrato", String(80), nullable=False),
    Column("desc_origem_contrato", String(255), nullable=False),
)


D_DOTACAO = _tabela(
    "d_dotacao",
    Column("sk_dotacao", BigInteger, Identity(always=False), primary_key=True),
    Column("ano_exercicio", Integer, nullable=False),
    Column("nk_dotacao", String(240), nullable=False),
    Column("chave_comum_sof", String(240)),
    Column("cod_dotacao_formatado", String(80)),
    Column("dotacao_formatada_resumida", String(80)),
    Column("dotacao_origem", String(80)),
    Column("dotacao_resumida", String(80)),
    Column("cod_idt_dota_sof", BigInteger),
    Column("cod_origem_principal", String(20), nullable=False),
    Column("sk_empresa", Integer, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("sk_unidade", Integer, nullable=False),
    Column("sk_funcao", Integer, nullable=False),
    Column("sk_subfuncao", Integer, nullable=False),
    Column("sk_programa", Integer, nullable=False),
    Column("sk_projeto_atividade", Integer, nullable=False),
    Column("sk_natureza_despesa", Integer, nullable=False),
    Column("sk_fonte_recurso", Integer, nullable=False),
    Column("sk_tipo_credito_orc", Integer, nullable=False),
    Column("sk_emenda", Integer, nullable=False),
    Column("sk_administracao", Integer, nullable=False),
    Column("sk_orgao_origem", Integer, nullable=False),
    Column("sk_unidade_origem", Integer, nullable=False),
    Column("sk_funcao_origem", Integer, nullable=False),
    Column("sk_subfuncao_origem", Integer, nullable=False),
    Column("sk_programa_origem", Integer, nullable=False),
    Column("sk_projeto_atividade_origem", Integer, nullable=False),
    Column("sk_natureza_despesa_origem", Integer, nullable=False),
    Column("sk_fonte_recurso_origem", Integer, nullable=False),
    Column("sk_tipo_credito_orc_origem", Integer, nullable=False),
    Column("pa", String(50)),
    Column("papa", String(50)),
    Column("proj_ativ_descricao", String(500)),
    Column("dt_cria_dotacao", Date),
    Column("ind_actc_redc", CHAR(1)),
    Column("ind_cntr_cota_pesl", CHAR(1)),
    Column("ind_cota_pesl", CHAR(1)),
    Column("ind_dota_lqdd_pago", CHAR(1)),
    Column("ind_emnd_orcm", CHAR(1)),
    Column("ind_dvda_pubc", CHAR(1)),
    Column("ind_lanc_rcta", CHAR(1)),
    Column("criado_na_origem_em", DateTime(timezone=True)),
    Column("versao", Integer, nullable=False),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("versao_ativa", Boolean, nullable=False),
    Column("hash_atributos", String(128)),
    Column("id_carga_inicio", BigInteger),
    Column("id_carga_fim", BigInteger),
)


B_DOTACAO_COORDENACAO = _tabela(
    "b_dotacao_coordenacao",
    Column("sk_dotacao_coordenacao", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("percentual_alocacao", Numeric(9, 6)),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("ativo", Boolean, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_carga_fim", BigInteger),
)


B_DOTACAO_POLITICA = _tabela(
    "b_dotacao_politica",
    Column("sk_dotacao_politica", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("sk_politica", Integer, nullable=False),
    Column("percentual_alocacao", Numeric(9, 6)),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("ativo", Boolean, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_carga_fim", BigInteger),
)


D_RESERVA = _tabela(
    "d_reserva",
    Column("sk_reserva", BigInteger, Identity(always=False), primary_key=True),
    Column("nk_reserva", String(120), nullable=False),
    Column("ano_reserva", Integer, nullable=False),
    Column("cod_reserva_sof", BigInteger, nullable=False),
    Column("data_efetivacao", Date),
    Column("cod_processo", String(80)),
    Column("processo_sof", BigInteger),
    Column("historico_reserva", Text),
    Column("dotacao_formatada", String(80)),
    Column("dotacao_formatada_resumida", String(80)),
    Column("dotacao_origem", String(80)),
    Column("dotacao_resumida", String(80)),
    Column("fonte_relatorio", String(60)),
    Column("eixo_tematico", String(150)),
    Column("criado_na_origem_em", DateTime(timezone=True)),
    Column("id_carga_primeira", BigInteger),
    Column("id_carga_ultima", BigInteger),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_EMPENHO = _tabela(
    "d_empenho",
    Column("sk_empenho", BigInteger, Identity(always=False), primary_key=True),
    Column("nk_empenho", String(120), nullable=False),
    Column("ano_empenho", Integer, nullable=False),
    Column("sk_empresa", Integer, nullable=False),
    Column("cod_empenho", BigInteger, nullable=False),
    Column("cod_idt_empenho_sof", BigInteger),
    Column("cod_tipo_empenho_sof", String(5)),
    Column("cod_tipo_documento", String(5)),
    Column("cod_idt_modalidade_licitacao", Integer),
    Column("cod_modalidade_licitacao_sof", Integer),
    Column("desc_modalidade_licitacao", String(120)),
    Column("data_emissao", Date),
    Column("num_reserva", BigInteger),
    Column("cod_processo", String(80)),
    Column("processo_sof", BigInteger),
    Column("num_contrato", String(80)),
    Column("ano_contrato", Integer),
    Column("objeto", Text),
    Column("situacao", String(80)),
    Column("acao", String(255)),
    Column("fonte_recurso_texto", String(255)),
    Column("cod_car", String(40)),
    Column("desc_car", String(255)),
    Column("fonte_relatorio", String(60)),
    Column("eixo_tematico", String(150)),
    Column("dotacao_formatada", String(80)),
    Column("dotacao_formatada_resumida", String(80)),
    Column("dotacao_origem", String(80)),
    Column("dotacao_resumida", String(80)),
    Column("criado_na_origem_em", DateTime(timezone=True)),
    Column("atualizado_na_origem_em", DateTime(timezone=True)),
    Column("id_carga_primeira", BigInteger),
    Column("id_carga_ultima", BigInteger),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_CONTRATO = _tabela(
    "d_contrato",
    Column("sk_contrato", BigInteger, Identity(always=False), primary_key=True),
    Column("nk_contrato", String(180), nullable=False),
    Column("id_externo", UUID),
    Column("cod_origem_principal", String(20), nullable=False),
    Column("ano_contrato", Integer, nullable=False),
    Column("sk_empresa", Integer, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("cod_contrato_sof", BigInteger),
    Column("numero_original_contrato", String(100)),
    Column("cod_processo", String(80)),
    Column("processo_sof", BigInteger),
    Column("objeto", Text),
    Column("produto", String(255)),
    Column("gestor", String(120)),
    Column("status", String(80)),
    Column("observacao", Text),
    Column("contrato_existe", Boolean),
    Column("data_assinatura", Date),
    Column("data_publicacao", Date),
    Column("data_inicio_vigencia", Date),
    Column("data_fim_vigencia", Date),
    Column("cod_modalidade_licitacao", String(20)),
    Column("desc_modalidade_licitacao", String(255)),
    Column("sk_tipo_contrato", Integer, nullable=False),
    Column("sk_categoria_contrato", Integer, nullable=False),
    Column("sk_origem_contrato", Integer, nullable=False),
    Column("criado_na_origem_em", DateTime(timezone=True)),
    Column("atualizado_na_origem_em", DateTime(timezone=True)),
    Column("id_carga_primeira", BigInteger),
    Column("id_carga_ultima", BigInteger),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_COMPROMISSO_PAGAR = _tabela(
    "d_compromisso_pagar",
    Column("sk_compromisso", BigInteger, Identity(always=False), primary_key=True),
    Column("nk_compromisso", String(240), nullable=False),
    Column("ano_empenho", Integer, nullable=False),
    Column("sk_empenho", BigInteger, nullable=False),
    Column("sk_empresa", Integer, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("sk_unidade", Integer, nullable=False),
    Column("sk_credor", Integer, nullable=False),
    Column("identificador_empenho", BigInteger),
    Column("numero_documento", String(80)),
    Column("processo_empenho", String(80)),
    Column("ano_nlp", Integer),
    Column("nr_nlp", BigInteger),
    Column("data_emissao", Date),
    Column("data_vencimento", Date),
    Column("tipo_documento", String(120)),
    Column("tipo_pagamento", String(120)),
    Column("id_carga_primeira", BigInteger),
    Column("id_carga_ultima", BigInteger),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


D_CARTAO_DESPESA = _tabela(
    "d_cartao_despesa",
    Column("sk_cartao_despesa", BigInteger, Identity(always=False), primary_key=True),
    Column("nk_cartao", String(180), nullable=False),
    Column("num_cartao_mascarado", String(40)),
    Column("ultimos_quatro_cartao", CHAR(4)),
    Column("cpf_portador_mascarado", String(20)),
    Column("hash_cpf_portador", String(128)),
    Column("nome_portador", String(255)),
    Column("cod_convenio", String(40)),
    Column("nome_convenio", String(255)),
    Column("cod_centro_custo", String(60)),
    Column("nome_centro_custo", String(255)),
    Column("cod_unidade_faturamento", String(40)),
    Column("nome_unidade_faturamento", String(255)),
    Column("num_unidade_faturamento", String(100)),
    Column("cod_orgao", String(20)),
    Column("nome_orgao", String(255)),
    Column("cnpj_estabelecimento", String(14)),
    Column("nome_estabelecimento", String(255)),
    Column("id_carga_primeira", BigInteger),
    Column("id_carga_ultima", BigInteger),
    Column("criado_em", DateTime(timezone=True), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


# ---------------------------------------------------------------------------
# Fatos
# ---------------------------------------------------------------------------
F_DOTACAO_SOF_SNAPSHOT = _tabela(
    "f_dotacao_sof_snapshot",
    Column("sk_fato_dotacao_sof", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("ano_execucao", Integer, nullable=False),
    Column("mes_referencia", SmallInteger, nullable=False),
    Column("data_competencia", Date, nullable=False),
    Column("data_inicial", Date, nullable=False),
    Column("data_final", Date, nullable=False),
    Column("data_extracao_fonte", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("sk_politica", Integer, nullable=False),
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


F_RESERVA_SNAPSHOT = _tabela(
    "f_reserva_snapshot",
    Column("sk_fato_reserva", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_reserva", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ano_referencia", Integer, nullable=False),
    Column("mes_referencia", SmallInteger, nullable=False),
    Column("data_competencia", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("sk_unidade", Integer, nullable=False),
    Column("sk_orgao_executor", Integer, nullable=False),
    Column("sk_unidade_executora", Integer, nullable=False),
    Column("sk_funcao", Integer, nullable=False),
    Column("sk_subfuncao", Integer, nullable=False),
    Column("sk_programa", Integer, nullable=False),
    Column("sk_projeto_atividade", Integer, nullable=False),
    Column("sk_natureza_despesa", Integer, nullable=False),
    Column("sk_fonte_recurso", Integer, nullable=False),
    Column("sk_emenda", Integer, nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("sk_politica", Integer, nullable=False),
    Column("vl_reservado", Numeric(18, 2)),
    Column("vl_transferido_reserva", Numeric(18, 2)),
    Column("vl_cancelado_reserva", Numeric(18, 2)),
    Column("vl_empenhado", Numeric(18, 2)),
    Column("vl_saldo_reserva", Numeric(18, 2)),
)


F_DESPESA_SOF_SNAPSHOT = _tabela(
    "f_despesa_sof_snapshot",
    Column("sk_fato_despesa_sof", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("ano_dotacao", Integer, nullable=False),
    Column("mes_dotacao", SmallInteger, nullable=False),
    Column("data_competencia", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_filtros", String(128), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("chave_comum_sof", String(240)),
    Column("sk_empresa", Integer),
    Column("sk_orgao", Integer),
    Column("sk_unidade", Integer),
    Column("sk_funcao", Integer),
    Column("sk_subfuncao", Integer),
    Column("sk_programa", Integer),
    Column("sk_projeto_atividade", Integer),
    Column("sk_categoria_despesa", Integer),
    Column("sk_grupo_despesa", Integer),
    Column("sk_modalidade", Integer),
    Column("sk_elemento", Integer),
    Column("sk_fonte_recurso", Integer),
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


F_DESPESA_CREDOR_SOF_SNAPSHOT = _tabela(
    "f_despesa_credor_sof_snapshot",
    Column("sk_fato_despesa_credor", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("mes_empenho", SmallInteger, nullable=False),
    Column("data_competencia", Date, nullable=False),
    Column("sk_credor", Integer, nullable=False),
    Column("hash_filtros", String(128), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("chave_comum_sof", String(240)),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("sk_empresa", Integer),
    Column("sk_orgao", Integer),
    Column("sk_unidade", Integer),
    Column("sk_funcao", Integer),
    Column("sk_subfuncao", Integer),
    Column("sk_programa", Integer),
    Column("sk_projeto_atividade", Integer),
    Column("sk_categoria_despesa", Integer),
    Column("sk_grupo_despesa", Integer),
    Column("sk_modalidade", Integer),
    Column("sk_elemento", Integer),
    Column("sk_subelemento", Integer),
    Column("sk_item_despesa", Integer),
    Column("sk_fonte_recurso", Integer),
    Column("val_total_empenhado", Numeric(18, 2)),
    Column("val_anulado_empenho", Numeric(18, 2)),
    Column("val_liquidado", Numeric(18, 2)),
    Column("val_liquidado_restos", Numeric(18, 2)),
    Column("val_empenhado_liquido", Numeric(18, 2)),
    Column("val_pago_exercicio", Numeric(18, 2)),
    Column("val_pago_restos", Numeric(18, 2)),
)


F_EMPENHO_SNAPSHOT_MENSAL = _tabela(
    "f_empenho_snapshot_mensal",
    Column("sk_fato_empenho", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_empenho", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ano_referencia", Integer, nullable=False),
    Column("mes_referencia", SmallInteger, nullable=False),
    Column("data_competencia", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("sk_credor", Integer, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("sk_unidade", Integer, nullable=False),
    Column("sk_orgao_executor", Integer, nullable=False),
    Column("sk_unidade_executora", Integer, nullable=False),
    Column("sk_funcao", Integer, nullable=False),
    Column("sk_subfuncao", Integer, nullable=False),
    Column("sk_programa", Integer, nullable=False),
    Column("sk_projeto_atividade", Integer, nullable=False),
    Column("sk_natureza_despesa", Integer, nullable=False),
    Column("sk_fonte_recurso", Integer, nullable=False),
    Column("sk_fonte_recurso_exec", Integer, nullable=False),
    Column("sk_emenda", Integer, nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("sk_politica", Integer, nullable=False),
    Column("nk_dotacao_origem", String(240)),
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


F_LIQUIDACAO = _tabela(
    "f_liquidacao",
    Column("sk_liquidacao", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_empenho", BigInteger, nullable=False),
    Column("sk_credor", Integer, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("cod_liquidacao", BigInteger, nullable=False),
    Column("cod_idt_eph_mvto", BigInteger),
    Column("cod_nlp", BigInteger),
    Column("cod_nlp_canc", BigInteger),
    Column("ano_empenho", Integer),
    Column("cod_empenho_origem", BigInteger),
    Column("ano_liquidacao", Integer, nullable=False),
    Column("data_movimento", Date),
    Column("data_inicio_realizacao", Date),
    Column("data_fim_realizacao", Date),
    Column("data_previsao_pagamento", Date),
    Column("data_pagamento", Date),
    Column("cod_processo_liquidacao", String(80)),
    Column("processo_sof", BigInteger),
    Column("cod_processo_ne", String(80)),
    Column("processo_sof_ne", BigInteger),
    Column("orgao_unidade_origem", String(20)),
    Column("orgao_unidade_executora", String(20)),
    Column("cod_receita_sof", Integer),
    Column("cod_conta_despesa", String(8)),
    Column("cod_subelemento_despesa", Integer),
    Column("txt_descricao_doc_liquidado", Text),
    Column("ind_b3", CHAR(1)),
    Column("ind_b2", CHAR(1)),
    Column("situacao_nlp", String(80)),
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
    Column("retencoes_json", JSONB),
    Column("codigo_retencao_ir", Integer),
    Column("descricao_retencao_ir", String(150)),
    Column("numero_lancamento_ir", BigInteger),
    Column("ano_lancamento_ir", Integer),
    Column("numero_guia_ir", BigInteger),
    Column("ano_guia_ir", Integer),
    Column("codigo_motivo_isencao_ir", Integer),
    Column("texto_motivo_isencao_ir", String(150)),
    Column("cod_idt_operador", String(30)),
    Column("atualizado_por", String(60)),
    Column("atualizado_na_origem_em", DateTime(timezone=True)),
    Column("hash_registro", String(128), nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
)


F_COMPROMISSO_PAGAR_SNAPSHOT = _tabela(
    "f_compromisso_pagar_snapshot",
    Column("sk_fato_compromisso", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_compromisso", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("val_documento", Numeric(18, 2)),
    Column("val_cancelado", Numeric(18, 2)),
    Column("val_pago", Numeric(18, 2)),
    Column("hash_registro", String(128), nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("payload_extra", JSONB),
)


F_CONTRATO_SNAPSHOT = _tabela(
    "f_contrato_snapshot",
    Column("sk_fato_contrato", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("cod_evento_sof", BigInteger),
    Column("data_referencia", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("prazo_meses", Integer),
    Column("dias_reajuste", Integer),
    Column("data_inicial_ultimo_reajuste", Date),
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


F_CONTRATO_MENSAL = _tabela(
    "f_contrato_mensal",
    Column("sk_contrato_mensal", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("mes_referencia", Date, nullable=False),
    Column("valor_mes", Numeric(18, 2)),
    Column("hash_registro", String(128), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


F_CONTRATO_EVENTO = _tabela(
    "f_contrato_evento",
    Column("sk_evento", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("nk_evento", String(200), nullable=False),
    Column("cod_evento_sof", BigInteger),
    Column("tipo_evento", String(40), nullable=False),
    Column("data_evento", Date),
    Column("tipo_aditamento", String(80)),
    Column("descricao", Text),
    Column("percentual", Numeric(12, 6)),
    Column("valor", Numeric(18, 2)),
    Column("novo_valor_anual", Numeric(18, 2)),
    Column("novo_valor_assinado", Numeric(18, 2)),
    Column("reforma", Boolean),
    Column("observacao", Text),
    Column("payload_extra", JSONB),
    Column("hash_registro", String(128), nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
)


F_CONTRATO_INDICE_ANUAL = _tabela(
    "f_contrato_indice_anual",
    Column("sk_contrato_indice", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ano_referencia", Integer, nullable=False),
    Column("indice_reajuste", Numeric(12, 8)),
    Column("valor_anual_base", Numeric(18, 2)),
    Column("valor_anual_reajustado", Numeric(18, 2)),
    Column("hash_registro", String(128), nullable=False),
    Column("atualizado_em", DateTime(timezone=True), nullable=False),
)


B_CONTRATO_CREDOR = _tabela(
    "b_contrato_credor",
    Column("sk_contrato_credor", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("sk_credor", Integer, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_carga_fim", BigInteger),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("ativo", Boolean, nullable=False),
)


B_CONTRATO_DOTACAO = _tabela(
    "b_contrato_dotacao",
    Column("sk_contrato_dotacao", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("sk_dotacao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_carga_fim", BigInteger),
    Column("percentual_alocacao", Numeric(9, 6)),
    Column("valor_alocado", Numeric(18, 2)),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("ativo", Boolean, nullable=False),
)


B_CONTRATO_COORDENACAO = _tabela(
    "b_contrato_coordenacao",
    Column("sk_contrato_coordenacao", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_contrato", BigInteger, nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_carga_fim", BigInteger),
    Column("valido_de", DateTime(timezone=True), nullable=False),
    Column("valido_ate", DateTime(timezone=True)),
    Column("ativo", Boolean, nullable=False),
)


F_MOVIMENTO_RECEITA_SNAPSHOT = _tabela(
    "f_movimento_receita_snapshot",
    Column("sk_movimento_receita", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("ordinal_registro", Integer, nullable=False),
    Column("ano_exercicio", Integer, nullable=False),
    Column("mes_ate_movimento", SmallInteger),
    Column("data_competencia", Date),
    Column("sk_empresa", Integer, nullable=False),
    Column("sk_conta_receita", Integer, nullable=False),
    Column("cod_movimento_receita", String(30), nullable=False),
    Column("desc_movimento_receita", String(255)),
    Column("val_orcado_inicial", Numeric(18, 2)),
    Column("val_realizado", Numeric(18, 2)),
    Column("hash_registro", String(128), nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
)


F_MOVIMENTO_CARTAO = _tabela(
    "f_movimento_cartao",
    Column("sk_movimento_cartao", BigInteger, Identity(always=True), primary_key=True),
    Column("sk_cartao_despesa", BigInteger, nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("nk_movimento", String(240), nullable=False),
    Column("data_transacao", Date, nullable=False),
    Column("tipo_transacao", String(40)),
    Column("nome_portador", String(255)),
    Column("cpf_portador_mascarado", String(20)),
    Column("hash_cpf_portador", String(128)),
    Column("num_cartao_mascarado", String(40)),
    Column("cod_convenio", String(40)),
    Column("nome_convenio", String(255)),
    Column("cod_centro_custo", String(60)),
    Column("nome_centro_custo", String(255)),
    Column("cod_unidade_faturamento", String(40)),
    Column("nome_unidade_faturamento", String(255)),
    Column("cnpj_estabelecimento", String(14)),
    Column("nome_estabelecimento", String(255)),
    Column("moeda", String(10)),
    Column("valor_transacao", Numeric(18, 2)),
    Column("hash_registro", String(128), nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
)


F_EXECUCAO_PAINEL_SNAPSHOT = _tabela(
    "f_execucao_painel_snapshot",
    Column("sk_execucao_painel", BigInteger, Identity(always=True), primary_key=True),
    Column("id_carga", BigInteger, nullable=False),
    Column("id_requisicao", BigInteger, nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("nk_linha", String(240), nullable=False),
    Column("ano_referencia", Integer, nullable=False),
    Column("data_referencia", Date, nullable=False),
    Column("extraido_em", DateTime(timezone=True), nullable=False),
    Column("hash_registro", String(128), nullable=False),
    Column("sk_orgao", Integer, nullable=False),
    Column("sk_coordenacao", Integer, nullable=False),
    Column("sk_politica", Integer, nullable=False),
    Column("sk_programa", Integer, nullable=False),
    Column("sk_projeto_atividade", Integer, nullable=False),
    Column("sk_natureza_despesa", Integer, nullable=False),
    Column("sk_fonte_recurso", Integer, nullable=False),
    Column("pa", String(40)),
    Column("pa_nome", String(255)),
    Column("detalhe", Text),
    Column("coordenacao_nome_origem", String(255)),
    Column("politica_nome_origem", String(255)),
    Column("programa_nome_origem", String(255)),
    Column("rubrica_nome_origem", String(255)),
    Column("fonte_nome_origem", String(255)),
    Column("tipo_pa", String(40)),
    Column("vinculacao_pmsp", String(160)),
    Column("orgao_sigla_origem", String(30)),
    Column("orgao_nome_origem", String(255)),
    Column("vl_inicial", Numeric(18, 2)),
    Column("vl_atualizado", Numeric(18, 2)),
    Column("vl_congelado", Numeric(18, 2)),
    Column("vl_descongelado", Numeric(18, 2)),
    Column("vl_empenhado", Numeric(18, 2)),
    Column("vl_liquidado", Numeric(18, 2)),
    Column("vl_pago", Numeric(18, 2)),
    Column("vl_saldo", Numeric(18, 2)),
)


# ---------------------------------------------------------------------------
# View (fora de METADATA)
# ---------------------------------------------------------------------------
VIEW_QUALIDADE_CARGA = Table(
    "vw_qualidade_carga",
    METADATA_VIEWS,
    Column("id_carga", BigInteger, nullable=False),
    Column("codigo_execucao", String(100), nullable=False),
    Column("cod_origem_dado", String(20), nullable=False),
    Column("iniciado_em", DateTime(timezone=True), nullable=False),
    Column("finalizado_em", DateTime(timezone=True)),
    Column("status", String(20), nullable=False),
    Column("qtd_requisicoes_declarada", BigInteger, nullable=False),
    Column("qtd_requisicoes_registrada", BigInteger, nullable=False),
    Column("qtd_requisicoes_ok", BigInteger, nullable=False),
    Column("qtd_requisicoes_erro", BigInteger, nullable=False),
    Column("erros_pendentes", BigInteger, nullable=False),
)
"""``dw_smdhc.vw_qualidade_carga``: conferência das requisições e erros de cada carga."""

TABELAS: Mapping[str, Table] = MappingProxyType(
    {tabela.name: tabela for tabela in METADATA.tables.values()}
)
"""As 57 tabelas de ``dw_smdhc`` por nome (sem o schema). Somente leitura."""


def valor_sk_ausente(tabela: str, coluna: str) -> int | None:
    """Devolve o valor de uma chave ``sk_*`` quando o registro de origem não a informa.

    Lê só a definição de ``schema_dw``. Se a coluna é ``NOT NULL``, devolve
    ``MEMBRO_DESCONHECIDO`` (``-1``), o membro "desconhecido" da dimensão. Se a coluna aceita
    ``NULL``, devolve ``None``. A regra olha apenas o ``nullable`` declarado, então vale também
    para colunas ``sk_*`` que aceitam ``NULL`` no DDL e não são chave de fato, como
    ``d_tempo.sk_tempo`` (gerada) e ``d_natureza_despesa.sk_item_despesa``.

    Args:
        tabela: nome da tabela de ``dw_smdhc``, sem o schema.
        coluna: nome da coluna, que deve começar com ``sk_``.

    Returns:
        ``-1`` para coluna ``NOT NULL``; ``None`` para coluna que aceita ``NULL``.

    Raises:
        ErroIntegridadeInterna: a tabela ou a coluna não existe, ou a coluna não começa com
            ``sk_``. É erro de programação, nunca de dado.

    Examples:
        >>> valor_sk_ausente("f_liquidacao", "sk_empenho")
        -1
        >>> valor_sk_ausente("f_despesa_sof_snapshot", "sk_orgao") is None
        True
    """
    definicao = TABELAS.get(tabela)
    if definicao is None:
        raise ErroIntegridadeInterna(f"Tabela inexistente em dw_smdhc: {tabela!r}.")
    if coluna not in definicao.columns:
        raise ErroIntegridadeInterna(f"Coluna inexistente em dw_smdhc.{tabela}: {coluna!r}.")
    if not coluna.startswith("sk_"):
        raise ErroIntegridadeInterna(
            f"A coluna dw_smdhc.{tabela}.{coluna} não é uma chave substituta (prefixo sk_)."
        )
    return None if definicao.columns[coluna].nullable else MEMBRO_DESCONHECIDO
