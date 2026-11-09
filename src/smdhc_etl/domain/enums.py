"""Enums do domínio, derivados dos CHECKs do DDL."""

from enum import StrEnum


class OrigemDado(StrEnum):
    """Origem dos dados, conforme d_origem_dado."""

    SOF_API = "SOF_API"
    PAINEL = "PAINEL"
    CADASTRO = "CADASTRO"


class StatusCarga(StrEnum):
    """Status da carga, conforme controle_carga.status."""

    EM_ANDAMENTO = "EM_ANDAMENTO"
    SUCESSO = "SUCESSO"
    PARCIAL = "PARCIAL"
    ERRO = "ERRO"
    CANCELADO = "CANCELADO"


class TipoCarga(StrEnum):
    """Tipo da carga, conforme controle_carga.tipo_carga."""

    SNAPSHOT = "SNAPSHOT"
    INCREMENTAL = "INCREMENTAL"


class MetodoRequisicao(StrEnum):
    """Método da requisição, conforme etl_requisicao.metodo."""

    GET = "GET"
    FILE = "FILE"


class FinalidadeRequisicao(StrEnum):
    """Finalidade da requisição, conforme etl_requisicao.finalidade."""

    PUBLICACAO = "PUBLICACAO"
    RECONCILIACAO = "RECONCILIACAO"
    DIAGNOSTICO = "DIAGNOSTICO"


class StatusSof(StrEnum):
    """Status retornado pelo SOF, conforme etl_requisicao.status_sof."""

    PENDENTE = "PENDENTE"
    OK = "OK"
    SEM_REGISTROS = "SEM_REGISTROS"
    ERRO_HTTP = "ERRO_HTTP"
    ERRO_SOF = "ERRO_SOF"


class StatusCorrecao(StrEnum):
    """Status da correção de erro, conforme erro_registro_carga.status_correcao."""

    PENDENTE = "PENDENTE"
    IGNORADO = "IGNORADO"
    CORRIGIDO = "CORRIGIDO"
    REPROCESSADO = "REPROCESSADO"


class TipoEventoContrato(StrEnum):
    """Tipo de evento de contrato, conforme f_contrato_evento.tipo_evento."""

    EVENTO_SOF = "EVENTO_SOF"
    ADITAMENTO = "ADITAMENTO"
    REAJUSTE = "REAJUSTE"
    ANULACAO = "ANULACAO"
    HISTORICO = "HISTORICO"
    OUTRO = "OUTRO"


class TipoNaturezaCredor(StrEnum):
    """Tipo de natureza do credor, conforme d_credor.txt_tipo_natureza."""

    FISICA = "F"
    JURIDICA = "J"
    ESPECIAL = "E"
    CONSORCIO = "C"


class CategoriaErro(StrEnum):
    """Categoria do erro de registro, conforme erro_registro_carga.categoria_erro."""

    FORMATO = "FORMATO"
    VALIDACAO = "VALIDACAO"
    INTEGRIDADE = "INTEGRIDADE"
    DADOS_FALTANTES = "DADOS_FALTANTES"


class TipoCodigo(StrEnum):
    """Tipos de códigos do domínio."""

    EMPRESA = "EMPRESA"
    ORGAO = "ORGAO"
    UNIDADE = "UNIDADE"
    FUNCAO = "FUNCAO"
    SUBFUNCAO = "SUBFUNCAO"
    PROGRAMA = "PROGRAMA"
    PROJETO_ATIVIDADE = "PROJETO_ATIVIDADE"
    CATEGORIA = "CATEGORIA"
    GRUPO = "GRUPO"
    MODALIDADE = "MODALIDADE"
    ELEMENTO = "ELEMENTO"
    SUBELEMENTO = "SUBELEMENTO"
    NATUREZA = "NATUREZA"
    FONTE_RECURSO = "FONTE_RECURSO"
    TIPO_CREDITO = "TIPO_CREDITO"
    EMENDA = "EMENDA"
    ADMINISTRACAO = "ADMINISTRACAO"
    CONTA_RECEITA = "CONTA_RECEITA"
    CREDOR = "CREDOR"
    COORDENACAO = "COORDENACAO"
    POLITICA = "POLITICA"
    TIPO_CONTRATO = "TIPO_CONTRATO"
    CATEGORIA_CONTRATO = "CATEGORIA_CONTRATO"
    ORIGEM_CONTRATO = "ORIGEM_CONTRATO"
    DOTACAO = "DOTACAO"
    RESERVA = "RESERVA"
    EMPENHO = "EMPENHO"
    CONTRATO = "CONTRATO"
    COMPROMISSO = "COMPROMISSO"
    CARTAO = "CARTAO"
