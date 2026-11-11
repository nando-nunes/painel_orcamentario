"""Registro dos transformadores: uma classe stub por endpoint em escopo (30 endpoints).

``TRANSFORMADORES`` liga cada endpoint com ``escopo_fase1=True`` em ``ESPECIFICACOES`` à classe que
o transforma. Ficam fora ``PAINEL_EXECUCAO``, ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``. Cada
classe satisfaz o ``Protocol`` ``Transformador[L]`` (``transformar(registros, contexto)``), é um
**stub** (``transformar`` levanta ``NotImplementedError``) e documenta o comportamento esperado.
Há uma classe por endpoint: mesmo quando dois endpoints produzem a mesma tabela (``PAINEL_EMPENHOS``
e ``empenhos``), a origem, os campos e as chaves são diferentes.

Declarações de cada classe (``ClassVar``)
-----------------------------------------
- ``ENDPOINT``: o endpoint que a classe transforma (a chave em ``TRANSFORMADORES``).
- ``TABELAS_SAIDA``: tabelas que a classe produz e que o catálogo lista em
  ``ESPECIFICACOES[ENDPOINT].tabelas_destino``: as tabelas de fato ou ponte de ``linhas`` e, nos
  endpoints de catálogo, a dimensão cujos membros a classe produz. Dimensões derivadas dos
  registros de fato (por exemplo, ``d_empenho`` a partir de uma liquidação) não entram aqui.
- ``MODELOS_LINHA``: os modelos de ``transformers/facts.py`` que a classe põe em ``linhas``. É o
  tipo ``L`` do ``Transformador[L]``. Nos endpoints de catálogo é ``()`` e ``L`` é ``SemLinhas``.
- ``DIMENSOES_SAIDA``: as dimensões de que a classe devolve membros em ``membros``, reais
  (``inferido=False``) ou inferidos (``inferido=True``, só a chave).

Contrato comum
--------------
- **Sem I/O**. A classe é construída **sem argumentos**. A empresa do escopo
  (``SMDHC_ESCOPO_EMPRESA``) chega em ``contexto.cod_empresa_escopo``: as camadas de
  ``transformers`` não leem a configuração, e várias fontes não trazem a empresa (o JSON do
  painel só tem o id interno ``COD_IDT_EMP_SOF``; ``/orgaos`` não tem parâmetro de empresa).
- **Entrada**: ``registros`` são os itens brutos (``ValorJson``), validados pelos modelos de
  ``registros_painel`` e ``registros_sof``. ``contexto`` traz a competência, a data de extração do
  arquivo e os parâmetros da requisição (``contexto.parametros``, sempre texto).
- **Rejeição**: um registro inválido não gera linhas nem membros e vira um ``RegistroRejeitado``
  (``tabela_destino`` = tabela da linha que seria gerada; ``chave_registro`` = identificação na
  origem; ``dados_rejeitados`` = o registro como veio). As demais linhas seguem. Categorias:
  ``VALIDACAO_SCHEMA`` (campo ausente ou de tipo errado), ``NORMALIZACAO_VALOR`` (um parser de
  ``utils.parsers`` levantou ``ErroNormalizacao``) e ``CHAVE_NATURAL_INVALIDA`` (um construtor de
  ``transformers.dimensions`` levantou ``ErroNormalizacao``).
- **Linhas**: só os campos de negócio. As colunas de ``COLUNAS_CONTEXTO`` (``id_carga``,
  ``id_requisicao``, ``cod_origem_dado``, ``extraido_em``, ``hash_filtros``) são do pipeline, e as
  de ``COLUNAS_GERENCIADAS`` são do banco ou do repositório. ``hash_registro`` vem de
  ``utils.hashes.hash_registro`` aplicado ao registro bruto. Valores monetários passam por
  ``parsers.valor_monetario`` (``""`` vira ``None``; ``0`` vira ``0.00``).
- **Chaves ``sk_*``**: referências a dimensões são ``ChaveNatural`` (construtores de
  ``transformers.dimensions``). Chave ausente é ``None``: vira -1 se a coluna é ``NOT NULL`` e
  ``NULL`` se aceita ``NULL``. Quem decide é o DDL (ver ``transformers/facts.py``).
- **Membros**: o membro real leva ``atributos`` (nomes de ``DIMENSOES[...].colunas_atributo`` e
  as ``sk_*`` do membro como ``ChaveNatural``). O inferido leva só a chave e nunca sobrescreve
  atributo já gravado. O pai aninhado que faltar é criado pelo repositório (``resolver``).
- O mapeamento campo a campo de cada fonte para as colunas do DW fica em ``docs/contratos.md``
  (Task 14); as docstrings abaixo fixam só o que define o grão, as chaves e as rejeições.

Regra de ``sk_empenho`` (Ajuste 2)
----------------------------------
Vale para as duas liquidações (``PAINEL_LIQUIDACOES`` e ``liquidacoes``) e para
``d_compromisso_pagar.sk_empenho`` (``compromissosPagar``), sempre com ``chave_empenho``:

1. **Ano e código válidos**: ``sk_empenho = chave_empenho(ano, cod_empresa, cod_empenho)`` e o
   empenho entra em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano do empenho.
   Se o empenho já existe, nada muda nele; se não existe (por exemplo, restos a pagar de um
   exercício anterior), o repositório o cria.
2. **Ano ou código ausente** (``None`` ou ``""``): ``sk_empenho = None`` (gravado como -1), sem
   rejeitar a linha e sem membro.
3. **Valor presente e inválido** (não inteiro, código menor ou igual a zero, ano fora de 2000 a
   2100): a linha vai para ``rejeitados`` (``CHAVE_NATURAL_INVALIDA``), nunca para -1. Se um valor
   está ausente e o outro é presente e inválido, vale esta regra.
4. ``ano_empenho`` e ``cod_empenho_origem`` de ``FLiquidacao`` guardam os valores da fonte mesmo
   com ``sk_empenho = None``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, ClassVar, Final

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import Dimensao
from smdhc_etl.domain.modelos import ContextoTransformacao
from smdhc_etl.domain.tipos import ValorJson
from smdhc_etl.transformers.base import ResultadoTransformacao, Transformador
from smdhc_etl.transformers.facts import (
    BContratoCredor,
    FCompromissoPagarSnapshot,
    FContratoEvento,
    FContratoSnapshot,
    FDespesaCredorSofSnapshot,
    FDespesaSofSnapshot,
    FDotacaoSofSnapshot,
    FEmpenhoSnapshotMensal,
    FLiquidacao,
    FMovimentoCartao,
    FMovimentoReceitaSnapshot,
    FReservaSnapshot,
    LinhaFato,
    LinhaPonte,
)

type SemLinhas = LinhaFato
"""Tipo ``L`` dos transformadores de catálogo, que só produzem membros de dimensão.

