"""Catálogo dos 33 endpoints de ``cfg_endpoint``.

``Endpoint``, ``EspecificacaoEndpoint`` (origem, método, caminho, listas de retorno, parâmetros,
paginação, chaves de ano e mês, tabelas de destino e escopo da fase 1) e ``ESPECIFICACOES``.

Fonte única: ``referencias/ddl/dw_smdhc_v5.1.0.sql``. Cada especificação repete a linha do
``INSERT INTO dw_smdhc.cfg_endpoint`` (os parâmetros, que no DDL são texto JSON, aparecem aqui
como tuplas), as chaves ``v_chave_ano`` e ``v_chave_mes`` de ``validar_origem_requisicao()`` e os
argumentos dos 14 triggers ``validar_contexto_fato``. Os membros de ``Endpoint`` e as entradas de
``ESPECIFICACOES`` seguem a ordem das linhas de ``cfg_endpoint``.

Os valores de ``Endpoint`` são os códigos do DDL, com a grafia do manual da API-SOF (por exemplo
``despesasCredor``). Os nomes dos membros são os mesmos códigos em ``MAIÚSCULAS_COM_SUBLINHADO``.
A lista alternativa ``lstMonvimentosReceita`` mantém a grafia do DDL.

``tabelas_destino``
-------------------
- Endpoints de fatos: as tabelas de fato aceitas pelo trigger ``validar_contexto_fato``. Cada
  tabela de fato aparece nos endpoints que o trigger aceita, e só neles. Dimensões e pontes que
  derivam desses registros (por exemplo ``d_empenho`` a partir de ``PAINEL_EMPENHOS``) não são
  listadas: os transformadores as produzem como ``MembroDimensao``.
- Endpoints de catálogo: a dimensão de mesmo nome. Escolhas que o DDL não declara:

  - ``credoresDeContrato``: ``d_credor`` e ``b_contrato_credor``. Os credores de um contrato
    atualizam a dimensão de credores e a ponte que liga o contrato a cada credor.
  - ``credores``: ``d_credor``. Mesma dimensão de ``credoresDeContrato``; ela é versionada
    (SCD2) e por isso aceita as duas fontes.
  - ``fonteRecursos``: ``d_fonte_recurso``. A dimensão guarda os componentes da fonte (exercício,
    referência, destinação, vinculação e código reduzido) em colunas separadas.
  - ``cartoesDeDespesas``: ``d_cartao_despesa``. O movimento do cartão
    (``movimentoCartoesDeDespesa``) vai para ``f_movimento_cartao`` e não para a dimensão.
  - ``contasReceita``: ``d_conta_receita``.
  - ``categorias``, ``grupos``, ``modalidades``, ``elementos``, ``subElementos`` e
    ``itensDespesa``: ``d_categoria_despesa``, ``d_grupo_despesa``, ``d_modalidade``,
    ``d_elemento``, ``d_subelemento`` e ``d_item_despesa``, a hierarquia da natureza da despesa.
    Nenhum endpoint alimenta ``d_natureza_despesa`` diretamente; ela vem das dotações e despesas.
  - ``projetosAtividades``: ``d_projeto_atividade``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado


class Endpoint(StrEnum):
    """Códigos de ``dw_smdhc.cfg_endpoint.cod_endpoint``, na ordem das linhas do DDL.

    Sete fontes de arquivo (painel e cadastro) e 26 endpoints da API-SOF v4.
    """

    PAINEL_EXECUCAO = "PAINEL_EXECUCAO"
    PAINEL_DOTACOES = "PAINEL_DOTACOES"
    PAINEL_RESERVAS = "PAINEL_RESERVAS"
    PAINEL_EMPENHOS = "PAINEL_EMPENHOS"
    PAINEL_LIQUIDACOES = "PAINEL_LIQUIDACOES"
    PAINEL_CONTRATOS = "PAINEL_CONTRATOS"
    CADASTRO_CONTRATOS = "CADASTRO_CONTRATOS"
    DESPESAS = "despesas"
    EMPENHOS = "empenhos"
    CONTRATOS = "contratos"
    DESPESAS_CREDOR = "despesasCredor"
    LIQUIDACOES = "liquidacoes"
    MOVIMENTOS_RECEITA = "movimentosReceita"
    CREDORES = "credores"
    MODALIDADES = "modalidades"
    CONTAS_RECEITA = "contasReceita"
    FUNCOES = "funcoes"
    ELEMENTOS = "elementos"
    GRUPOS = "grupos"
    CATEGORIAS = "categorias"
    CREDORES_DE_CONTRATO = "credoresDeContrato"
    SUB_ELEMENTOS = "subElementos"
    PROGRAMAS = "programas"
    FONTE_RECURSOS = "fonteRecursos"
    PROJETOS_ATIVIDADES = "projetosAtividades"
    EMPRESAS = "empresas"
    SUB_FUNCOES = "subFuncoes"
    ORGAOS = "orgaos"
    ITENS_DESPESA = "itensDespesa"
    UNIDADES = "unidades"
    MOVIMENTO_CARTOES_DE_DESPESA = "movimentoCartoesDeDespesa"
    CARTOES_DE_DESPESAS = "cartoesDeDespesas"
    COMPROMISSOS_PAGAR = "compromissosPagar"


@dataclass(frozen=True)
class EspecificacaoEndpoint:
    """Especificação de um endpoint: a linha de ``cfg_endpoint`` e o que o DDL deriva dela.

    - ``caminho``, ``lista_retorno`` e ``lista_alternativa``: ``caminho``, ``nome_lista_retorno``
      e ``nome_lista_alternativo``. São ``None`` nas fontes de arquivo.
    - ``parametros_obrigatorios`` e ``parametros_ao_menos_um``: os arrays JSON de mesmo nome.
      Pelo menos um dos parâmetros de ``parametros_ao_menos_um`` deve vir preenchido.
    - ``chave_ano`` e ``chave_mes``: nome do parâmetro que carrega o ano e o mês de referência
      (``v_chave_ano`` e ``v_chave_mes`` de ``validar_origem_requisicao()``). ``None`` quando o
      endpoint não tem esse parâmetro.
    - ``tabelas_destino``: ver a docstring do módulo.
    - ``escopo_fase1``: falso para ``PAINEL_EXECUCAO``, ``PAINEL_CONTRATOS`` e
      ``CADASTRO_CONTRATOS``.
    """

    endpoint: Endpoint
    origem: OrigemDado
    metodo: MetodoRequisicao
    caminho: str | None
    lista_retorno: str | None
    lista_alternativa: str | None
    parametros_obrigatorios: tuple[str, ...]
    parametros_ao_menos_um: tuple[str, ...]
    paginado: bool
    chave_ano: str | None
    chave_mes: str | None
    tabelas_destino: tuple[str, ...]
    escopo_fase1: bool


def _arquivo(
    endpoint: Endpoint,
    origem: OrigemDado,
    *,
    parametros_obrigatorios: tuple[str, ...] = (),
    chave_ano: str,
    chave_mes: str | None = None,
    tabelas_destino: tuple[str, ...],
    escopo_fase1: bool = True,
) -> EspecificacaoEndpoint:
    """Fonte de arquivo (``PAINEL`` ou ``CADASTRO``): método ``FILE``, sem caminho nem páginas."""
    return EspecificacaoEndpoint(
        endpoint=endpoint,
        origem=origem,
        metodo=MetodoRequisicao.FILE,
        caminho=None,
        lista_retorno=None,
        lista_alternativa=None,
        parametros_obrigatorios=parametros_obrigatorios,
        parametros_ao_menos_um=(),
        paginado=False,
        chave_ano=chave_ano,
        chave_mes=chave_mes,
        tabelas_destino=tabelas_destino,
        escopo_fase1=escopo_fase1,
    )


def _api_sof(
    endpoint: Endpoint,
    *,
    lista_retorno: str,
    lista_alternativa: str | None = None,
    parametros_obrigatorios: tuple[str, ...] = (),
    parametros_ao_menos_um: tuple[str, ...] = (),
    paginado: bool = True,
    chave_ano: str | None = None,
    chave_mes: str | None = None,
    tabelas_destino: tuple[str, ...],
) -> EspecificacaoEndpoint:
    """Endpoint da API-SOF v4: método ``GET`` e caminho igual ao código do endpoint."""
    return EspecificacaoEndpoint(
        endpoint=endpoint,
        origem=OrigemDado.SOF_API,
        metodo=MetodoRequisicao.GET,
        caminho=endpoint.value,
        lista_retorno=lista_retorno,
        lista_alternativa=lista_alternativa,
        parametros_obrigatorios=parametros_obrigatorios,
        parametros_ao_menos_um=parametros_ao_menos_um,
        paginado=paginado,
        chave_ano=chave_ano,
        chave_mes=chave_mes,
        tabelas_destino=tabelas_destino,
        escopo_fase1=True,
    )


_TABELAS_CONTRATO: Final = (
    "f_contrato_snapshot",
    "f_contrato_mensal",
    "f_contrato_evento",
    "f_contrato_indice_anual",
)

_ESPECIFICACOES: Final[tuple[EspecificacaoEndpoint, ...]] = (
    _arquivo(
        Endpoint.PAINEL_EXECUCAO,
        OrigemDado.PAINEL,
        parametros_obrigatorios=("anoReferencia",),
        chave_ano="anoReferencia",
        tabelas_destino=("f_execucao_painel_snapshot",),
        escopo_fase1=False,
    ),
    _arquivo(
        Endpoint.PAINEL_DOTACOES,
        OrigemDado.PAINEL,
        chave_ano="anoReferencia",
        chave_mes="mesReferencia",
        tabelas_destino=("f_dotacao_sof_snapshot",),
    ),
    _arquivo(
        Endpoint.PAINEL_RESERVAS,
        OrigemDado.PAINEL,
        chave_ano="anoReferencia",
        chave_mes="mesReferencia",
        tabelas_destino=("f_reserva_snapshot",),
    ),
    _arquivo(
        Endpoint.PAINEL_EMPENHOS,
        OrigemDado.PAINEL,
        chave_ano="anoReferencia",
        chave_mes="mesReferencia",
        tabelas_destino=("f_empenho_snapshot_mensal",),
    ),
    _arquivo(
        Endpoint.PAINEL_LIQUIDACOES,
        OrigemDado.PAINEL,
        chave_ano="anoReferencia",
        tabelas_destino=("f_liquidacao",),
    ),
    _arquivo(
        Endpoint.PAINEL_CONTRATOS,
        OrigemDado.PAINEL,
        chave_ano="anoReferencia",
        tabelas_destino=_TABELAS_CONTRATO,
        escopo_fase1=False,
    ),
    _arquivo(
        Endpoint.CADASTRO_CONTRATOS,
        OrigemDado.CADASTRO,
        chave_ano="anoReferencia",
        tabelas_destino=_TABELAS_CONTRATO,
        escopo_fase1=False,
    ),
    _api_sof(
        Endpoint.DESPESAS,
        lista_retorno="lstDespesas",
        parametros_obrigatorios=("anoDotacao", "mesDotacao"),
        chave_ano="anoDotacao",
        chave_mes="mesDotacao",
        tabelas_destino=("f_despesa_sof_snapshot",),
    ),
    _api_sof(
        Endpoint.EMPENHOS,
        lista_retorno="lstEmpenhos",
        parametros_obrigatorios=("anoEmpenho", "mesEmpenho"),
        chave_ano="anoEmpenho",
        chave_mes="mesEmpenho",
        tabelas_destino=("f_empenho_snapshot_mensal",),
    ),
    _api_sof(
        Endpoint.CONTRATOS,
        lista_retorno="lstContratos",
        parametros_obrigatorios=("anoContrato",),
        chave_ano="anoContrato",
        tabelas_destino=("f_contrato_snapshot", "f_contrato_evento"),
    ),
    _api_sof(
        Endpoint.DESPESAS_CREDOR,
        lista_retorno="lstDespesaCredores",
        lista_alternativa="lstCredores",
        parametros_obrigatorios=("anoExercicio", "mesEmpenho"),
        chave_ano="anoExercicio",
        chave_mes="mesEmpenho",
        tabelas_destino=("f_despesa_credor_sof_snapshot",),
    ),
    _api_sof(
        Endpoint.LIQUIDACOES,
        lista_retorno="lstLiquidacoes",
        parametros_obrigatorios=("codEmpenho", "anoEmpenho", "codEmpresa"),
        paginado=False,
        chave_ano="anoEmpenho",
        tabelas_destino=("f_liquidacao",),
    ),
    _api_sof(
        Endpoint.MOVIMENTOS_RECEITA,
        lista_retorno="lstMovimentosReceita",
        lista_alternativa="lstMonvimentosReceita",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        chave_mes="mesAteMovimento",
        tabelas_destino=("f_movimento_receita_snapshot",),
    ),
    _api_sof(
        Endpoint.CREDORES,
        lista_retorno="lstCredores",
        tabelas_destino=("d_credor",),
    ),
    _api_sof(
        Endpoint.MODALIDADES,
        lista_retorno="lstModalidades",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_modalidade",),
    ),
    _api_sof(
        Endpoint.CONTAS_RECEITA,
        lista_retorno="lstReceita",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_conta_receita",),
    ),
    _api_sof(
        Endpoint.FUNCOES,
        lista_retorno="lstFuncao",
        lista_alternativa="lstFuncoes",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_funcao",),
    ),
    _api_sof(
        Endpoint.ELEMENTOS,
        lista_retorno="lstElementos",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_elemento",),
    ),
    _api_sof(
        Endpoint.GRUPOS,
        lista_retorno="lstGrupos",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_grupo_despesa",),
    ),
    _api_sof(
        Endpoint.CATEGORIAS,
        lista_retorno="lstCategorias",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_categoria_despesa",),
    ),
    _api_sof(
        Endpoint.CREDORES_DE_CONTRATO,
        lista_retorno="lstCredoresContrato",
        lista_alternativa="lstCredores",
        parametros_obrigatorios=("anoExercicio", "codEmpresa", "codContrato"),
        paginado=False,
        chave_ano="anoExercicio",
        tabelas_destino=("d_credor", "b_contrato_credor"),
    ),
    _api_sof(
        Endpoint.SUB_ELEMENTOS,
        lista_retorno="lstSubElementos",
        parametros_obrigatorios=(
            "codCategoria",
            "codGrupo",
            "codModalidade",
            "codElemento",
            "anoExercicio",
        ),
        chave_ano="anoExercicio",
        tabelas_destino=("d_subelemento",),
    ),
    _api_sof(
        Endpoint.PROGRAMAS,
        lista_retorno="lstProgramas",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_programa",),
    ),
    _api_sof(
        Endpoint.FONTE_RECURSOS,
        lista_retorno="lstFonteRecurso",
        lista_alternativa="lstFontesRecursos",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_fonte_recurso",),
    ),
    _api_sof(
        Endpoint.PROJETOS_ATIVIDADES,
        lista_retorno="lstProjetosAtividades",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_projeto_atividade",),
    ),
    _api_sof(
        Endpoint.EMPRESAS,
        lista_retorno="lstEmpresa",
        lista_alternativa="lstEmpresas",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_empresa",),
    ),
    _api_sof(
        Endpoint.SUB_FUNCOES,
        lista_retorno="lstSubFuncoes",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_subfuncao",),
    ),
    _api_sof(
        Endpoint.ORGAOS,
        lista_retorno="lstOrgaos",
        parametros_obrigatorios=("anoExercicio",),
        chave_ano="anoExercicio",
        tabelas_destino=("d_orgao",),
    ),
    _api_sof(
        Endpoint.ITENS_DESPESA,
        lista_retorno="lstItensDespesa",
        parametros_obrigatorios=(
            "codCategoria",
            "codGrupo",
            "codModalidade",
            "codElemento",
            "codSubElemento",
            "anoExercicio",
        ),
        chave_ano="anoExercicio",
        tabelas_destino=("d_item_despesa",),
    ),
    _api_sof(
        Endpoint.UNIDADES,
        lista_retorno="lstUnidades",
        parametros_obrigatorios=("codOrgao", "anoExercicio"),
        chave_ano="anoExercicio",
        tabelas_destino=("d_unidade",),
    ),
    _api_sof(
        Endpoint.MOVIMENTO_CARTOES_DE_DESPESA,
        lista_retorno="lstConsultaMovimentoCartao",
        parametros_obrigatorios=("dataInicio", "dataFinal"),
        tabelas_destino=("f_movimento_cartao",),
    ),
    _api_sof(
        Endpoint.CARTOES_DE_DESPESAS,
        lista_retorno="lstCartoes",
        parametros_ao_menos_um=("cpfPortador", "nmPortador", "numCartao"),
        tabelas_destino=("d_cartao_despesa",),
    ),
    _api_sof(
        Endpoint.COMPROMISSOS_PAGAR,
        lista_retorno="lstCompromisso",
        parametros_obrigatorios=("anoEmpenho",),
        chave_ano="anoEmpenho",
        tabelas_destino=("f_compromisso_pagar_snapshot",),
    ),
)

ESPECIFICACOES: Final[Mapping[Endpoint, EspecificacaoEndpoint]] = MappingProxyType(
    {especificacao.endpoint: especificacao for especificacao in _ESPECIFICACOES}
)
"""Especificação de cada endpoint, somente leitura, na ordem das linhas de ``cfg_endpoint``."""
