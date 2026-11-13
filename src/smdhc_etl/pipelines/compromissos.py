"""Pipeline dos compromissos a pagar: ``compromissosPagar`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineCompromissos"]


class PipelineCompromissos(PipelineBase):
    """Carrega os compromissos a pagar, um empenho por chamada.

    **Endpoint**: ``compromissosPagar`` (fonte ``SOF_API``, paginado).

    **Transformador**: ``TRANSFORMADORES[Endpoint.COMPROMISSOS_PAGAR]``.

    **Tabela de destino**: ``f_compromisso_pagar_snapshot``. ``d_compromisso_pagar`` e o empenho
    inferido saem do transformador como ``MembroDimensao``.

    **Particularidades**:

    - Só ``anoEmpenho`` é obrigatório no catálogo, mas o plano exige **uma chamada por empenho**
      (``cdEmpresa`` e ``numeroEmpenho``, nomes do manual), a partir dos empenhos já carregados.
      Por isso depende de ``empenhos`` (Ajuste 2) e o volume de chamadas é proporcional ao número
      de empenhos.
    - O ``anoEmpenho`` vem do empenho e pode ser anterior ao ano da carga (Restos a Pagar). O
      ``ano_referencia`` da requisição é esse ano (``chave_ano`` é ``anoEmpenho``), e o
      ``sk_empenho`` do compromisso usa a empresa do mesmo ano.
    - O CPF/CNPJ do credor chega como inteiro e perde os zeros à esquerda, então ``sk_credor`` fica
      ``None`` até a pendência dos transformadores ser resolvida.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset({Endpoint.COMPROMISSOS_PAGAR})

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega os compromissos a pagar de ``pedido``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
