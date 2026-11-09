"""DTOs para requisições, páginas, rejeições, cargas e transformações."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from smdhc_etl.domain.enums import FinalidadeRequisicao, StatusSof


class PedidoExtracao(BaseModel, frozen=True):
    """Pedido para extrair uma página de um endpoint."""

    endpoint: str
    parametros: dict[str, str]
    finalidade: FinalidadeRequisicao = FinalidadeRequisicao.PUBLICACAO
    arquivo: str | None = None


class PaginaBruta(BaseModel):
    """Uma página extraída de uma fonte."""

    pedido: PedidoExtracao
    num_pagina: int
    metodo: Literal["GET", "FILE"]
    url_sem_credencial: str | None
    http_status: int | None
    status_sof: StatusSof
    mensagem_sof: str | None
    qtd_paginas: int | None
    payload: dict[str, Any] | list[Any] | None
    registros: list[dict[str, Any]]
    iniciado_em: datetime
    finalizado_em: datetime


class RegistroRejeitado(BaseModel):
    """Registro que não pôde ser transformado."""

    id_requisicao: int
    tabela_destino: str
    chave_registro: str | None
    dados_rejeitados: dict[str, Any]
    motivo_erro: str
    categoria_erro: str


class ContextoCarga(BaseModel):
    """Contexto de uma carga em andamento."""

    id_carga: int
    origem: str
    endpoint: str
    competencia: tuple[int, int] | None
    codigo_execucao: str


class ReferenciaRequisicao(BaseModel):
    """Referência a uma requisição já registrada."""

    id_requisicao: int
    id_carga: int


class ContagensCarga(BaseModel):
    """Contagens de uma carga finalizada."""

    qtd_requisicoes: int
    qtd_linhas_lidas: int
    qtd_linhas_inseridas: int
    qtd_linhas_atualizadas: int
    qtd_linhas_rejeitadas: int


class ResumoCarga(BaseModel):
    """Resumo de uma carga concluída."""

    id_carga: int
    status: str
    codigos_execucao: list[str]
    contagens: ContagensCarga
    mensagens: list[str]