``linhas`` é sempre vazia: o tipo só existe para que o ``Transformador[L]`` tenha um ``L``
concreto, validável pelo pydantic.
"""

_ESTRUTURA: Final = frozenset({Dimensao.EMPRESA, Dimensao.ORGAO, Dimensao.UNIDADE})
_FUNCIONAL: Final = frozenset(
    {Dimensao.FUNCAO, Dimensao.SUBFUNCAO, Dimensao.PROGRAMA, Dimensao.PROJETO_ATIVIDADE}
)
_NATUREZA: Final = frozenset(
    {
        Dimensao.CATEGORIA_DESPESA,
        Dimensao.GRUPO_DESPESA,
        Dimensao.MODALIDADE,
        Dimensao.ELEMENTO,
        Dimensao.SUBELEMENTO,
        Dimensao.NATUREZA_DESPESA,
    }
)
_SEM_LINHAS: Final[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = ()


class _TransformadorStub[L]:
    """Base dos stubs: sem estado e sem argumentos de construção; levanta ``NotImplementedError``.

    As subclasses declaram ``ENDPOINT``, ``TABELAS_SAIDA``, ``MODELOS_LINHA`` e
    ``DIMENSOES_SAIDA`` e documentam o comportamento esperado na própria docstring.
    """

    ENDPOINT: ClassVar[Endpoint]
    TABELAS_SAIDA: ClassVar[frozenset[str]]
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]]
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]]

    def __init__(self) -> None:
        """Não recebe argumentos: a empresa do escopo vem de ``contexto.cod_empresa_escopo``."""

    def transformar(
        self,
        registros: Sequence[Mapping[str, ValorJson]],
        contexto: ContextoTransformacao,
    ) -> ResultadoTransformacao[L]:
        """Transforma os registros brutos de uma página (ou do arquivo) do endpoint.

        Args:
            registros: itens da lista de retorno ou registros do JSON do painel, como vieram.
            contexto: carga, endpoint, competência, data de extração e parâmetros da requisição.

        Returns:
            Os membros de dimensão, as linhas de ``MODELOS_LINHA`` e os registros rejeitados.
            Cada registro de entrada vira linhas e membros, ou exatamente um rejeitado.

        Raises:
            NotImplementedError: sempre, até a fase de implementação dos transformadores.
        """
        raise NotImplementedError


# ---------------------------------------------------------------------------------------------
# JSONs do painel
# ---------------------------------------------------------------------------------------------


class TransformadorDotacoesPainel(_TransformadorStub[FDotacaoSofSnapshot]):
    """``PAINEL_DOTACOES`` (``gestao_orcamentaria_dotacoes``) → ``f_dotacao_sof_snapshot``.

    Entrada: ``RegistroDotacaoPainel``. A competência (``ano_exercicio``, ``ano_execucao``,
    ``mes_referencia`` e ``data_competencia``) vem de ``contexto.competencia``, e
    ``data_extracao_fonte`` de ``contexto.data_extracao``.

    Linhas: uma ``FDotacaoSofSnapshot`` por registro, com
    ``sk_dotacao = chave_dotacao(ano_exercicio, DOTACAO_FORMATADA)`` (o grão do fato, obrigatória).
    ``sk_coordenacao`` e ``sk_politica`` ficam ``None``: o arquivo não traz esses campos.

    Membros:
      - ``d_dotacao`` (SCD2), real, com os atributos da dotação e as ``sk_*`` do membro:
        empresa (``contexto.cod_empresa_escopo``), órgão (``COD_ORG_EMP``), unidade
        (``COD_UNID_ORCM_SOF``), função (``COD_FCAO_GOVR``), subfunção (``COD_SUB_FCAO_GOVR``),
        programa (``COD_PGM_GOVR``), projeto/atividade (``COD_PROJ_ATVD_SOF``), natureza
        (``COD_CTA_DESP``), fonte de recurso (``COD_FONT_REC``, ``COD_EX_FONT_REC``,
        ``COD_DSTN_REC`` e ``COD_VINC_REC_PMSP``) e tipo de crédito (``COD_TIP_CRED_ORCM``).
      - As dimensões referenciadas acima (estrutura, funcional, natureza, fonte de recurso e tipo
        de crédito), reais, com as descrições ``TXT_*`` do arquivo. A natureza aninha a hierarquia
        da conta (categoria a subelemento) do mesmo ano.
      - ``d_emenda``: a regra está em aberto (``utils.emendas``); ``sk_emenda`` fica -1.

    Pendência: o mesmo recurso chega curto aqui e estruturado em reservas e empenhos (Ajuste 1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_DOTACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_dotacao_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FDotacaoSofSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.TIPO_CREDITO_ORCAMENTARIO, Dimensao.DOTACAO})
    )


