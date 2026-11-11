"""Construtores de chave natural de cada dimensão (por exemplo, ``chave_empenho``).

Contratos (stubs): nenhum construtor está implementado e todos levantam ``NotImplementedError``.
Existe um construtor ``chave_<dimensao>`` para cada uma das 31 dimensões de ``Dimensao``, e
``CONSTRUTORES_CHAVE`` os reúne (somente leitura), na ordem de ``Dimensao``, para a conferência de
cobertura. Fonte das chaves: ``DIMENSOES[...].chave_natural`` (``domain/dimensoes.py``) e o UNIQUE
correspondente em ``referencias/ddl/dw_smdhc_v5.1.0.sql``.

Convenções
----------
- **Ordem dos valores**: ``ChaveNatural.valores`` segue a ordem de ``EspecDimensao.chave_natural``,
  coluna a coluna. Os construtores recebem os valores da fonte já normalizados por
  ``utils.parsers`` (por exemplo, o código ``8`` do órgão chega como ``"08"``).
- **Pai aninhado**: onde a coluna do UNIQUE é a ``sk_*`` de outra dimensão, o valor naquela posição
  é a ``ChaveNatural`` do pai, montada **dentro** do construtor, a partir dos mesmos argumentos e
  do **mesmo** ``ano``. Quem chama nunca passa um pai pronto, então a chave nunca mistura exercícios
  (os triggers ``trg_*_validar_ano`` do DDL exigem o pai do mesmo ano). O repositório cria o pai
  que faltar, na mesma transação e antes do COPY dos fatos.
- **Colunas ``nk_*``**: ``d_natureza_despesa`` (com o ano), ``d_contrato``, ``d_compromisso_pagar``
  e ``d_cartao_despesa`` só têm UNIQUE sobre ``nk_*``, então a chave leva o texto de ``nk_*``. Esses
  construtores montam o texto com ``|`` entre os componentes e sem preenchimento. Em ``d_dotacao``,
  ``nk_dotacao`` vem pronto da fonte. O ``nk_*`` de ``d_reserva`` e de ``d_empenho`` não aparece
  na chave: o repositório o monta com os valores dela. Os formatos de natureza, contrato,
  compromisso e cartão são **propostas a validar** (pendência do plano).
- **Referências que não entram na chave**: ``d_dotacao``, ``d_natureza_despesa``, ``d_contrato`` e
  ``d_compromisso_pagar`` têm colunas ``sk_*`` para outras dimensões (empresa, órgão, hierarquia
  da natureza e assim por diante). Elas são atributos do membro (``MembroDimensao.atributos``, com
  valor ``ChaveNatural``) e usam os construtores deste módulo com o ano da própria linha.
- **Ausente não é -1**: os construtores nunca devolvem o membro ``-1`` ("Nao Informado"). Quando
  uma chave opcional falta, o transformador não chama o construtor e grava ``None``, que vira -1
  (ou ``NULL``) na linha de destino (ver ``transformers/facts.py``).
- **Componente opcional da chave**: ``ChaveNatural.valores`` não aceita ``None``. Um componente
  ausente da chave é o texto vazio ``""``, e o repositório o grava como ``NULL`` (é o caso de
  ``d_fonte_recurso``, cujo UNIQUE usa ``NULLS NOT DISTINCT``).

Validações comuns
-----------------
Todo construtor levanta ``ErroNormalizacao`` (erro de dado: o transformador rejeita o registro com
a categoria ``CHAVE_NATURAL_INVALIDA``) quando:

- ``ano`` (ou ``ano_empenho``, ``ano_contrato``) não é ``int`` (``bool`` incluído) entre 2000 e
  2100 (``chk_*_ano``);
- um código numérico com largura canônica (empresa, órgão, unidade, função, subfunção, programa,
  projeto/atividade, categoria, grupo, modalidade, elemento e subelemento) não é um texto só de
  dígitos com pelo menos ``LARGURA_CODIGO`` dígitos e no máximo o ``n`` do CHECK ``^[0-9]{1,n}$``
  da coluna. Os construtores **não** preenchem zeros: isso é de ``utils.parsers.codigo``;
- um código inteiro (``cod_empenho``, ``cod_reserva_sof``, ``cod_contrato``) não é ``int`` positivo
  (``bool`` incluído), conforme ``chk_*_codigo``;
- um texto livre (``cod_*``, ``nk_*``) está vazio, tem espaços nas pontas ou excede o ``VARCHAR(n)``
  da coluna.

Dimensão → construtor → pai aninhado (sempre do mesmo ano)
----------------------------------------------------------
- ``d_empresa`` → ``chave_empresa`` → nenhum.
- ``d_orgao`` → ``chave_orgao`` → ``d_empresa``.
- ``d_unidade`` → ``chave_unidade`` → ``d_orgao`` (que aninha ``d_empresa``).
- ``d_funcao`` → ``chave_funcao`` → nenhum.
- ``d_subfuncao`` → ``chave_subfuncao`` → nenhum.
- ``d_programa`` → ``chave_programa`` → nenhum.
- ``d_projeto_atividade`` → ``chave_projeto_atividade`` → nenhum.
- ``d_categoria_despesa`` → ``chave_categoria_despesa`` → nenhum.
- ``d_grupo_despesa`` → ``chave_grupo_despesa`` → ``d_categoria_despesa``.
- ``d_modalidade`` → ``chave_modalidade`` → ``d_grupo_despesa``.
- ``d_elemento`` → ``chave_elemento`` → ``d_modalidade``.
- ``d_subelemento`` → ``chave_subelemento`` → ``d_elemento``.
- ``d_item_despesa`` → ``chave_item_despesa`` → ``d_subelemento``.
- ``d_natureza_despesa`` → ``chave_natureza_despesa`` → nenhum (``nk_natureza``).
- ``d_fonte_recurso`` → ``chave_fonte_recurso`` → nenhum.
- ``d_tipo_credito_orcamentario`` → ``chave_tipo_credito_orcamentario`` → nenhum.
- ``d_emenda`` → ``chave_emenda`` → nenhum.
- ``d_administracao`` → ``chave_administracao`` → nenhum.
- ``d_conta_receita`` → ``chave_conta_receita`` → nenhum.
- ``d_credor`` → ``chave_credor`` → nenhum.
- ``d_coordenacao`` → ``chave_coordenacao`` → nenhum.
- ``d_politica`` → ``chave_politica`` → nenhum.
- ``d_tipo_contrato`` → ``chave_tipo_contrato`` → nenhum.
- ``d_categoria_contrato`` → ``chave_categoria_contrato`` → nenhum.
- ``d_origem_contrato`` → ``chave_origem_contrato`` → nenhum.
- ``d_dotacao`` → ``chave_dotacao`` → nenhum (``nk_dotacao``).
- ``d_reserva`` → ``chave_reserva`` → nenhum.
- ``d_empenho`` → ``chave_empenho`` → ``d_empresa``.
- ``d_contrato`` → ``chave_contrato`` → nenhum (``nk_contrato``).
- ``d_compromisso_pagar`` → ``chave_compromisso_pagar`` → nenhum (``nk_compromisso``).
- ``d_cartao_despesa`` → ``chave_cartao_despesa`` → nenhum (``nk_cartao``).

``d_credor`` e ``d_dotacao`` são SCD2: a chave natural não leva ``versao``; a versão corrente é
resolvida pelo repositório.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao


def chave_empresa(ano: int, cod_empresa: str) -> ChaveNatural:
    """Chave de ``d_empresa``.

    UNIQUE ``uq_empresa``: ``(ano_exercicio, cod_empresa)``. A empresa é por exercício: a mesma
    ``cod_empresa`` em anos diferentes são membros diferentes.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_empresa: código da empresa, 2 dígitos (``^[0-9]{1,2}$``; canônico ``"01"``).

    Returns:
        ``valores = (ano, cod_empresa)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_empresa(2026, "01")
        → ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2026, "01"))
    """
    raise NotImplementedError


def chave_orgao(ano: int, cod_empresa: str, cod_orgao: str) -> ChaveNatural:
    """Chave de ``d_orgao``, com a empresa do mesmo ano aninhada.

    UNIQUE ``uq_orgao``: ``(ano_exercicio, sk_empresa, cod_orgao)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_empresa: código da empresa do órgão, 2 dígitos. Nos endpoints sem empresa (por exemplo
            ``/orgaos``), é a empresa do escopo da carga (``SMDHC_ESCOPO_EMPRESA``).
        cod_orgao: código do órgão, 2 dígitos (canônico ``"08"``).

    Returns:
        ``valores = (ano, chave_empresa(ano, cod_empresa), cod_orgao)``. Pai aninhado:
        ``d_empresa`` do **mesmo** ``ano`` (``trg_orgao_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_orgao(2026, "01", "08")
        → ChaveNatural(
              dimensao=Dimensao.ORGAO,
              valores=(
                  2026,
                  ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2026, "01")),
                  "08",
              ),
          )
    """
    raise NotImplementedError


def chave_unidade(ano: int, cod_empresa: str, cod_orgao: str, cod_unidade: str) -> ChaveNatural:
    """Chave de ``d_unidade``, com o órgão do mesmo ano aninhado (e, nele, a empresa).

    UNIQUE ``uq_unidade``: ``(ano_exercicio, sk_orgao, cod_unidade)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_empresa: código da empresa do órgão, 2 dígitos.
        cod_orgao: código do órgão da unidade, 2 dígitos. Em ``/unidades`` vem do parâmetro
            ``codOrgao``.
        cod_unidade: código da unidade orçamentária, 2 dígitos.

    Returns:
        ``valores = (ano, chave_orgao(ano, cod_empresa, cod_orgao), cod_unidade)``. Pai aninhado:
        ``d_orgao`` do **mesmo** ``ano`` (``trg_unidade_validar_ano``), que por sua vez aninha a
        ``d_empresa``.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_unidade(2026, "01", "08", "10")
        → ChaveNatural(
              dimensao=Dimensao.UNIDADE,
              valores=(2026, chave_orgao(2026, "01", "08"), "10"),
          )
    """
    raise NotImplementedError


def chave_funcao(ano: int, cod_funcao: str) -> ChaveNatural:
    """Chave de ``d_funcao``.

    UNIQUE ``uq_funcao``: ``(ano_exercicio, cod_funcao)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_funcao: código da função de governo, 2 dígitos (``^[0-9]{1,2}$``; canônico ``"08"``).

    Returns:
        ``valores = (ano, cod_funcao)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_funcao(2026, "08")
        → ChaveNatural(dimensao=Dimensao.FUNCAO, valores=(2026, "08"))
    """
    raise NotImplementedError


def chave_subfuncao(ano: int, cod_subfuncao: str) -> ChaveNatural:
    """Chave de ``d_subfuncao``.

    UNIQUE ``uq_subfuncao``: ``(ano_exercicio, cod_subfuncao)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_subfuncao: código da subfunção, 3 dígitos (``^[0-9]{1,3}$``; canônico ``"241"``).

    Returns:
        ``valores = (ano, cod_subfuncao)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_subfuncao(2026, "241")
        → ChaveNatural(dimensao=Dimensao.SUBFUNCAO, valores=(2026, "241"))
    """
    raise NotImplementedError


def chave_programa(ano: int, cod_programa: str) -> ChaveNatural:
    """Chave de ``d_programa``.

    UNIQUE ``uq_programa``: ``(ano_exercicio, cod_programa)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_programa: código do programa, 4 dígitos (``^[0-9]{1,4}$``; canônico ``"3024"``).

    Returns:
        ``valores = (ano, cod_programa)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_programa(2026, "3024")
        → ChaveNatural(dimensao=Dimensao.PROGRAMA, valores=(2026, "3024"))
    """
    raise NotImplementedError


def chave_projeto_atividade(ano: int, cod_projeto_atividade: str) -> ChaveNatural:
    """Chave de ``d_projeto_atividade``.

    UNIQUE ``uq_projeto_atividade``: ``(ano_exercicio, cod_projeto_atividade)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_projeto_atividade: código do projeto/atividade, 4 dígitos (``^[0-9]{1,4}$``; canônico
            ``"2100"``). É o código de 4 dígitos da ação, não o tipo (``tipo_pa`` é atributo).

    Returns:
        ``valores = (ano, cod_projeto_atividade)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_projeto_atividade(2026, "2100")
        → ChaveNatural(dimensao=Dimensao.PROJETO_ATIVIDADE, valores=(2026, "2100"))
    """
    raise NotImplementedError


def chave_categoria_despesa(ano: int, cod_categoria: str) -> ChaveNatural:
    """Chave de ``d_categoria_despesa`` (raiz da hierarquia da natureza de despesa).

    UNIQUE ``uq_categoria``: ``(ano_exercicio, cod_categoria)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria econômica, 1 dígito (``^[0-9]{1,2}$``; canônico
            ``"3"``).

    Returns:
        ``valores = (ano, cod_categoria)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_categoria_despesa(2026, "3")
        → ChaveNatural(dimensao=Dimensao.CATEGORIA_DESPESA, valores=(2026, "3"))
    """
    raise NotImplementedError


def chave_grupo_despesa(ano: int, cod_categoria: str, cod_grupo: str) -> ChaveNatural:
    """Chave de ``d_grupo_despesa``, com a categoria do mesmo ano aninhada.

    UNIQUE ``uq_grupo``: ``(ano_exercicio, sk_categoria_despesa, cod_grupo)``. O código do grupo
    só é único dentro da categoria.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria do grupo, 1 dígito.
        cod_grupo: código do grupo de despesa, 1 dígito (``^[0-9]{1,2}$``; canônico ``"3"``).

    Returns:
        ``valores = (ano, chave_categoria_despesa(ano, cod_categoria), cod_grupo)``. Pai aninhado:
        ``d_categoria_despesa`` do **mesmo** ``ano`` (``trg_grupo_despesa_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_grupo_despesa(2026, "3", "3")
        → ChaveNatural(
              dimensao=Dimensao.GRUPO_DESPESA,
              valores=(2026, chave_categoria_despesa(2026, "3"), "3"),
          )
    """
    raise NotImplementedError


def chave_modalidade(
    ano: int, cod_categoria: str, cod_grupo: str, cod_modalidade: str
) -> ChaveNatural:
    """Chave de ``d_modalidade``, com o grupo do mesmo ano aninhado (e, nele, a categoria).

    UNIQUE ``uq_modalidade``: ``(ano_exercicio, sk_grupo_despesa, cod_modalidade)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria, 1 dígito.
        cod_grupo: código do grupo, 1 dígito.
        cod_modalidade: código da modalidade de aplicação, 2 dígitos (canônico ``"90"``).

    Returns:
        ``valores = (ano, chave_grupo_despesa(ano, cod_categoria, cod_grupo), cod_modalidade)``.
        Pai aninhado: ``d_grupo_despesa`` do **mesmo** ``ano`` (``trg_modalidade_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_modalidade(2026, "3", "3", "90")
        → ChaveNatural(
              dimensao=Dimensao.MODALIDADE,
              valores=(2026, chave_grupo_despesa(2026, "3", "3"), "90"),
          )
    """
    raise NotImplementedError


def chave_elemento(
    ano: int, cod_categoria: str, cod_grupo: str, cod_modalidade: str, cod_elemento: str
) -> ChaveNatural:
    """Chave de ``d_elemento``, com a modalidade do mesmo ano aninhada (e, nela, a hierarquia).

    UNIQUE ``uq_elemento``: ``(ano_exercicio, sk_modalidade, cod_elemento)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria, 1 dígito.
        cod_grupo: código do grupo, 1 dígito.
        cod_modalidade: código da modalidade, 2 dígitos.
        cod_elemento: código do elemento de despesa, 2 dígitos (canônico ``"39"``).

    Returns:
        ``valores = (ano, chave_modalidade(ano, cod_categoria, cod_grupo, cod_modalidade),
        cod_elemento)``. Pai aninhado: ``d_modalidade`` do **mesmo** ``ano``
        (``trg_elemento_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_elemento(2026, "3", "3", "90", "39")
        → ChaveNatural(
              dimensao=Dimensao.ELEMENTO,
              valores=(2026, chave_modalidade(2026, "3", "3", "90"), "39"),
          )
    """
    raise NotImplementedError


def chave_subelemento(
    ano: int,
    cod_categoria: str,
    cod_grupo: str,
    cod_modalidade: str,
    cod_elemento: str,
    cod_subelemento: str,
) -> ChaveNatural:
    """Chave de ``d_subelemento``, com o elemento do mesmo ano aninhado (e, nele, a hierarquia).

    UNIQUE ``uq_subelemento``: ``(ano_exercicio, sk_elemento, cod_subelemento)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria, 1 dígito.
        cod_grupo: código do grupo, 1 dígito.
        cod_modalidade: código da modalidade, 2 dígitos.
        cod_elemento: código do elemento, 2 dígitos.
        cod_subelemento: código do subelemento, 2 dígitos (``^[0-9]{1,4}$``; canônico ``"00"``).

    Returns:
        ``valores = (ano, chave_elemento(ano, cod_categoria, cod_grupo, cod_modalidade,
        cod_elemento), cod_subelemento)``. Pai aninhado: ``d_elemento`` do **mesmo** ``ano``
        (``trg_subelemento_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_subelemento(2026, "3", "3", "90", "39", "00")
        → ChaveNatural(
              dimensao=Dimensao.SUBELEMENTO,
              valores=(2026, chave_elemento(2026, "3", "3", "90", "39"), "00"),
          )
    """
    raise NotImplementedError


def chave_item_despesa(
    ano: int,
    cod_categoria: str,
    cod_grupo: str,
    cod_modalidade: str,
    cod_elemento: str,
    cod_subelemento: str,
    cod_item_despesa: str,
) -> ChaveNatural:
    """Chave de ``d_item_despesa``, com o subelemento do mesmo ano aninhado (e, nele, a hierarquia).

    UNIQUE ``uq_item_despesa``: ``(ano_exercicio, sk_subelemento, cod_item_despesa)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_categoria: código da categoria, 1 dígito.
        cod_grupo: código do grupo, 1 dígito.
        cod_modalidade: código da modalidade, 2 dígitos.
        cod_elemento: código do elemento, 2 dígitos.
        cod_subelemento: código do subelemento, 2 dígitos.
        cod_item_despesa: código do item de despesa (``CodigoItemDespesa``: só dígitos, até 20).
            A forma canônica depende das respostas reais da API-SOF (String(2) em ``/empenhos`` e
            inteiro em ``/itensDespesa``) e está em aberto em ``utils.parsers.item_despesa``.

    Returns:
        ``valores = (ano, chave_subelemento(ano, cod_categoria, cod_grupo, cod_modalidade,
        cod_elemento, cod_subelemento), cod_item_despesa)``. Pai aninhado: ``d_subelemento`` do
        **mesmo** ``ano`` (``trg_item_despesa_validar_ano``).

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns" (``cod_item_despesa``
            fora de ``^[0-9]+$`` ou com mais de 20 caracteres).

    Exemplos (entrada → saída)::

        chave_item_despesa(2026, "3", "3", "90", "39", "00", "1")
        → ChaveNatural(
              dimensao=Dimensao.ITEM_DESPESA,
              valores=(2026, chave_subelemento(2026, "3", "3", "90", "39", "00"), "1"),
          )
    """
    raise NotImplementedError


def chave_natureza_despesa(ano: int, cod_cta_desp_sof: str) -> ChaveNatural:
    """Chave de ``d_natureza_despesa``: a conta de despesa do exercício.

    UNIQUE ``uq_natureza``: ``(ano_exercicio, nk_natureza)``. **Proposta a validar**: o texto de
    ``nk_natureza`` é o próprio ``cod_cta_desp_sof`` (sem item de despesa na chave). Não há pai
    aninhado: as colunas ``sk_categoria_despesa``, ``sk_grupo_despesa``, ``sk_modalidade``,
    ``sk_elemento``, ``sk_subelemento`` e ``sk_item_despesa`` são atributos do membro. O
    transformador os deriva da conta e dos campos do registro e usa os construtores da hierarquia
    (``chave_categoria_despesa`` a ``chave_item_despesa``) no **mesmo** ``ano``
    (``trg_natureza_despesa_validar_ano``).

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_cta_desp_sof: conta de despesa SOF (``CodigoContaDespesa``: 6 a 8 dígitos, sem
            preenchimento; ``chk_nat_codigo_sof``), como devolvida por
            ``utils.parsers.conta_despesa``.

    Returns:
        ``valores = (ano, cod_cta_desp_sof)``. Sem pai aninhado na chave.

    Raises:
        ErroNormalizacao: ``cod_cta_desp_sof`` fora de ``^[0-9]{6,8}$``; ``ano`` inválido.

    Exemplos (entrada → saída)::

        chave_natureza_despesa(2026, "33903900")
        → ChaveNatural(dimensao=Dimensao.NATUREZA_DESPESA, valores=(2026, "33903900"))
    """
    raise NotImplementedError


def chave_fonte_recurso(
    ano: int,
    cod_fonte_recurso: str,
    *,
    cod_exercicio_fonte: str | None = None,
    cod_referencia: str | None = None,
    cod_destinacao_recurso: str | None = None,
    cod_vinculacao_recurso: str | None = None,
    cod_vinculacao_pmsp: str | None = None,
    cod_reduzido_fonte: str | None = None,
) -> ChaveNatural:
    """Chave de ``d_fonte_recurso``.

    UNIQUE ``uq_fonte_recurso`` (``NULLS NOT DISTINCT``): ``(ano_exercicio, cod_fonte_recurso,
    cod_exercicio_fonte, cod_referencia, cod_destinacao_recurso, cod_vinculacao_recurso,
    cod_vinculacao_pmsp, cod_reduzido_fonte)``. Os seis últimos componentes são opcionais.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_fonte_recurso: código da fonte (``CodigoFonteRecurso``, até 30 caracteres), como
            devolvido por ``utils.parsers.fonte_recurso``: curto (``"08"``) ou estruturado
            (``"00.1.500.9001"``).
        cod_exercicio_fonte: exercício da fonte (``COD_EX_FONT_REC``), até 10 caracteres.
        cod_referencia: código de referência da fonte, até 10 caracteres.
        cod_destinacao_recurso: destinação do recurso (``COD_DSTN_REC``), até 10 caracteres.
        cod_vinculacao_recurso: vinculação do recurso, até 10 caracteres.
        cod_vinculacao_pmsp: vinculação PMSP (``COD_VINC_REC_PMSP``), até 10 caracteres.
        cod_reduzido_fonte: código reduzido da fonte, até 10 caracteres.

    Returns:
        ``valores = (ano, cod_fonte_recurso, cod_exercicio_fonte, cod_referencia,
        cod_destinacao_recurso, cod_vinculacao_recurso, cod_vinculacao_pmsp, cod_reduzido_fonte)``,
        sempre com 8 valores. ``None`` (ou ``""``) em um componente opcional vira ``""`` na tupla,
        e o repositório o grava como ``NULL``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns" (``cod_fonte_recurso``
            fora de ``^[0-9]+(\\.[0-9]+)*$``).

    Pendência (plano, Ajuste 1): o mesmo recurso chega curto, com colunas separadas, nas dotações
    (``COD_FONT_REC: 8``) e estruturado em empenhos e reservas (``"00.1.500.9001"``). Enquanto a
    decomposição da forma estruturada não for decidida, os dois formatos geram membros distintos.

    Exemplos (entrada → saída)::

        chave_fonte_recurso(2026, "08")
        → ChaveNatural(
              dimensao=Dimensao.FONTE_RECURSO,
              valores=(2026, "08", "", "", "", "", "", ""),
          )
        chave_fonte_recurso(2026, "08", cod_exercicio_fonte="0", cod_destinacao_recurso="1")
        → ChaveNatural(
              dimensao=Dimensao.FONTE_RECURSO,
              valores=(2026, "08", "0", "", "1", "", "", ""),
          )
        chave_fonte_recurso(2026, "00.1.500.9001")
        → ChaveNatural(
              dimensao=Dimensao.FONTE_RECURSO,
              valores=(2026, "00.1.500.9001", "", "", "", "", "", ""),
          )
    """
    raise NotImplementedError


def chave_tipo_credito_orcamentario(ano: int, cod_tipo_credito_orcamentario: str) -> ChaveNatural:
    """Chave de ``d_tipo_credito_orcamentario``.

    UNIQUE ``uq_tipo_credito``: ``(ano_exercicio, cod_tipo_credito_orcamentario)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_tipo_credito_orcamentario: código do tipo de crédito (``VARCHAR(10)``), como texto
            (nas dotações vem de ``COD_TIP_CRED_ORCM``, inteiro; sem preenchimento de zeros).

    Returns:
        ``valores = (ano, cod_tipo_credito_orcamentario)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_tipo_credito_orcamentario(2026, "1")
        → ChaveNatural(
              dimensao=Dimensao.TIPO_CREDITO_ORCAMENTARIO,
              valores=(2026, "1"),
          )
    """
    raise NotImplementedError


def chave_emenda(ano: int, cod_emenda: str) -> ChaveNatural:
    """Chave de ``d_emenda``.

    UNIQUE ``uq_emenda``: ``(ano_exercicio, cod_emenda)``. De onde vem ``cod_emenda`` ainda não
    foi definido (ver ``utils.emendas``); o construtor só fixa a forma da chave.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_emenda: código da emenda (``VARCHAR(40)``).

    Returns:
        ``valores = (ano, cod_emenda)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_emenda(2026, "EM-0001")
        → ChaveNatural(dimensao=Dimensao.EMENDA, valores=(2026, "EM-0001"))
    """
    raise NotImplementedError


def chave_administracao(cod_administracao: str) -> ChaveNatural:
    """Chave de ``d_administracao``.

    UNIQUE (coluna ``cod_administracao``). A dimensão não é por exercício. Nenhuma fonte em
    escopo na fase 1 a alimenta (``d_dotacao.sk_administracao`` fica em -1); o construtor existe
    para a cobertura das 31 dimensões.

    Args:
        cod_administracao: código da administração (``VARCHAR(40)``).

    Returns:
        ``valores = (cod_administracao,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_administracao("DIRETA")
        → ChaveNatural(dimensao=Dimensao.ADMINISTRACAO, valores=("DIRETA",))
    """
    raise NotImplementedError


def chave_conta_receita(ano: int, cod_receita: str) -> ChaveNatural:
    """Chave de ``d_conta_receita``.

    UNIQUE ``uq_conta_receita``: ``(ano_exercicio, cod_receita)``.

    Args:
        ano: exercício (``ano_exercicio``), de 2000 a 2100.
        cod_receita: código da conta de receita (``VARCHAR(30)``; ``codReceita`` de
            ``/contasReceita`` é texto de até 12 caracteres).

    Returns:
        ``valores = (ano, cod_receita)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_conta_receita(2026, "111250")
        → ChaveNatural(dimensao=Dimensao.CONTA_RECEITA, valores=(2026, "111250"))
    """
    raise NotImplementedError


def chave_credor(num_cpf_cnpj: str) -> ChaveNatural:
    """Chave de ``d_credor`` (SCD2): o documento do credor, sem a versão.

    UNIQUE ``uq_credor_versao`` sem ``versao`` (igual ao índice parcial ``uq_credor_ativo``): a
    chave identifica o credor, e o repositório resolve a versão corrente. A dimensão não é por
    exercício.

    Args:
        num_cpf_cnpj: CPF (11 dígitos) ou CNPJ (14 dígitos), só dígitos, como devolvido por
            ``utils.parsers.documento`` (``chk_credor_documento``). O CPF é dado pessoal, mas já é
            a chave da dimensão no DDL; nunca entra em ``nk_*`` de outra dimensão.

    Returns:
        ``valores = (num_cpf_cnpj,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: documento fora de ``^([0-9]{11}|[0-9]{14})$``.

    Exemplos (entrada → saída)::

        chave_credor("12345678000195")
        → ChaveNatural(dimensao=Dimensao.CREDOR, valores=("12345678000195",))
    """
    raise NotImplementedError


def chave_coordenacao(cod_coordenacao: str) -> ChaveNatural:
    """Chave de ``d_coordenacao``.

    UNIQUE (coluna ``cod_coordenacao``). A dimensão não é por exercício. Nenhum endpoint em
    escopo na fase 1 a alimenta; o construtor existe para a cobertura das 31 dimensões.

    Args:
        cod_coordenacao: código da coordenação (``VARCHAR(30)``).

    Returns:
        ``valores = (cod_coordenacao,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_coordenacao("COORD-01")
        → ChaveNatural(dimensao=Dimensao.COORDENACAO, valores=("COORD-01",))
    """
    raise NotImplementedError


def chave_politica(cod_politica: str) -> ChaveNatural:
    """Chave de ``d_politica``.

    UNIQUE (coluna ``cod_politica``). A dimensão não é por exercício. Nenhum endpoint em escopo
    na fase 1 a alimenta; o construtor existe para a cobertura das 31 dimensões.

    Args:
        cod_politica: código da política (``VARCHAR(60)``).

    Returns:
        ``valores = (cod_politica,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_politica("POL-01")
        → ChaveNatural(dimensao=Dimensao.POLITICA, valores=("POL-01",))
    """
    raise NotImplementedError


def chave_tipo_contrato(cod_tipo_contrato: str) -> ChaveNatural:
    """Chave de ``d_tipo_contrato``.

    UNIQUE (coluna ``cod_tipo_contrato``). A dimensão não é por exercício.

    Args:
        cod_tipo_contrato: código do tipo de contrato (``VARCHAR(60)``). Em ``/contratos`` o
            candidato é ``codTipoContratacao`` (inteiro), convertido para texto sem preenchimento.

    Returns:
        ``valores = (cod_tipo_contrato,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_tipo_contrato("3")
        → ChaveNatural(dimensao=Dimensao.TIPO_CONTRATO, valores=("3",))
    """
    raise NotImplementedError


def chave_categoria_contrato(cod_categoria_contrato: str) -> ChaveNatural:
    """Chave de ``d_categoria_contrato``.

    UNIQUE (coluna ``cod_categoria_contrato``). A dimensão não é por exercício. Nenhum endpoint
    em escopo na fase 1 a alimenta; o construtor existe para a cobertura das 31 dimensões.

    Args:
        cod_categoria_contrato: código da categoria do contrato (``VARCHAR(80)``).

    Returns:
        ``valores = (cod_categoria_contrato,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_categoria_contrato("SERVICOS")
        → ChaveNatural(dimensao=Dimensao.CATEGORIA_CONTRATO, valores=("SERVICOS",))
    """
    raise NotImplementedError


def chave_origem_contrato(cod_origem_contrato: str) -> ChaveNatural:
    """Chave de ``d_origem_contrato``.

    UNIQUE (coluna ``cod_origem_contrato``). A dimensão não é por exercício. Nenhum endpoint em
    escopo na fase 1 a alimenta; o construtor existe para a cobertura das 31 dimensões.

    Args:
        cod_origem_contrato: código da origem do contrato (``VARCHAR(80)``).

    Returns:
        ``valores = (cod_origem_contrato,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_origem_contrato("LICITACAO")
        → ChaveNatural(dimensao=Dimensao.ORIGEM_CONTRATO, valores=("LICITACAO",))
    """
    raise NotImplementedError


def chave_dotacao(ano: int, nk_dotacao: str) -> ChaveNatural:
    """Chave de ``d_dotacao`` (SCD2): o exercício e o ``nk_dotacao``, sem a versão.

    UNIQUE ``uq_dotacao_versao`` sem ``versao`` (igual ao índice parcial ``uq_dotacao_ativa``). O
    ``nk_dotacao`` é a ``DOTACAO_FORMATADA`` do painel: as reservas trazem só ela, então é o que
    liga a reserva à dotação. Não há pai aninhado: empresa, órgão, unidade, natureza e as demais
    ``sk_*`` são atributos do membro, com os construtores deste módulo no **mesmo** ``ano``
    (``trg_dotacao_validar_ano``).

    Args:
        ano: exercício da dotação (``ano_exercicio``), de 2000 a 2100.
        nk_dotacao: ``DOTACAO_FORMATADA`` como veio (``VARCHAR(240)``), sem alteração.

    Returns:
        ``valores = (ano, nk_dotacao)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: ``nk_dotacao`` vazio, com espaços nas pontas ou com mais de 240
            caracteres; ``ano`` inválido.

    Exemplos (entrada → saída)::

        chave_dotacao(2026, "99.99.99.999.9999.9.999.33903900.00.0.008.9001.0")
        → ChaveNatural(
              dimensao=Dimensao.DOTACAO,
              valores=(2026, "99.99.99.999.9999.9.999.33903900.00.0.008.9001.0"),
          )
    """
    raise NotImplementedError


def chave_reserva(ano: int, cod_reserva_sof: int) -> ChaveNatural:
    """Chave de ``d_reserva``.

    UNIQUE ``uq_reserva_natural``: ``(ano_reserva, cod_reserva_sof)``. ``nk_reserva``
    (``VARCHAR(120) NOT NULL UNIQUE``) é montado pelo repositório com estes dois valores, de modo
    que o membro inferido e a reserva real caiam na mesma linha. Em ``f_reserva_snapshot``, a FK
    ``fk_fres_reserva_ano`` exige que o ``ano_referencia`` do fato seja o ``ano_reserva``.

    Args:
        ano: ano da reserva (``ano_reserva``), de 2000 a 2100 (``ANO_RESV`` no painel).
        cod_reserva_sof: código da reserva (``COD_RESV_DOTA_SOF`` no painel), inteiro positivo
            (``chk_reserva_codigo``).

    Returns:
        ``valores = (ano, cod_reserva_sof)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: ``cod_reserva_sof <= 0`` ou não inteiro; ``ano`` inválido.

    Exemplos (entrada → saída)::

        chave_reserva(2026, 4521)
        → ChaveNatural(dimensao=Dimensao.RESERVA, valores=(2026, 4521))
    """
    raise NotImplementedError


def chave_empenho(ano: int, cod_empresa: str, cod_empenho: int) -> ChaveNatural:
    """Chave de ``d_empenho``, com a empresa do **mesmo** ``ano`` aninhada (Ajuste 2).

    UNIQUE ``uq_empenho_natural``: ``(ano_empenho, sk_empresa, cod_empenho)``. ``nk_empenho``
    (``VARCHAR(120) NOT NULL UNIQUE``) é montado pelo repositório com os mesmos três valores
    (``ano``, ``cod_empresa`` da chave aninhada e ``cod_empenho``). Por isso o membro inferido
    (``inferido=True``, só a chave, produzido a partir de uma liquidação ou de um compromisso) e o
    empenho real (``/empenhos`` ou ``PAINEL_EMPENHOS``) caem na **mesma** linha de ``d_empenho``,
    e o real completa os atributos sem que o inferido os sobrescreva.

    O ``ano`` é o do empenho, não o da carga: um empenho de 2024 carregado em 2026 (restos a pagar)
    aninha a ``d_empresa`` de 2024, que o repositório infere se faltar (``trg_empenho_validar_ano``
    exige a empresa do ano do empenho).

    ``d_compromisso_pagar.sk_empenho`` usa este mesmo construtor, com o ano e o número do empenho
    do compromisso.

    Args:
        ano: ano do empenho (``ano_empenho``), de 2000 a 2100. Em ``/liquidacoes`` vem do parâmetro
            ``anoEmpenho``; no JSON do painel, de ``ANO_EPH``.
        cod_empresa: código da empresa do empenho, 2 dígitos. Em ``/liquidacoes`` vem do parâmetro
            ``codEmpresa``; no JSON do painel, de ``SMDHC_ESCOPO_EMPRESA`` (o arquivo só traz o id
            interno ``COD_IDT_EMP_SOF``).
        cod_empenho: número do empenho (``cod_empenho``), inteiro positivo
            (``chk_empenho_codigo``). Em ``/liquidacoes`` vem de ``codEmpenho``; no painel, de
            ``COD_EPH``.

    Returns:
        ``valores = (ano, chave_empresa(ano, cod_empresa), cod_empenho)``. Pai aninhado:
        ``d_empresa`` do **mesmo** ``ano``.

    Raises:
        ErroNormalizacao: ``ano`` fora de 2000 a 2100; ``cod_empenho <= 0`` ou não inteiro;
            ``cod_empresa`` fora das regras de "Validações comuns". Quem chama decide antes se o
            valor está **ausente** (``None`` ou ``""``): nesse caso não chama o construtor e
            grava ``sk_empenho = None``. Valor presente e inválido é rejeitado, não vira -1.

    Exemplos (entrada → saída)::

        chave_empenho(2024, "01", 1234)
        → ChaveNatural(
              dimensao=Dimensao.EMPENHO,
              valores=(
                  2024,
                  ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2024, "01")),
                  1234,
              ),
          )
        chave_empenho(2024, "01", 0) → ErroNormalizacao
        chave_empenho(1999, "01", 1234) → ErroNormalizacao
    """
    raise NotImplementedError


def chave_contrato(ano_contrato: int, cod_empresa: str, cod_contrato: int) -> ChaveNatural:
    """Chave de ``d_contrato``: o ``nk_contrato`` montado com ano, empresa e código SOF.

    O UNIQUE de ``DIMENSOES`` é só ``nk_contrato`` (``VARCHAR(180) NOT NULL UNIQUE``), então a chave
    tem um único valor e **não aninha** a ``d_empresa``. **Proposta a validar**: o texto espelha o
    índice parcial ``uq_contrato_sof`` (``ano_contrato``, ``sk_empresa``, ``cod_contrato_sof``) e
    é ``f"{ano_contrato}|{cod_empresa}|{cod_contrato}"``, para que o contrato inferido (por
    exemplo, a partir dos parâmetros de ``/credoresDeContrato``) e o real (``/contratos``) caiam na
    mesma linha. A empresa e o órgão do mesmo ano vão como atributos ``sk_empresa`` e ``sk_orgao``
    do membro, com ``chave_empresa(ano_contrato, ...)`` e ``chave_orgao(ano_contrato, ...)``
    (``trg_contrato_validar_ano``).

    Args:
        ano_contrato: ano do contrato (``ano_contrato``), de 2000 a 2100. Em ``/credoresDeContrato``
            vem do parâmetro ``anoExercicio``.
        cod_empresa: código da empresa do contrato, 2 dígitos (``codEmpresa``).
        cod_contrato: código do contrato no SOF (``codContrato``), inteiro positivo.

    Returns:
        ``valores = (f"{ano_contrato}|{cod_empresa}|{cod_contrato}",)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: ``ano_contrato`` fora de 2000 a 2100; ``cod_contrato <= 0`` ou não
            inteiro; ``cod_empresa`` fora das regras de "Validações comuns".

    Exemplos (entrada → saída)::

        chave_contrato(2024, "01", 123)
        → ChaveNatural(dimensao=Dimensao.CONTRATO, valores=("2024|01|123",))
    """
    raise NotImplementedError


def chave_compromisso_pagar(
    ano_empenho: int,
    cod_empresa: str,
    cod_empenho: int,
    *,
    numero_documento: int | None = None,
    ano_nlp: int | None = None,
    nr_nlp: int | None = None,
) -> ChaveNatural:
    """Chave de ``d_compromisso_pagar``: o ``nk_compromisso`` do documento ou da NLP do empenho.

    O UNIQUE de ``DIMENSOES`` é só ``nk_compromisso`` (``VARCHAR(240) NOT NULL UNIQUE``), então a
    chave tem um único valor e **não aninha** o empenho. **Proposta a validar**: o texto é
    ``f"{ano_empenho}|{cod_empresa}|{cod_empenho}|{numero_documento}|{ano_nlp}|{nr_nlp}"``, com
    ``""`` no lugar do que faltar. O empenho do compromisso vai como atributo ``sk_empenho`` do
    membro, com ``chave_empenho(ano_empenho, cod_empresa, cod_empenho)`` (mesmo construtor das
    liquidações, com a regra do Ajuste 2), e ``sk_empresa``, ``sk_orgao`` e ``sk_unidade`` com os
    construtores do mesmo ``ano_empenho`` (``trg_compromisso_validar_ano``).

    Args:
        ano_empenho: ano do empenho (``anoEmpenho``), de 2000 a 2100.
        cod_empresa: código da empresa (``codigoEmpresa``, inteiro na fonte, normalizado para 2
            dígitos).
        cod_empenho: número do empenho (``numeroEmpenho``), inteiro positivo.
        numero_documento: número do documento do compromisso (``numeroDocumento``), se houver.
        ano_nlp: ano da nota de liquidação e pagamento (``anoNLP``), de 2000 a 2100, se houver.
        nr_nlp: número da NLP (``nrNLP``), inteiro positivo, se houver.

    Returns:
        ``valores = (nk_compromisso,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: argumento fora das regras de "Validações comuns"; ``numero_documento``
            e ``nr_nlp`` ausentes ao mesmo tempo (o compromisso não seria identificável); texto
            com mais de 240 caracteres.

    Exemplos (entrada → saída)::

        chave_compromisso_pagar(2024, "01", 1234, numero_documento=567)
        → ChaveNatural(
              dimensao=Dimensao.COMPROMISSO_PAGAR,
              valores=("2024|01|1234|567||",),
          )
        chave_compromisso_pagar(2024, "01", 1234, ano_nlp=2024, nr_nlp=89)
        → ChaveNatural(
              dimensao=Dimensao.COMPROMISSO_PAGAR,
              valores=("2024|01|1234||2024|89",),
          )
    """
    raise NotImplementedError


def chave_cartao_despesa(
    nome_portador: str,
    cod_convenio: str | None,
    nome_unidade_faturamento: str | None,
    cnpj_estabelecimento: str | None,
) -> ChaveNatural:
    """Chave de ``d_cartao_despesa``: o ``nk_cartao`` montado com os campos comuns às duas fontes.

    O UNIQUE de ``DIMENSOES`` é só ``nk_cartao`` (``VARCHAR(180) NOT NULL UNIQUE``), então a chave
    tem um único valor. **Proposta a validar**: ``/cartoesDeDespesas`` e
    ``/movimentoCartoesDeDespesa`` não trazem o número do cartão nem o CPF; os campos que as duas
    respostas têm em comum são o portador, o convênio, a unidade de faturamento e o CNPJ do
    estabelecimento. O texto é
    ``f"{nome_portador}|{cod_convenio}|{nome_unidade_faturamento}|{cnpj_estabelecimento}"``, com
    ``""`` no lugar do que faltar, para que o movimento ache o cartão (coluna ``sk_cartao_despesa``
    de ``f_movimento_cartao``). O CPF nunca entra na chave; ``hash_cpf_portador`` é atributo e vem
    de ``utils.hashes.hmac_documento``.

    Args:
        nome_portador: nome do portador (``nmPortador``). Dado pessoal, já gravado em
            ``nome_portador``; obrigatório.
        cod_convenio: código do convênio (``codConvenio``), se houver.
        nome_unidade_faturamento: unidade de faturamento (``nmUnidadeFaturamento``), se houver.
        cnpj_estabelecimento: CNPJ do estabelecimento (``cnpjEstabelecimento``), 14 dígitos, se
            houver.

    Returns:
        ``valores = (nk_cartao,)``. Sem pai aninhado.

    Raises:
        ErroNormalizacao: ``nome_portador`` vazio; ``cnpj_estabelecimento`` fora de
            ``^[0-9]{14}$``; texto com mais de 180 caracteres.

    Exemplos (entrada → saída)::

        chave_cartao_despesa("PORTADOR EXEMPLO", "123", "UNIDADE EXEMPLO", "12345678000195")
        → ChaveNatural(
              dimensao=Dimensao.CARTAO_DESPESA,
              valores=("PORTADOR EXEMPLO|123|UNIDADE EXEMPLO|12345678000195",),
          )
        chave_cartao_despesa("PORTADOR EXEMPLO", None, None, None)
        → ChaveNatural(dimensao=Dimensao.CARTAO_DESPESA, valores=("PORTADOR EXEMPLO|||",))
    """
    raise NotImplementedError


CONSTRUTORES_CHAVE: Final[Mapping[Dimensao, Callable[..., ChaveNatural]]] = MappingProxyType(
    {
        Dimensao.EMPRESA: chave_empresa,
        Dimensao.ORGAO: chave_orgao,
        Dimensao.UNIDADE: chave_unidade,
        Dimensao.FUNCAO: chave_funcao,
        Dimensao.SUBFUNCAO: chave_subfuncao,
        Dimensao.PROGRAMA: chave_programa,
        Dimensao.PROJETO_ATIVIDADE: chave_projeto_atividade,
        Dimensao.CATEGORIA_DESPESA: chave_categoria_despesa,
        Dimensao.GRUPO_DESPESA: chave_grupo_despesa,
        Dimensao.MODALIDADE: chave_modalidade,
        Dimensao.ELEMENTO: chave_elemento,
        Dimensao.SUBELEMENTO: chave_subelemento,
        Dimensao.ITEM_DESPESA: chave_item_despesa,
        Dimensao.NATUREZA_DESPESA: chave_natureza_despesa,
        Dimensao.FONTE_RECURSO: chave_fonte_recurso,
        Dimensao.TIPO_CREDITO_ORCAMENTARIO: chave_tipo_credito_orcamentario,
        Dimensao.EMENDA: chave_emenda,
        Dimensao.ADMINISTRACAO: chave_administracao,
        Dimensao.CONTA_RECEITA: chave_conta_receita,
        Dimensao.CREDOR: chave_credor,
        Dimensao.COORDENACAO: chave_coordenacao,
        Dimensao.POLITICA: chave_politica,
        Dimensao.TIPO_CONTRATO: chave_tipo_contrato,
        Dimensao.CATEGORIA_CONTRATO: chave_categoria_contrato,
        Dimensao.ORIGEM_CONTRATO: chave_origem_contrato,
        Dimensao.DOTACAO: chave_dotacao,
        Dimensao.RESERVA: chave_reserva,
        Dimensao.EMPENHO: chave_empenho,
        Dimensao.CONTRATO: chave_contrato,
        Dimensao.COMPROMISSO_PAGAR: chave_compromisso_pagar,
        Dimensao.CARTAO_DESPESA: chave_cartao_despesa,
    }
)
"""Construtor de chave de cada dimensão, somente leitura, na ordem de ``Dimensao``.

Os construtores têm assinaturas diferentes (os argumentos dependem da dimensão), por isso o tipo é
``Callable[..., ChaveNatural]``. O registro serve à conferência de cobertura: tem exatamente as 31
chaves de ``Dimensao``.
"""
