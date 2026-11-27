"""Pipeline das dotações: o CSV do PAINEL e ``despesas`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineDotacoes"]


class PipelineDotacoes(PipelineBase):
    """Carrega as dotações orçamentárias: ``PAINEL_DOTACOES`` (arquivo) e ``despesas`` (API).

    **Endpoints**: ``PAINEL_DOTACOES`` (fonte ``PAINEL``, método ``FILE``) e ``despesas`` (fonte
    ``SOF_API``, paginado).

    **Transformadores**: ``TRANSFORMADORES[Endpoint.PAINEL_DOTACOES]`` e
    ``TRANSFORMADORES[Endpoint.DESPESAS]``.

    **Tabelas de destino**: ``f_dotacao_sof_snapshot`` (``PAINEL_DOTACOES``) e
    ``f_despesa_sof_snapshot`` (``despesas``). ``d_dotacao`` e as dimensões que ela referencia
    saem dos transformadores como ``MembroDimensao``.

    **Particularidades**:

    - ``PAINEL_DOTACOES`` é o **primeiro** CSV do PAINEL da execução completa: reservas, empenhos
      e liquidações referenciam a dotação, e as dotações da competência fornecem as combinações
      distintas de filtros que o planejador usa em ``despesas`` (e em ``despesasCredor``). Por
      isso ``despesas`` roda depois do CSV.
    - No CSV, a competência vem de ``data_extracao`` quando ``PedidoCarga.competencia`` é
      ``None``; o pipeline a deriva do arquivo antes de transformar.
    - Em ``despesas``, o mês é acumulado e dimensão fora do filtro grava ``NULL`` (não ``-1``).
    - Só cargas de finalidade ``PUBLICACAO`` alimentam as views canônicas.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {Endpoint.PAINEL_DOTACOES, Endpoint.DESPESAS}
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega as dotações de ``pedido.endpoint``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