class TransformadorReservasPainel(_TransformadorStub[FReservaSnapshot]):
    """``PAINEL_RESERVAS`` (``gestao_orcamentaria_reservas``) → ``f_reserva_snapshot``.

    Entrada: ``RegistroReservaPainel``. A competência vem de ``contexto.competencia``.

    Linhas: uma ``FReservaSnapshot`` por registro, com
    ``sk_reserva = chave_reserva(ANO_RESV, COD_RESV_DOTA_SOF)`` (o grão do fato, obrigatória).
    O arquivo traz só ``DOTACAO_FORMATADA`` da dotação, então
    ``sk_dotacao = chave_dotacao(ano_referencia, DOTACAO_FORMATADA)``. Órgão e unidade vêm de
    ``COD_ORG_EMP`` e ``COD_UNID_ORCM_SOF``, e o executor de ``COD_ORG_EMP_EXEC`` e
    ``COD_UNID_ORCM_SOF_EXEC``. A fonte (``COD_FONT_REC``) chega estruturada
    (``"00.1.500.9001"``).

    Membros:
      - ``d_reserva``, real, com os atributos da reserva (data de efetivação, processo, histórico,
        dotação, fonte do relatório e eixo temático).
      - ``d_dotacao``, inferido (só a chave), e as dimensões de estrutura, funcional, natureza e
        fonte de recurso, inferidas, no ano de ``ano_referencia``.

    Pendências: ``fk_fres_reserva_ano`` exige ``ano_referencia == ano_reserva``, e a regra para um
    registro com ``ANO_RESV`` diferente do ano da competência está em aberto. ``d_emenda`` depende
    de ``utils.emendas``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_RESERVAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_reserva_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FReservaSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.DOTACAO, Dimensao.RESERVA})
    )


class TransformadorEmpenhosPainel(_TransformadorStub[FEmpenhoSnapshotMensal]):
    """``PAINEL_EMPENHOS`` (``gestao_orcamentaria_empenhos``) → ``f_empenho_snapshot_mensal``.

    Entrada: ``RegistroEmpenhoPainel``. A competência vem de ``contexto.competencia``.

    Linhas: uma ``FEmpenhoSnapshotMensal`` por registro, com
    ``sk_empenho = chave_empenho(ANO_EPH, contexto.cod_empresa_escopo, COD_EPH)`` (o grão do fato,
    obrigatória): aqui ``ANO_EPH`` ou ``COD_EPH`` ausente ou inválido **rejeita** o registro. O
    credor vem de ``COD_CPF_CNPJ_SOF`` (``parsers.documento``). Órgão e unidade executores vêm de
    ``COD_ORG_EMP_EXECT`` e ``COD_UNID_ORCM_SOF_EXECT``.

    Membros:
      - ``d_empenho``, real (``inferido=False``), com os atributos do empenho. Completa a linha
        que uma liquidação anterior tenha inferido.
      - ``d_credor``, inferido: os atributos vêm de ``/credores`` (SCD2).
      - Estrutura, funcional, natureza e fonte de recurso (``COD_FONT_REC`` e
        ``COD_FONT_REC_EXEC``, estruturadas), inferidas.

    Pendências: ``fk_fem_empenho_ano`` exige ``ano_referencia == ano_empenho``, e a regra para um
    ``ANO_EPH`` diferente do ano da competência está em aberto. O registro não traz
    ``DOTACAO_FORMATADA`` (só ``COD_IDT_DOTA`` e ``TXT_DOTACAO_FMT``), então ``sk_dotacao`` fica
    ``None`` até a ligação ser definida. O item de despesa fica fora até ``parsers.item_despesa``
    definir a forma canônica.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_EMPENHOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_empenho_snapshot_mensal"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FEmpenhoSnapshotMensal,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.CREDOR, Dimensao.EMPENHO})
    )


