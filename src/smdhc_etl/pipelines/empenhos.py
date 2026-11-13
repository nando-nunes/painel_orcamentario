"""Pipeline dos empenhos: o CSV do PAINEL, ``empenhos`` e ``despesasCredor`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineEmpenhos"]


class PipelineEmpenhos(PipelineBase):
    """Carrega os empenhos e a despesa por credor.

    **Endpoints**: ``PAINEL_EMPENHOS`` (fonte ``PAINEL``, método ``FILE``), ``empenhos`` e
    ``despesasCredor`` (fonte ``SOF_API``, paginados).

    **Transformadores**: ``TRANSFORMADORES[Endpoint.PAINEL_EMPENHOS]``,
    ``TRANSFORMADORES[Endpoint.EMPENHOS]`` e ``TRANSFORMADORES[Endpoint.DESPESAS_CREDOR]``.

    **Tabelas de destino**: ``f_empenho_snapshot_mensal`` (``PAINEL_EMPENHOS`` e ``empenhos``) e
    ``f_despesa_credor_sof_snapshot`` (``despesasCredor``). ``d_empenho`` e ``d_credor`` saem dos
    transformadores como ``MembroDimensao``.

    **Particularidades**:

    - ``PAINEL_EMPENHOS`` roda depois de ``PAINEL_DOTACOES``. O ``d_empenho`` real que ele grava
      completa o membro que uma liquidação tenha inferido (Ajuste 2).
    - Na mesma competência, ``vw_empenho_mensal_canonico`` dá prioridade ao ``PAINEL`` sobre
      ``SOF_API``; o pipeline carrega as duas origens, e a escolha é da view.
    - ``empenhos`` e ``despesasCredor`` têm mês acumulado e filtram por empresa e órgão do escopo.
      Em ``despesasCredor``, dimensão fora do filtro grava ``NULL``, e a hierarquia da natureza
      exige o caminho completo.
    - ``empenhos`` é a fonte dos empenhos para as chamadas dependentes de ``liquidacoes`` e
      ``compromissosPagar``, que rodam depois dele.
    - ``fk_fem_empenho_ano`` exige ``ano_referencia == ano_empenho``; a regra para empenhos de
      outro ano está em aberto (pendência dos transformadores).
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {Endpoint.PAINEL_EMPENHOS, Endpoint.EMPENHOS, Endpoint.DESPESAS_CREDOR}
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega os empenhos de ``pedido.endpoint``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
