"""Classes base para extractors."""

from collections.abc import Iterator
from typing import Any, Protocol

from pydantic import BaseModel


class PedidoExtracao(BaseModel, frozen=True):
    """Pedido para extrair uma página de um endpoint."""

    endpoint: str
    parametros: dict[str, str]


class PaginaBruta(BaseModel):
    """Uma página extraída de uma fonte."""

    pedido: PedidoExtracao
    num_pagina: int
    payload: dict[str, Any] | list[Any] | None


class Extrator(Protocol):
    """Protocolo para extratores de dados."""

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]: ...
