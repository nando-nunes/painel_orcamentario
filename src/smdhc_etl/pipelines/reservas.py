"""Pipeline das reservas de dotação: o CSV ``PAINEL_RESERVAS``."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineReservas"]


class PipelineReservas(PipelineBase):
    """Carrega as reservas de dotação do CSV do PAINEL.

    **Endpoint**: ``PAINEL_RESERVAS`` (fonte ``PAINEL``, método ``FILE``). Não há endpoint de
    reservas na API-SOF v4.

    **Transformador**: ``TRANSFORMADORES[Endpoint.PAINEL_RESERVAS]``.

    **Tabela de destino**: ``f_reserva_snapshot``. ``d_reserva`` e a dotação inferida saem do
    transformador como ``MembroDimensao``.

    **Particularidades**:

    - Roda **depois** de ``PAINEL_DOTACOES``: o arquivo só traz ``DOTACAO_FORMATADA``, e
      ``sk_dotacao`` aponta para a dotação da competência. Se ela faltar, o repositório cria o
      membro inferido, mas o esperado é completá-lo com o CSV de dotações.
    - A competência vem de ``data_extracao`` quando ``PedidoCarga.competencia`` é ``None``.
    - A fonte de recurso chega estruturada (``"00.1.500.9001"``), diferente da curta das dotações
      (Ajuste 1 do plano; pendência de decomposição).
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset({Endpoint.PAINEL_RESERVAS})

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega as reservas do arquivo de ``pedido``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