class TransformadorLiquidacoesPainel(_TransformadorStub[FLiquidacao]):
    """``PAINEL_LIQUIDACOES`` (``gestao_orcamentaria_liquidacoes``) → ``f_liquidacao``.

    Entrada: ``RegistroLiquidacaoPainel``. Uma ``FLiquidacao`` por registro. O credor vem de
    ``COD_CPF_CNPJ_SOF`` (``parsers.documento``) e o órgão e a unidade, de ``ORGAOUNIDADE`` e
    ``ORGUNEXECUTORA`` (``parsers.orgao_unidade``).

    Regra de ``sk_empenho`` (Ajuste 2), com ano e código lidos de ``ANO_EPH`` e ``COD_EPH`` e a
    empresa de ``contexto.cod_empresa_escopo`` (o arquivo só traz o id interno ``COD_IDT_EMP_SOF``):

    1. ``ANO_EPH`` e ``COD_EPH`` válidos → ``sk_empenho = chave_empenho(ANO_EPH,
       contexto.cod_empresa_escopo, COD_EPH)`` e o empenho entra em ``membros`` com
       ``inferido=True``, com a empresa do **mesmo** ano de ``ANO_EPH``. Exemplo: uma liquidação
       de 2024 carregada em 2026 infere o empenho com a ``d_empresa`` de 2024.
    2. ``ANO_EPH`` ou ``COD_EPH`` ausente (``None`` ou ``""``) → ``sk_empenho = None`` (gravado
       -1), sem rejeitar a linha.
    3. Valor presente e inválido (não inteiro, ``COD_EPH <= 0`` — por exemplo ``COD_EPH = 0`` —,
       ``ANO_EPH`` fora de 2000 a 2100) → a linha vai para ``rejeitados``
       (``CHAVE_NATURAL_INVALIDA``), não para -1.
    4. ``ano_empenho`` e ``cod_empenho_origem`` guardam ``ANO_EPH`` e ``COD_EPH`` mesmo com
       ``sk_empenho = None``.

    Os dois campos são lidos do registro bruto: ``RegistroLiquidacaoPainel`` os declara como
    ``int | str | None`` (padrão ``None``), de modo que ``None`` e ``""`` chegam ao transformador e
    a regra 2 vale. Outros membros: o credor, inferido (``d_credor``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_LIQUIDACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_liquidacao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FLiquidacao,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {Dimensao.EMPRESA, Dimensao.EMPENHO, Dimensao.CREDOR}
    )


# ---------------------------------------------------------------------------------------------
# API-SOF: fatos
# ---------------------------------------------------------------------------------------------


class TransformadorDespesasSof(_TransformadorStub[FDespesaSofSnapshot]):
    """``despesas`` → ``f_despesa_sof_snapshot``.

    Entrada: ``RegistroDespesaSof`` (só valores; o item não traz código). Uma
    ``FDespesaSofSnapshot`` por item, com ``ordinal_registro`` = posição do item na página, a
    partir de 1. ``ano_dotacao``, ``mes_dotacao`` e ``data_competencia`` vêm de
    ``contexto.competencia`` (parâmetros ``anoDotacao`` e ``mesDotacao``; o mês é o acumulado).

    As ``sk_*`` vêm dos filtros da requisição em ``contexto.parametros`` (``codEmpresa``,
    ``codOrgao``, ``codUnidade``, ``codFuncao``, ``codSubFuncao``, ``codPrograma``,
    ``codProjetoAtividade``, ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento``,
    ``codFonteRecurso``). Dimensão **fora do filtro** é ``None`` e grava ``NULL`` (não -1). Como a
    chave de grupo, modalidade e elemento aninha a hierarquia, ``codGrupo`` só gera
    ``sk_grupo_despesa`` com ``codCategoria`` presente, e assim por diante.

    Membros: as dimensões dos filtros, inferidas. ``chave_comum_sof`` segue o formato de
    ``docs/contratos.md`` (Task 14). Os itens não têm identidade própria, então nenhum é rejeitado
    por chave, só por valor.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.DESPESAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_despesa_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FDespesaSofSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | frozenset(
            {
                Dimensao.CATEGORIA_DESPESA,
                Dimensao.GRUPO_DESPESA,
                Dimensao.MODALIDADE,
                Dimensao.ELEMENTO,
                Dimensao.FONTE_RECURSO,
            }
        )
    )


class TransformadorEmpenhosSof(_TransformadorStub[FEmpenhoSnapshotMensal]):
    """``empenhos`` → ``f_empenho_snapshot_mensal``.

    Entrada: ``RegistroEmpenhoSof``. A competência (``ano_referencia``, ``mes_referencia`` e
    ``data_competencia``) vem de ``contexto.competencia`` (parâmetros ``anoEmpenho`` e
    ``mesEmpenho``; o mês é o acumulado, então os valores não se somam entre competências).

    Linhas: uma ``FEmpenhoSnapshotMensal`` por item, com
    ``sk_empenho = chave_empenho(anoEmpenho, codEmpresa, codEmpenho)`` (o grão do fato,
    obrigatória): ausência ou valor inválido em qualquer um dos três **rejeita** o item. Credor de
    ``numCpfCnpj`` (``parsers.documento``). Órgão, unidade, programa, subfunção, projeto/atividade,
    categoria a elemento e fonte vêm do item (o item não traz o código da função, só a descrição:
    ``sk_funcao = None``).

    Membros:
      - ``d_empenho``, real (``cod_processo``, ``num_reserva`` e a data do empenho), que completa o
        que uma liquidação tenha inferido.
      - ``d_credor``, inferido. Estrutura, funcional, natureza e fonte de recurso, inferidas.

    Pendência: ``fk_fem_empenho_ano`` exige ``ano_referencia == ano_empenho``. O item de despesa
    fica fora até ``parsers.item_despesa`` definir a forma canônica.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.EMPENHOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_empenho_snapshot_mensal"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FEmpenhoSnapshotMensal,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.CREDOR, Dimensao.EMPENHO})
    )


class TransformadorContratosSof(_TransformadorStub[FContratoSnapshot | FContratoEvento]):
    """``contratos`` → ``f_contrato_snapshot`` e ``f_contrato_evento``.

    Entrada: ``RegistroContratoSof``. O contrato é
    ``sk_contrato = chave_contrato(anoContrato, codEmpresa, codContrato)`` (obrigatória nas duas
    tabelas): ausência ou valor inválido em qualquer um dos três **rejeita** o item.

    Linhas:
      - ``FContratoSnapshot``: os valores do item (``valPrincipal``, ``valAditamentos`` e os
        demais) e ``cod_evento_sof`` de ``codEvento``. ``data_referencia`` é a data da fonte que o
        pipeline conhecer, senão vale o ``DEFAULT CURRENT_DATE`` do banco.
      - ``FContratoEvento``: para o item que descreve um evento (``codEvento``). A regra de
        ``nk_evento`` e de ``tipo_evento`` (``TipoEventoContrato``) está em aberto.

    Membros: ``d_contrato``, real, com os atributos do contrato e as ``sk_*`` do membro: empresa
    (``chave_empresa(anoContrato, codEmpresa)``) e órgão (``chave_orgao(anoContrato, ...)``), do
    mesmo ano do contrato. ``d_tipo_contrato`` a partir de ``codTipoContratacao``, inferido.
    Categoria e origem do contrato não existem na fonte (ficam -1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CONTRATOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset(
        {"f_contrato_snapshot", "f_contrato_evento"}
    )
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FContratoSnapshot,
        FContratoEvento,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {
            Dimensao.EMPRESA,
            Dimensao.ORGAO,
            Dimensao.CONTRATO,
            Dimensao.TIPO_CONTRATO,
        }
    )


