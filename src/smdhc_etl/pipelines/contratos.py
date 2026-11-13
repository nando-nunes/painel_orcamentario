"""Pipeline dos contratos: ``contratos`` e ``credoresDeContrato`` da API-SOF."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineContratos"]


class PipelineContratos(PipelineBase):
    """Carrega os contratos e os credores de cada contrato.

    **Endpoints** (fonte ``SOF_API``): ``contratos`` (paginado) e ``credoresDeContrato`` (não
    paginado). ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS`` estão fora do escopo da fase 1 e não
    pertencem a nenhum pipeline.

    **Transformadores**: ``TRANSFORMADORES[Endpoint.CONTRATOS]`` e
    ``TRANSFORMADORES[Endpoint.CREDORES_DE_CONTRATO]``.

    **Tabelas de destino**: ``f_contrato_snapshot`` e ``f_contrato_evento`` (``contratos``);
    ``d_credor`` e ``b_contrato_credor`` (``credoresDeContrato``). ``d_contrato`` sai dos
    transformadores como ``MembroDimensao``.

    **Particularidades**:

    - ``contratos`` filtra por ``anoContrato``, empresa e órgão do escopo, sem mês.
    - ``credoresDeContrato`` exige **uma chamada por contrato** (``anoExercicio``, ``codEmpresa``
      e ``codContrato``), a partir dos contratos já carregados; por isso roda depois de
      ``contratos``. O ``d_contrato`` que ele infere é completado por ``contratos``.
    - O credor entra em ``d_credor`` com os atributos da resposta (membro real), e ``credores``
      (no pipeline de catálogos) o enriquece depois.
    - ``PipelineContratos`` não grava ``f_contrato_mensal`` nem ``f_contrato_indice_anual``: elas
      dependem do cadastro e do PAINEL de contratos, que ficam fora desta fase.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {Endpoint.CONTRATOS, Endpoint.CREDORES_DE_CONTRATO}
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega os contratos de ``pedido.endpoint``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
