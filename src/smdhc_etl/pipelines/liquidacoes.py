"""Pipeline das liquidações: o CSV do PAINEL e ``liquidacoes`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineLiquidacoes"]


class PipelineLiquidacoes(PipelineBase):
    """Carrega as liquidações de empenhos.

    **Endpoints**: ``PAINEL_LIQUIDACOES`` (fonte ``PAINEL``, método ``FILE``) e ``liquidacoes``
    (fonte ``SOF_API``, não paginado).

    **Transformadores**: ``TRANSFORMADORES[Endpoint.PAINEL_LIQUIDACOES]`` e
    ``TRANSFORMADORES[Endpoint.LIQUIDACOES]``.

    **Tabela de destino**: ``f_liquidacao`` (as duas origens). O empenho entra como
    ``MembroDimensao`` inferido, e o credor também no CSV.

    **Particularidades**:

    - ``liquidacoes`` exige **uma chamada por empenho** (``codEmpenho``, ``anoEmpenho`` e
      ``codEmpresa``), a partir dos empenhos já carregados; por isso depende de ``empenhos``
      (Ajuste 2 do plano) e o volume de chamadas é proporcional ao número de empenhos. Os itens
      só trazem ``codLiquidacao``, ``anoLiquidacao``, ``datMovimento`` e ``valTransacao``: o
      empenho vem dos parâmetros da requisição (``contexto.parametros``).
    - ``PAINEL_LIQUIDACOES`` roda depois de ``PAINEL_EMPENHOS`` (e, portanto, de
      ``PAINEL_DOTACOES``); ano e código do empenho vêm de ``ANO_EPH`` e ``COD_EPH``.
    - ``f_liquidacao.sk_empenho`` é sempre resolvido: empenho válido cria o membro inferido (com
      a empresa do mesmo ano, o que cobre Restos a Pagar), campo ausente grava ``-1``, valor
      inválido rejeita a linha.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {Endpoint.PAINEL_LIQUIDACOES, Endpoint.LIQUIDACOES}
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega as liquidações de ``pedido.endpoint``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
