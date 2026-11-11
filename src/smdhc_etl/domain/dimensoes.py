"""Registro das 31 dimensões que têm o membro -1 ``Nao Informado``.

``Dimensao``, ``ChaveNatural`` (com o pai aninhado), ``MembroDimensao`` (o membro inferido nunca
sobrescreve atributo já gravado), ``EspecDimensao`` e ``DIMENSOES``.

Fonte única: ``referencias/ddl/dw_smdhc_v5.1.0.sql``. A ordem de ``Dimensao`` e de ``DIMENSOES``
segue a ordem das tabelas no DDL.

Escolhas que o DDL não declara
------------------------------
- **SCD2** (``scd2=True``): só ``d_credor`` e ``d_dotacao``, as únicas com ``versao``,
  ``valido_de``, ``valido_ate`` e ``versao_ativa``. Nelas a chave natural é o UNIQUE do DDL sem
  ``versao`` (``uq_credor_versao`` e ``uq_dotacao_versao``), igual ao índice parcial de versão
  ativa (``uq_credor_ativo`` e ``uq_dotacao_ativa``): a chave identifica a entidade, e a versão
  corrente é resolvida pelo repositório.
- **Chave natural** das demais: o UNIQUE que o DDL declara para os valores da fonte. Onde só
  existe ``nk_*`` (``d_natureza_despesa``, ``d_contrato``, ``d_compromisso_pagar`` e
  ``d_cartao_despesa``), a chave natural é essa coluna, e o transformador monta o texto.
  Onde existe ``nk_*`` e também um UNIQUE sobre os valores da fonte (``d_reserva`` e
  ``d_empenho``), vale o UNIQUE sobre os valores, e o repositório monta ``nk_*`` a partir dele.
  Assim o membro inferido e o registro real caem na mesma linha.
- **Atributos**: toda coluna descritiva que não é chave primária, chave natural, referência a
  outra dimensão (``sk_*``), auditoria (``id_carga_*``, ``criado_em``, ``atualizado_em``,
  ``hash_atributos``), vigência (``versao``, ``valido_*``, ``versao_ativa``) nem ``nk_*``.
  ``cod_origem_principal`` (``d_dotacao`` e ``d_contrato``) também fica fora: o repositório a
  preenche com a origem da carga. ``hash_cpf_portador`` (``d_cartao_despesa``) é dado do
  portador, calculado por ``hmac_documento``, e por isso entra nos atributos.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ConfigDict

from smdhc_etl.domain.tipos import ValorJson


class Dimensao(StrEnum):
    """Tabelas de dimensão que têm o membro -1 ``Nao Informado`` (31 tabelas de ``dw_smdhc``).

    O valor é o nome da tabela. O nome do membro é o da tabela sem o prefixo ``d_``.
    """

    EMPRESA = "d_empresa"
    ORGAO = "d_orgao"
    UNIDADE = "d_unidade"
    FUNCAO = "d_funcao"
    SUBFUNCAO = "d_subfuncao"
    PROGRAMA = "d_programa"
    PROJETO_ATIVIDADE = "d_projeto_atividade"
    CATEGORIA_DESPESA = "d_categoria_despesa"
    GRUPO_DESPESA = "d_grupo_despesa"
    MODALIDADE = "d_modalidade"
    ELEMENTO = "d_elemento"
    SUBELEMENTO = "d_subelemento"
    ITEM_DESPESA = "d_item_despesa"
    NATUREZA_DESPESA = "d_natureza_despesa"
    FONTE_RECURSO = "d_fonte_recurso"
    TIPO_CREDITO_ORCAMENTARIO = "d_tipo_credito_orcamentario"
    EMENDA = "d_emenda"
    ADMINISTRACAO = "d_administracao"
    CONTA_RECEITA = "d_conta_receita"
    CREDOR = "d_credor"
    COORDENACAO = "d_coordenacao"
    POLITICA = "d_politica"
    TIPO_CONTRATO = "d_tipo_contrato"
    CATEGORIA_CONTRATO = "d_categoria_contrato"
    ORIGEM_CONTRATO = "d_origem_contrato"
    DOTACAO = "d_dotacao"
    RESERVA = "d_reserva"
    EMPENHO = "d_empenho"
    CONTRATO = "d_contrato"
    COMPROMISSO_PAGAR = "d_compromisso_pagar"
    CARTAO_DESPESA = "d_cartao_despesa"


class ChaveNatural(BaseModel):
    """Chave natural de um membro de dimensão, comparável e usável como chave de dicionário.

    ``valores`` segue a ordem de ``EspecDimensao.chave_natural``. Onde a chave natural do DDL
    contém um ``sk_*`` de outra dimensão, o valor naquela posição é a ``ChaveNatural`` do pai.
    Exemplo: o órgão ``08`` de 2026, da empresa ``01``::

        empresa = ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2026, "01"))
        orgao = ChaveNatural(dimensao=Dimensao.ORGAO, valores=(2026, empresa, "08"))
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    dimensao: Dimensao
    valores: tuple[str | int | ChaveNatural, ...]