class TransformadorDespesasCredorSof(_TransformadorStub[FDespesaCredorSofSnapshot]):
    """``despesasCredor`` → ``f_despesa_credor_sof_snapshot``.

    Entrada: ``RegistroDespesaCredorSof``. Uma ``FDespesaCredorSofSnapshot`` por item, com
    ``ordinal_registro`` = posição do item na página, a partir de 1. ``ano_exercicio``,
    ``mes_empenho`` e ``data_competencia`` vêm de ``contexto.competencia`` (parâmetros
    ``anoExercicio`` e ``mesEmpenho``).

    ``sk_credor = chave_credor(parsers.documento(numCpfCnpj))``: documento ausente → ``None``,
    gravado -1 (``sk_credor`` é ``NOT NULL DEFAULT -1``); documento presente e inválido → o item
    é rejeitado. As demais ``sk_*`` vêm dos filtros em ``contexto.parametros`` (``codEmpresa``,
    ``codOrgao``, ``codUnidade``, ``codFuncao``, ``codSubFuncao``, ``codProjetoAtividade``,
    ``codPrograma``, ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento``,
    ``codSubElemento``, ``codItemDespesa``, ``codFonteRecurso``): dimensão fora do filtro é
    ``None`` e grava ``NULL``. A hierarquia da natureza exige o caminho completo dos filtros.

    Membros: ``d_credor`` e as dimensões dos filtros, inferidos. O item de despesa depende de
    ``parsers.item_despesa``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.DESPESAS_CREDOR
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_despesa_credor_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FDespesaCredorSofSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | frozenset(
            {
                Dimensao.CATEGORIA_DESPESA,
                Dimensao.GRUPO_DESPESA,
                Dimensao.MODALIDADE,
                Dimensao.ELEMENTO,
                Dimensao.SUBELEMENTO,
                Dimensao.ITEM_DESPESA,
                Dimensao.FONTE_RECURSO,
                Dimensao.CREDOR,
            }
        )
    )


class TransformadorLiquidacoesSof(_TransformadorStub[FLiquidacao]):
    """``liquidacoes`` → ``f_liquidacao``.

    Entrada: ``RegistroLiquidacaoSof``. Os itens só trazem ``codLiquidacao``, ``anoLiquidacao``,
    ``datMovimento`` e ``valTransacao``, e uma requisição vale para um único empenho. Uma
    ``FLiquidacao`` por item (``cod_liquidacao``, ``ano_liquidacao``, ``data_movimento`` e
    ``val_transacao``).

    Regra de ``sk_empenho`` (Ajuste 2), com ano, código e empresa lidos de ``contexto.parametros``
    (``anoEmpenho``, ``codEmpenho`` e ``codEmpresa``), porque o item não os traz:

    1. Parâmetros válidos → ``sk_empenho = chave_empenho(anoEmpenho, codEmpresa, codEmpenho)`` e o
       empenho entra em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano de
       ``anoEmpenho``. Exemplo: ``anoEmpenho=2024`` carregado em 2026 infere o empenho com a
       ``d_empresa`` de 2024.
    2. ``anoEmpenho`` ou ``codEmpenho`` ausente de ``contexto.parametros`` (ou ``""``) →
       ``sk_empenho = None`` (gravado -1), sem rejeitar o item.
    3. Valor presente e inválido (texto não inteiro, ``codEmpenho <= 0``, ``anoEmpenho`` fora de
       2000 a 2100) → todos os itens da página vão para ``rejeitados`` (``CHAVE_NATURAL_INVALIDA``),
       não para -1.
    4. ``ano_empenho`` e ``cod_empenho_origem`` guardam ``anoEmpenho`` e ``codEmpenho`` mesmo com
       ``sk_empenho = None``.

    Não há credor no item: ``sk_credor = None`` (gravado -1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.LIQUIDACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_liquidacao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FLiquidacao,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.EMPRESA, Dimensao.EMPENHO})


class TransformadorMovimentosReceitaSof(_TransformadorStub[FMovimentoReceitaSnapshot]):
    """``movimentosReceita`` → ``f_movimento_receita_snapshot``.

    Entrada: ``RegistroMovimentoReceitaSof``. Uma ``FMovimentoReceitaSnapshot`` por item, com
    ``ordinal_registro`` = posição do item na página, a partir de 1. ``ano_exercicio`` e
    ``mes_ate_movimento`` vêm dos parâmetros ``anoExercicio`` e ``mesAteMovimento`` (receita
    acumulada até o mês). ``cod_movimento_receita`` e ``desc_movimento_receita`` vêm de
    ``codMovimentoReceita`` e ``txtDescricaoMovimentoReceita``.

    ``sk_empresa`` e ``sk_conta_receita`` vêm dos filtros ``codEmpresa`` e ``codReceita``
    (``contexto.parametros``); filtro ausente é ``None`` e grava -1 (as duas colunas são
    ``NOT NULL DEFAULT -1``). Membros: ``d_empresa`` e ``d_conta_receita``, inferidos.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.MOVIMENTOS_RECEITA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_movimento_receita_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FMovimentoReceitaSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {Dimensao.EMPRESA, Dimensao.CONTA_RECEITA}
    )


class TransformadorMovimentoCartoesSof(_TransformadorStub[FMovimentoCartao]):
    """``movimentoCartoesDeDespesa`` → ``f_movimento_cartao``.

    Entrada: ``RegistroMovimentoCartaoDespesaSof``. Uma ``FMovimentoCartao`` por item, com
    ``data_transacao`` de ``datTransacao`` (``dd/mm/aaaa``), ``tipo_transacao`` de ``tpTransacao``
    e ``valor_transacao`` de ``vlrTransacao`` (texto, por ``parsers.valor_monetario``).
    ``sk_cartao_despesa = chave_cartao_despesa(nmPortador, codConvenio, nmUnidadeFaturamento,
    cnpjEstabelecimento)`` (``None`` → -1 se faltar o portador). O item não traz o CPF nem o
    número do cartão, então ``hash_cpf_portador`` e ``num_cartao_mascarado`` ficam ``None``.

    Membros: ``d_cartao_despesa``, inferido (só a chave). Pendência: o formato de ``nk_movimento``
    (a identidade do movimento) não está definido.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.MOVIMENTO_CARTOES_DE_DESPESA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_movimento_cartao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FMovimentoCartao,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CARTAO_DESPESA})


