"""Protocolo ``Extrator``: ``extrair(PedidoExtracao) -> Iterator[PaginaBruta]``."""

from collections.abc import Iterator
from typing import Protocol

from smdhc_etl.domain.modelos import PaginaBruta, PedidoExtracao


class Extrator(Protocol):
    """Fonte que entrega as páginas brutas de um pedido de extração."""

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        """Extrai as páginas brutas associadas ao pedido."""
        ...
