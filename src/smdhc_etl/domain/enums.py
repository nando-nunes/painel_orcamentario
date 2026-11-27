"""Enums iguais às listas ``CHECK ... IN`` do DDL.

``OrigemDado``, ``StatusCarga``, ``TipoCarga``, ``MetodoRequisicao``, ``FinalidadeRequisicao``,
``StatusSof``, ``StatusCorrecao``, ``TipoEventoContrato``, ``TipoNaturezaCredor`` e
``CategoriaErro``.

Fonte única: ``referencias/ddl/dw_smdhc_v5.1.0.sql``. O nome de cada membro repete o valor gravado
no banco, porque o DDL não define outro nome. Cada docstring indica a tabela e a constraint de
origem.
"""

from enum import StrEnum


class OrigemDado(StrEnum):
    """Origem dos dados de uma carga.

    Origem: linhas de ``d_origem_dado`` (seed do DDL), referenciada por
    ``controle_carga.cod_origem_dado`` (``fk_carga_origem``). Não há ``CHECK ... IN`` para esta
    coluna; os fatos restringem a origem com constraints próprias (``chk_fds_origem`` e outras).
    """

    SOF_API = "SOF_API"
    PAINEL = "PAINEL"
    CADASTRO = "CADASTRO"


class StatusCarga(StrEnum):
    """Situação de uma carga.

    Origem: ``controle_carga``, constraint ``chk_carga_status``.
    """

    EM_ANDAMENTO = "EM_ANDAMENTO"
    SUCESSO = "SUCESSO"
    PARCIAL = "PARCIAL"
    ERRO = "ERRO"
    CANCELADO = "CANCELADO"


class TipoCarga(StrEnum):
    """Tipo de uma carga.

    Origem: ``controle_carga``, constraint ``chk_carga_tipo``.
    """

    SNAPSHOT = "SNAPSHOT"
    INCREMENTAL = "INCREMENTAL"


class MetodoRequisicao(StrEnum):
    """Método de obtenção dos dados de uma requisição (``GET`` na API-SOF, ``FILE`` em arquivo).

    Origem: ``etl_requisicao``, constraint ``chk_requisicao_metodo``.
    """

    GET = "GET"
    FILE = "FILE"


class FinalidadeRequisicao(StrEnum):
    """Finalidade de uma requisição.

    Origem: ``etl_requisicao``, constraint ``chk_requisicao_finalidade``.
    """

    PUBLICACAO = "PUBLICACAO"
    RECONCILIACAO = "RECONCILIACAO"
    DIAGNOSTICO = "DIAGNOSTICO"


class StatusSof(StrEnum):
    """Resultado de uma requisição, conforme o DDL.

    ``PENDENTE`` é o estado inicial de uma requisição ainda sem resposta; uma carga não finaliza
    com requisição ``PENDENTE``.

    Origem: ``etl_requisicao``, constraint ``chk_requisicao_status``.
    """

    PENDENTE = "PENDENTE"
    OK = "OK"
    SEM_REGISTROS = "SEM_REGISTROS"
    ERRO_HTTP = "ERRO_HTTP"
    ERRO_SOF = "ERRO_SOF"


class StatusCorrecao(StrEnum):
    """Situação da correção de um registro rejeitado.

    Origem: ``erro_registro_carga``, constraint ``chk_erro_status``.
    """

    PENDENTE = "PENDENTE"
    IGNORADO = "IGNORADO"
    CORRIGIDO = "CORRIGIDO"
    REPROCESSADO = "REPROCESSADO"


class TipoEventoContrato(StrEnum):
    """Tipo de evento de um contrato.

    Origem: ``f_contrato_evento``, constraint ``chk_fce_tipo``.
    """

    EVENTO_SOF = "EVENTO_SOF"
    ADITAMENTO = "ADITAMENTO"
    REAJUSTE = "REAJUSTE"
    ANULACAO = "ANULACAO"
    HISTORICO = "HISTORICO"
    OUTRO = "OUTRO"


class TipoNaturezaCredor(StrEnum):
    """Tipo de natureza de um credor (``txt_tipo_natureza``, ``CHAR(1)``).

    O DDL não dá nome aos valores. Ele só relaciona cada um ao tamanho do documento em
    ``chk_credor_tipo_documento``: ``F`` com 11 dígitos, ``J`` e ``C`` com 14, ``E`` com 11 ou 14.

    Origem: ``d_credor``, constraint ``chk_credor_tipo``.
    """

    F = "F"
    J = "J"
    E = "E"
    C = "C"


class CategoriaErro(StrEnum):
    """Categoria de um registro rejeitado (``erro_registro_carga.categoria_erro``).

    A coluna é ``VARCHAR(40)`` e **não tem ``CHECK`` no DDL** (nem comentário com valores): a lista
    abaixo é uma decisão do projeto, e o banco aceita qualquer texto de até 40 caracteres. Se o DDL
    ganhar uma constraint, este enum deve ser alinhado a ela.

    - ``VALIDACAO_SCHEMA``: o registro não tem a forma esperada (campo ausente ou de tipo errado).
    - ``NORMALIZACAO_VALOR``: um valor não pôde ser convertido (data, valor monetário, código).
    - ``CHAVE_NATURAL_INVALIDA``: a chave natural não pôde ser montada ou é inválida.
    - ``INTEGRIDADE_REFERENCIAL``: o registro referencia um membro que não existe.
    - ``REQUISICAO_SOF``: a requisição à API-SOF falhou ou a resposta é inutilizável.
    - ``REGRA_NEGOCIO``: o registro viola uma regra de negócio do projeto.
    - ``AVISO_QUALIDADE``: **não é rejeição**. O registro foi carregado, mas um campo suspeito da
      fonte foi descartado ou corrigido; a linha em ``erro_registro_carga`` documenta o motivo e
      nasce com ``status_correcao = 'IGNORADO'`` (não conta em ``erros_pendentes`` nem em
      ``qtd_linhas_rejeitadas``, e não torna a carga ``PARCIAL``).

    Origem: ``erro_registro_carga.categoria_erro`` (sem constraint).
    """

    VALIDACAO_SCHEMA = "VALIDACAO_SCHEMA"
    NORMALIZACAO_VALOR = "NORMALIZACAO_VALOR"
    CHAVE_NATURAL_INVALIDA = "CHAVE_NATURAL_INVALIDA"
    INTEGRIDADE_REFERENCIAL = "INTEGRIDADE_REFERENCIAL"
    REQUISICAO_SOF = "REQUISICAO_SOF"
    REGRA_NEGOCIO = "REGRA_NEGOCIO"
    AVISO_QUALIDADE = "AVISO_QUALIDADE"