class MembroDimensao(BaseModel):
    """Membro de uma dimensão produzido por um transformador.

    ``atributos`` usa o nome da coluna como chave. As referências a outras dimensões (colunas
    ``sk_*``, fora de ``EspecDimensao.colunas_atributo``) viajam como ``ChaveNatural``.

    Um membro inferido (``inferido=True``) só tem a chave e nunca sobrescreve atributo já
    gravado: ele só garante que a linha existe, e o registro real a completa depois.
    """

    model_config = ConfigDict(extra="forbid")

    chave: ChaveNatural
    atributos: dict[str, ValorJson | ChaveNatural]
    inferido: bool


@dataclass(frozen=True)
class EspecDimensao:
    """Descrição de uma dimensão no DDL.

    - ``tabela``: nome da tabela em ``dw_smdhc``.
    - ``coluna_sk``: chave primária (a chave substituta).
    - ``chave_natural``: colunas de um UNIQUE do DDL, na ordem declarada (nas dimensões SCD2, o
      UNIQUE sem ``versao``). Quando uma coluna é ``sk_*`` de outra dimensão (o pai: ``sk_empresa``
      em ``d_orgao``, ``sk_orgao`` em ``d_unidade`` e assim por diante), o valor correspondente em
      ``ChaveNatural.valores`` é a ``ChaveNatural`` do pai, aninhada.
    - ``colunas_atributo``: colunas descritivas gravadas pelo transformador (ver a docstring do
      módulo). Referências ``sk_*`` não entram aqui.
    - ``scd2``: a dimensão é versionada (``versao`` e vigência).
    """

    tabela: str
    coluna_sk: str
    chave_natural: tuple[str, ...]
    colunas_atributo: tuple[str, ...]
    scd2: bool