class TransformadorCompromissosPagarSof(_TransformadorStub[FCompromissoPagarSnapshot]):
    """``compromissosPagar`` → ``f_compromisso_pagar_snapshot``.

    Entrada: ``RegistroCompromissoPagarSof``. Uma ``FCompromissoPagarSnapshot`` por item, com
    ``sk_compromisso = chave_compromisso_pagar(anoEmpenho, codigoEmpresa, numeroEmpenho,
    numero_documento=numeroDocumento, ano_nlp=anoNLP, nr_nlp=nrNLP)`` (o grão do fato,
    obrigatória) e ``val_documento``, ``val_cancelado`` e ``val_pago`` (texto, por
    ``parsers.valor_monetario``). ``codigoEmpresa`` é inteiro na fonte e vira 2 dígitos.

    Regra de ``sk_empenho`` de ``d_compromisso_pagar`` (Ajuste 2), com o mesmo construtor das
    liquidações e os valores ``anoEmpenho``, ``numeroEmpenho`` e ``codigoEmpresa`` do item:

    1. Ano e número válidos → atributo ``sk_empenho = chave_empenho(...)`` do membro e o empenho
       em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano.
    2. Ano ou número ausente (``None``) → ``sk_empenho = None`` (gravado -1), sem rejeitar.
    3. Valor presente e inválido (``numeroEmpenho <= 0``, ``anoEmpenho`` fora de 2000 a 2100) →
       o item é rejeitado (``CHAVE_NATURAL_INVALIDA``), não vai para -1.

    Membros: ``d_compromisso_pagar``, real, com os atributos do compromisso e as ``sk_*`` do
    membro (empenho, empresa, órgão, unidade e credor, no ano de ``anoEmpenho``), e o empenho
    inferido. ``cpfCnpjCredor`` chega como inteiro, que ``parsers.documento`` recusa (perde os
    zeros à esquerda): ``sk_credor`` fica ``None`` até essa pendência ser resolvida.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.COMPROMISSOS_PAGAR
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_compromisso_pagar_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FCompromissoPagarSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {
            Dimensao.EMPRESA,
            Dimensao.ORGAO,
            Dimensao.UNIDADE,
            Dimensao.EMPENHO,
            Dimensao.COMPROMISSO_PAGAR,
        }
    )


# ---------------------------------------------------------------------------------------------
# API-SOF: catálogos (só membros de dimensão; ``linhas`` é sempre vazia)
# ---------------------------------------------------------------------------------------------


class TransformadorCredoresSof(_TransformadorStub[SemLinhas]):
    """``credores`` → membros de ``d_credor`` (SCD2).

    Entrada: ``RegistroCredorSof``. Membro real por item: ``chave_credor(parsers.documento(
    numCpfCnpj))`` com ``txt_razao_social``, ``txt_nome_fantasia`` e ``txt_tipo_natureza``. A
    versão corrente é resolvida pelo repositório (mudança de atributos abre nova versão). Documento
    ausente ou inválido rejeita o item. O plano consulta só CNPJ, nunca CPF.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CREDORES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_credor"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CREDOR})


