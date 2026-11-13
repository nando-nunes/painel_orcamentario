"""Pipeline das receitas: ``movimentosReceita`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineReceitas"]


class PipelineReceitas(PipelineBase):
    """Carrega os movimentos de receita.

    **Endpoint**: ``movimentosReceita`` (fonte ``SOF_API``, paginado). É o único endpoint do
    módulo, como no plano.

    **Transformador**: ``TRANSFORMADORES[Endpoint.MOVIMENTOS_RECEITA]``.

    **Tabela de destino**: ``f_movimento_receita_snapshot``. ``d_empresa`` e ``d_conta_receita``
    saem do transformador como ``MembroDimensao`` inferidos.

    **Particularidades**:

    - Parâmetros: ``anoExercicio``, ``mesAteMovimento`` (receita **acumulada** até o mês, então os
      valores não se somam entre competências) e ``codEmpresa`` do escopo; sem filtro por receita.
    - Roda depois de ``contasReceita`` e ``empresas``, que completam os membros inferidos.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset({Endpoint.MOVIMENTOS_RECEITA})

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega os movimentos de receita de ``pedido``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