_ESPECIFICACOES: Final[tuple[tuple[Dimensao, EspecDimensao], ...]] = (
    (
        Dimensao.EMPRESA,
        EspecDimensao(
            tabela="d_empresa",
            coluna_sk="sk_empresa",
            chave_natural=("ano_exercicio", "cod_empresa"),
            colunas_atributo=("nom_empresa",),
            scd2=False,
        ),
    ),
    (
        Dimensao.ORGAO,
        EspecDimensao(
            tabela="d_orgao",
            coluna_sk="sk_orgao",
            chave_natural=("ano_exercicio", "sk_empresa", "cod_orgao"),
            colunas_atributo=("sigla_orgao", "desc_orgao"),
            scd2=False,
        ),
    ),
    (
        Dimensao.UNIDADE,
        EspecDimensao(
            tabela="d_unidade",
            coluna_sk="sk_unidade",
            chave_natural=("ano_exercicio", "sk_orgao", "cod_unidade"),
            colunas_atributo=("desc_unidade",),
            scd2=False,
        ),
    ),
    (
        Dimensao.FUNCAO,
        EspecDimensao(
            tabela="d_funcao",
            coluna_sk="sk_funcao",
            chave_natural=("ano_exercicio", "cod_funcao"),
            colunas_atributo=("desc_funcao", "cod_idt_funcao_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.SUBFUNCAO,
        EspecDimensao(
            tabela="d_subfuncao",
            coluna_sk="sk_subfuncao",
            chave_natural=("ano_exercicio", "cod_subfuncao"),
            colunas_atributo=("desc_subfuncao", "cod_idt_subfuncao_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.PROGRAMA,
        EspecDimensao(
            tabela="d_programa",
            coluna_sk="sk_programa",
            chave_natural=("ano_exercicio", "cod_programa"),
            colunas_atributo=("desc_programa", "cod_idt_programa_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.PROJETO_ATIVIDADE,
        EspecDimensao(
            tabela="d_projeto_atividade",
            coluna_sk="sk_projeto_atividade",
            chave_natural=("ano_exercicio", "cod_projeto_atividade"),
            colunas_atributo=("desc_projeto_atividade", "tipo_pa", "cod_idt_projeto_atividade_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.CATEGORIA_DESPESA,
        EspecDimensao(
            tabela="d_categoria_despesa",
            coluna_sk="sk_categoria_despesa",
            chave_natural=("ano_exercicio", "cod_categoria"),
            colunas_atributo=("desc_categoria",),
            scd2=False,
        ),
    ),
    (
        Dimensao.GRUPO_DESPESA,
        EspecDimensao(
            tabela="d_grupo_despesa",
            coluna_sk="sk_grupo_despesa",
            chave_natural=("ano_exercicio", "sk_categoria_despesa", "cod_grupo"),
            colunas_atributo=("desc_grupo",),
            scd2=False,
        ),
    ),
    (
        Dimensao.MODALIDADE,
        EspecDimensao(
            tabela="d_modalidade",
            coluna_sk="sk_modalidade",
            chave_natural=("ano_exercicio", "sk_grupo_despesa", "cod_modalidade"),
            colunas_atributo=("desc_modalidade",),
            scd2=False,
        ),
    ),
    (
        Dimensao.ELEMENTO,
        EspecDimensao(
            tabela="d_elemento",
            coluna_sk="sk_elemento",
            chave_natural=("ano_exercicio", "sk_modalidade", "cod_elemento"),
            colunas_atributo=("desc_elemento",),
            scd2=False,
        ),
    ),
    (
        Dimensao.SUBELEMENTO,
        EspecDimensao(
            tabela="d_subelemento",
            coluna_sk="sk_subelemento",
            chave_natural=("ano_exercicio", "sk_elemento", "cod_subelemento"),
            colunas_atributo=("desc_subelemento", "cod_idt_subelemento_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.ITEM_DESPESA,
        EspecDimensao(
            tabela="d_item_despesa",
            coluna_sk="sk_item_despesa",
            chave_natural=("ano_exercicio", "sk_subelemento", "cod_item_despesa"),
            colunas_atributo=("desc_item_despesa", "cod_idt_item_despesa_sof"),
            scd2=False,
        ),
    ),
    (
        Dimensao.NATUREZA_DESPESA,
        EspecDimensao(
            tabela="d_natureza_despesa",
            coluna_sk="sk_natureza_despesa",
            chave_natural=("ano_exercicio", "nk_natureza"),
            colunas_atributo=(
                "cod_cta_desp_sof",
                "desc_natureza",
                "cod_idt_cta_desp_sof",
                "ind_cta_sint_anlt",
                "cod_sub_elem_conta_desp",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.FONTE_RECURSO,
        EspecDimensao(
            tabela="d_fonte_recurso",
            coluna_sk="sk_fonte_recurso",
            chave_natural=(
                "ano_exercicio",
                "cod_fonte_recurso",
                "cod_exercicio_fonte",
                "cod_referencia",
                "cod_destinacao_recurso",
                "cod_vinculacao_recurso",
                "cod_vinculacao_pmsp",
                "cod_reduzido_fonte",
            ),
            colunas_atributo=(
                "desc_fonte_recurso",
                "cod_idt_fonte_sof",
                "desc_exercicio_fonte",
                "desc_destinacao_recurso",
                "desc_vinculacao_pmsp",
                "desc_reduzido_fonte",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.TIPO_CREDITO_ORCAMENTARIO,
        EspecDimensao(
            tabela="d_tipo_credito_orcamentario",
            coluna_sk="sk_tipo_credito_orc",
            chave_natural=("ano_exercicio", "cod_tipo_credito_orcamentario"),
            colunas_atributo=("desc_tipo_credito_orcamentario",),
            scd2=False,
        ),
    ),
    (
        Dimensao.EMENDA,
        EspecDimensao(
            tabela="d_emenda",
            coluna_sk="sk_emenda",
            chave_natural=("ano_exercicio", "cod_emenda"),
            colunas_atributo=(
                "desc_emenda",
                "nome_parlamentar",
                "cod_vinculacao_pmsp",
                "tipo_emenda",
                "entidade_beneficiada",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.ADMINISTRACAO,
        EspecDimensao(
            tabela="d_administracao",
            coluna_sk="sk_administracao",
            chave_natural=("cod_administracao",),
            colunas_atributo=("desc_administracao",),
            scd2=False,
        ),
    ),
    (
        Dimensao.CONTA_RECEITA,
        EspecDimensao(
            tabela="d_conta_receita",
            coluna_sk="sk_conta_receita",
            chave_natural=("ano_exercicio", "cod_receita"),
            colunas_atributo=("desc_receita",),
            scd2=False,
        ),
    ),
    (
        Dimensao.CREDOR,
        EspecDimensao(
            tabela="d_credor",
            coluna_sk="sk_credor",
            chave_natural=("num_cpf_cnpj",),
            colunas_atributo=(
                "cod_idt_credor_sof",
                "txt_razao_social",
                "txt_nome_fantasia",
                "txt_tipo_natureza",
            ),
            scd2=True,
        ),
    ),
    (
        Dimensao.COORDENACAO,
        EspecDimensao(
            tabela="d_coordenacao",
            coluna_sk="sk_coordenacao",
            chave_natural=("cod_coordenacao",),
            colunas_atributo=("desc_coordenacao", "ativo"),
            scd2=False,
        ),
    ),
    (
        Dimensao.POLITICA,
        EspecDimensao(
            tabela="d_politica",
            coluna_sk="sk_politica",
            chave_natural=("cod_politica",),
            colunas_atributo=("desc_politica", "ativo"),
            scd2=False,
        ),
    ),
    (
        Dimensao.TIPO_CONTRATO,
        EspecDimensao(
            tabela="d_tipo_contrato",
            coluna_sk="sk_tipo_contrato",
            chave_natural=("cod_tipo_contrato",),
            colunas_atributo=("desc_tipo_contrato",),
            scd2=False,
        ),
    ),
    (
        Dimensao.CATEGORIA_CONTRATO,
        EspecDimensao(
            tabela="d_categoria_contrato",
            coluna_sk="sk_categoria_contrato",
            chave_natural=("cod_categoria_contrato",),
            colunas_atributo=("desc_categoria_contrato",),
            scd2=False,
        ),
    ),
    (
        Dimensao.ORIGEM_CONTRATO,
        EspecDimensao(
            tabela="d_origem_contrato",
            coluna_sk="sk_origem_contrato",
            chave_natural=("cod_origem_contrato",),
            colunas_atributo=("desc_origem_contrato",),
            scd2=False,
        ),
    ),
    (
        Dimensao.DOTACAO,
        EspecDimensao(
            tabela="d_dotacao",
            coluna_sk="sk_dotacao",
            chave_natural=("ano_exercicio", "nk_dotacao"),
            colunas_atributo=(
                "chave_comum_sof",
                "cod_dotacao_formatado",
                "dotacao_formatada_resumida",
                "dotacao_origem",
                "dotacao_resumida",
                "cod_idt_dota_sof",
                "pa",
                "papa",
                "proj_ativ_descricao",
                "dt_cria_dotacao",
                "ind_actc_redc",
                "ind_cntr_cota_pesl",
                "ind_cota_pesl",
                "ind_dota_lqdd_pago",
                "ind_emnd_orcm",
                "ind_dvda_pubc",
                "ind_lanc_rcta",
                "criado_na_origem_em",
            ),
            scd2=True,
        ),
    ),
    (
        Dimensao.RESERVA,
        EspecDimensao(
            tabela="d_reserva",
            coluna_sk="sk_reserva",
            chave_natural=("ano_reserva", "cod_reserva_sof"),
            colunas_atributo=(
                "data_efetivacao",
                "cod_processo",
                "processo_sof",
                "historico_reserva",
                "dotacao_formatada",
                "dotacao_formatada_resumida",
                "dotacao_origem",
                "dotacao_resumida",
                "fonte_relatorio",
                "eixo_tematico",
                "criado_na_origem_em",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.EMPENHO,
        EspecDimensao(
            tabela="d_empenho",
            coluna_sk="sk_empenho",
            chave_natural=("ano_empenho", "sk_empresa", "cod_empenho"),
            colunas_atributo=(
                "cod_idt_empenho_sof",
                "cod_tipo_empenho_sof",
                "cod_tipo_documento",
                "cod_idt_modalidade_licitacao",
                "cod_modalidade_licitacao_sof",
                "desc_modalidade_licitacao",
                "data_emissao",
                "num_reserva",
                "cod_processo",
                "processo_sof",
                "num_contrato",
                "ano_contrato",
                "objeto",
                "situacao",
                "acao",
                "fonte_recurso_texto",
                "cod_car",
                "desc_car",
                "fonte_relatorio",
                "eixo_tematico",
                "dotacao_formatada",
                "dotacao_formatada_resumida",
                "dotacao_origem",
                "dotacao_resumida",
                "criado_na_origem_em",
                "atualizado_na_origem_em",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.CONTRATO,
        EspecDimensao(
            tabela="d_contrato",
            coluna_sk="sk_contrato",
            chave_natural=("nk_contrato",),
            colunas_atributo=(
                "id_externo",
                "ano_contrato",
                "cod_contrato_sof",
                "numero_original_contrato",
                "cod_processo",
                "processo_sof",
                "objeto",
                "produto",
                "gestor",
                "status",
                "observacao",
                "contrato_existe",
                "data_assinatura",
                "data_publicacao",
                "data_inicio_vigencia",
                "data_fim_vigencia",
                "cod_modalidade_licitacao",
                "desc_modalidade_licitacao",
                "criado_na_origem_em",
                "atualizado_na_origem_em",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.COMPROMISSO_PAGAR,
        EspecDimensao(
            tabela="d_compromisso_pagar",
            coluna_sk="sk_compromisso",
            chave_natural=("nk_compromisso",),
            colunas_atributo=(
                "ano_empenho",
                "identificador_empenho",
                "numero_documento",
                "processo_empenho",
                "ano_nlp",
                "nr_nlp",
                "data_emissao",
                "data_vencimento",
                "tipo_documento",
                "tipo_pagamento",
            ),
            scd2=False,
        ),
    ),
    (
        Dimensao.CARTAO_DESPESA,
        EspecDimensao(
            tabela="d_cartao_despesa",
            coluna_sk="sk_cartao_despesa",
            chave_natural=("nk_cartao",),
            colunas_atributo=(
                "num_cartao_mascarado",
                "ultimos_quatro_cartao",
                "cpf_portador_mascarado",
                "hash_cpf_portador",
                "nome_portador",
                "cod_convenio",
                "nome_convenio",
                "cod_centro_custo",
                "nome_centro_custo",
                "cod_unidade_faturamento",
                "nome_unidade_faturamento",
                "num_unidade_faturamento",
                "cod_orgao",
                "nome_orgao",
                "cnpj_estabelecimento",
                "nome_estabelecimento",
            ),
            scd2=False,
        ),
    ),
)

DIMENSOES: Final[Mapping[Dimensao, EspecDimensao]] = MappingProxyType(dict(_ESPECIFICACOES))
"""Especificação de cada dimensão, somente leitura, na ordem das tabelas no DDL."""