class TransformadorModalidadesSof(_TransformadorStub[SemLinhas]):
    """``modalidades`` → membros de ``d_modalidade``.

    Entrada: ``RegistroModalidadeSof`` (``codModalidade`` e ``txtDescricaoModalidade``). Ano:
    parâmetro ``anoExercicio``. O item não traz o grupo nem a categoria, que vêm dos parâmetros
    eletivos ``codGrupo`` e ``codCategoria`` (``contexto.parametros``), pedidos pelo planejador.
    Membro real: ``chave_modalidade(ano, codCategoria, codGrupo, codModalidade)`` com
    ``desc_modalidade``. Sem os dois parâmetros o pai não é determinável e o item é rejeitado
    (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.MODALIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_modalidade"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.MODALIDADE})


class TransformadorContasReceitaSof(_TransformadorStub[SemLinhas]):
    """``contasReceita`` → membros de ``d_conta_receita``.

    Entrada: ``RegistroContaReceitaSof`` (``codReceita`` e ``txtDescricaoReceita``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_conta_receita(ano, codReceita)`` com
    ``desc_receita``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CONTAS_RECEITA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_conta_receita"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CONTA_RECEITA})


class TransformadorFuncoesSof(_TransformadorStub[SemLinhas]):
    """``funcoes`` → membros de ``d_funcao``.

    Entrada: ``RegistroFuncaoSof`` (``codFuncao`` e ``txtDescricaoFuncao``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_funcao(ano, codFuncao)`` com ``desc_funcao``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.FUNCOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_funcao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.FUNCAO})


class TransformadorElementosSof(_TransformadorStub[SemLinhas]):
    """``elementos`` → membros de ``d_elemento``.

    Entrada: ``RegistroElementoSof`` (``codElemento`` e ``txtDescricaoElemento``). Ano: parâmetro
    ``anoExercicio``. O item não traz a modalidade, o grupo nem a categoria, que vêm dos parâmetros
    eletivos ``codModalidade``, ``codGrupo`` e ``codCategoria`` (``contexto.parametros``), pedidos
    pelo planejador. Membro real: ``chave_elemento(ano, codCategoria, codGrupo, codModalidade,
    codElemento)`` com ``desc_elemento``. Sem os três parâmetros o pai não é determinável e o item
    é rejeitado (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ELEMENTOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_elemento"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ELEMENTO})


class TransformadorGruposSof(_TransformadorStub[SemLinhas]):
    """``grupos`` → membros de ``d_grupo_despesa``.

    Entrada: ``RegistroGrupoSof`` (``codGrupo`` e ``txtDescricaoGrupo``). Ano: parâmetro
    ``anoExercicio``. O item não traz a categoria, que vem do parâmetro eletivo ``codCategoria``
    (``contexto.parametros``), pedido pelo planejador. Membro real:
    ``chave_grupo_despesa(ano, codCategoria, codGrupo)`` com ``desc_grupo``. Sem ``codCategoria`` o
    pai não é determinável e o item é rejeitado (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.GRUPOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_grupo_despesa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.GRUPO_DESPESA})


class TransformadorCategoriasSof(_TransformadorStub[SemLinhas]):
    """``categorias`` → membros de ``d_categoria_despesa``.

    Entrada: ``RegistroCategoriaSof`` (``codCategoria`` e ``txtDescricaoCategoria``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_categoria_despesa(ano, codCategoria)`` com
    ``desc_categoria``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CATEGORIAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_categoria_despesa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CATEGORIA_DESPESA})


class TransformadorCredoresDeContratoSof(_TransformadorStub[BContratoCredor]):
    """``credoresDeContrato`` → membros de ``d_credor`` e linhas de ``b_contrato_credor``.

    Entrada: ``RegistroCredorContratoSof`` (``numCpfCnpj``, ``txtRazaoSocial`` e
    ``txtTipoNatureza``). O contrato vem dos parâmetros (``anoExercicio``, ``codEmpresa`` e
    ``codContrato``), porque o item não o traz:
    ``sk_contrato = chave_contrato(anoExercicio, codEmpresa, codContrato)``.

    Linhas: uma ``BContratoCredor`` por item, com ``sk_contrato`` e
    ``sk_credor = chave_credor(parsers.documento(numCpfCnpj))``, ambas obrigatórias (o grão da
    ponte): documento ausente ou inválido rejeita o item. A vigência é do repositório.

    Membros: ``d_credor``, real (``txt_razao_social`` e ``txt_tipo_natureza``), e ``d_contrato``,
    inferido (só a chave), que ``contratos`` completa depois. Parâmetro inválido rejeita todos os
    itens da página.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CREDORES_DE_CONTRATO
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_credor", "b_contrato_credor"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (BContratoCredor,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CREDOR, Dimensao.CONTRATO})


class TransformadorSubElementosSof(_TransformadorStub[SemLinhas]):
    """``subElementos`` → membros de ``d_subelemento``.

    Entrada: ``RegistroSubElementoSof`` (``SubElemento`` e ``txtDescricaoSubElemento``). Ano e
    caminho vêm dos parâmetros obrigatórios (``anoExercicio``, ``codCategoria``, ``codGrupo``,
    ``codModalidade`` e ``codElemento``). Membro real:
    ``chave_subelemento(ano, codCategoria, codGrupo, codModalidade, codElemento, SubElemento)`` com
    ``desc_subelemento``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.SUB_ELEMENTOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_subelemento"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.SUBELEMENTO})


class TransformadorProgramasSof(_TransformadorStub[SemLinhas]):
    """``programas`` → membros de ``d_programa``.

    Entrada: ``RegistroProgramaSof`` (``codPrograma`` e ``txtDescricaoPrograma``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_programa(ano, codPrograma)`` com ``desc_programa``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PROGRAMAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_programa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.PROGRAMA})


class TransformadorFonteRecursosSof(_TransformadorStub[SemLinhas]):
    """``fonteRecursos`` → membros de ``d_fonte_recurso``.

    Entrada: ``RegistroFonteRecursoSof`` (``codFonteRecurso``, String(2), e
    ``txtDescricaoFonteRecurso``). Ano: parâmetro ``anoExercicio``. Membro real:
    ``chave_fonte_recurso(ano, parsers.fonte_recurso(codFonteRecurso))`` com
    ``desc_fonte_recurso``, e os seis componentes opcionais da chave ausentes (``""`` na chave,
    ``NULL`` no banco). Pendência (Ajuste 1): a decomposição da fonte estruturada em exercício,
    destinação e vinculação não está decidida.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.FONTE_RECURSOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_fonte_recurso"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.FONTE_RECURSO})


class TransformadorProjetosAtividadesSof(_TransformadorStub[SemLinhas]):
    """``projetosAtividades`` → membros de ``d_projeto_atividade``.

    Entrada: ``RegistroProjetoAtividadeSof`` (``codProjetoAtividade`` e
    ``txtDescricaoProjetoAtividade``). Ano: parâmetro ``anoExercicio``. Membro real:
    ``chave_projeto_atividade(ano, codProjetoAtividade)`` com ``desc_projeto_atividade``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PROJETOS_ATIVIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_projeto_atividade"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.PROJETO_ATIVIDADE})


class TransformadorEmpresasSof(_TransformadorStub[SemLinhas]):
    """``empresas`` → membros de ``d_empresa``.

    Entrada: ``RegistroEmpresaSof`` (``codEmpresa`` e ``nomEmpresa``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_empresa(ano, codEmpresa)`` com ``nom_empresa``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.EMPRESAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_empresa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.EMPRESA})


class TransformadorSubFuncoesSof(_TransformadorStub[SemLinhas]):
    """``subFuncoes`` → membros de ``d_subfuncao``.

    Entrada: ``RegistroSubFuncaoSof`` (``codSubFuncao`` e ``txtDescricaoSubFuncao``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_subfuncao(ano, codSubFuncao)`` com
    ``desc_subfuncao``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.SUB_FUNCOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_subfuncao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.SUBFUNCAO})


class TransformadorOrgaosSof(_TransformadorStub[SemLinhas]):
    """``orgaos`` → membros de ``d_orgao``.

    Entrada: ``RegistroOrgaoSof`` (``codOrgao`` e ``txtDescricaoOrgao``). Ano: parâmetro
    ``anoExercicio``. O endpoint não tem parâmetro de empresa: vale
    ``contexto.cod_empresa_escopo``. Membro real: ``chave_orgao(ano, contexto.cod_empresa_escopo,
    codOrgao)`` com ``desc_orgao`` (a sigla não vem da fonte).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ORGAOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_orgao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ORGAO})


class TransformadorItensDespesaSof(_TransformadorStub[SemLinhas]):
    """``itensDespesa`` → membros de ``d_item_despesa``.

    Entrada: ``RegistroItemDespesaSof`` (``codItemDespesa``, inteiro, e
    ``txtDescricaoItemDespesa``). Ano e caminho vêm dos parâmetros obrigatórios (``anoExercicio``,
    ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento`` e ``codSubElemento``).
    Membro real: ``chave_item_despesa(ano, codCategoria, codGrupo, codModalidade, codElemento,
    codSubElemento, codItemDespesa)`` com ``desc_item_despesa``. Pendência: a forma canônica do
    código (``parsers.item_despesa``) depende das respostas reais da API.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ITENS_DESPESA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_item_despesa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ITEM_DESPESA})


class TransformadorUnidadesSof(_TransformadorStub[SemLinhas]):
    """``unidades`` → membros de ``d_unidade``.

    Entrada: ``RegistroUnidadeSof`` (``codUnidade`` e ``txtDescricaoUnidade``). Ano e órgão vêm
    dos parâmetros ``anoExercicio`` e ``codOrgao``. A empresa vem do parâmetro eletivo
    ``codEmpresa`` e, se ele faltar, de ``contexto.cod_empresa_escopo``. Membro real:
    ``chave_unidade(ano, empresa, codOrgao, codUnidade)`` com ``desc_unidade``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.UNIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_unidade"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.UNIDADE})


class TransformadorCartoesDeDespesasSof(_TransformadorStub[SemLinhas]):
    """``cartoesDeDespesas`` → membros de ``d_cartao_despesa``.

    Entrada: ``RegistroCartaoDespesaSof``. Membro real por item:
    ``chave_cartao_despesa(nmPortador, codConvenio, nmUnidadeFaturamento, cnpjEstabelecimento)``
    com ``nome_portador``, ``cod_convenio``, ``nome_convenio``, ``cod_centro_custo``,
    ``nome_centro_custo``, ``nome_unidade_faturamento``, ``cod_orgao``, ``nome_orgao``,
    ``cnpj_estabelecimento`` e ``nome_estabelecimento``. O item não traz CPF nem número do cartão,
    então ``hash_cpf_portador``, ``cpf_portador_mascarado`` e ``num_cartao_mascarado`` ficam
    ausentes. Item sem ``nmPortador`` é rejeitado (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CARTOES_DE_DESPESAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_cartao_despesa"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CARTAO_DESPESA})


_CLASSES: Final[tuple[type[_TransformadorStub[Any]], ...]] = (
    TransformadorDotacoesPainel,
    TransformadorReservasPainel,
    TransformadorEmpenhosPainel,
    TransformadorLiquidacoesPainel,
    TransformadorDespesasSof,
    TransformadorEmpenhosSof,
    TransformadorContratosSof,
    TransformadorDespesasCredorSof,
    TransformadorLiquidacoesSof,
    TransformadorMovimentosReceitaSof,
    TransformadorCredoresSof,
    TransformadorModalidadesSof,
    TransformadorContasReceitaSof,
    TransformadorFuncoesSof,
    TransformadorElementosSof,
    TransformadorGruposSof,
    TransformadorCategoriasSof,
    TransformadorCredoresDeContratoSof,
    TransformadorSubElementosSof,
    TransformadorProgramasSof,
    TransformadorFonteRecursosSof,
    TransformadorProjetosAtividadesSof,
    TransformadorEmpresasSof,
    TransformadorSubFuncoesSof,
    TransformadorOrgaosSof,
    TransformadorItensDespesaSof,
    TransformadorUnidadesSof,
    TransformadorMovimentoCartoesSof,
    TransformadorCartoesDeDespesasSof,
    TransformadorCompromissosPagarSof,
)

TRANSFORMADORES: Final[Mapping[Endpoint, type[Transformador[Any]]]] = MappingProxyType(
    {classe.ENDPOINT: classe for classe in _CLASSES}
)
"""Transformador de cada endpoint em escopo, somente leitura, na ordem de ``cfg_endpoint``.

Tem exatamente os 30 endpoints com ``escopo_fase1=True``. Cada classe se constrói sem argumentos
(``TRANSFORMADORES[endpoint]()``); a empresa do escopo vem de ``contexto.cod_empresa_escopo``.
"""
