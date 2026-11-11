"""Pipeline dos cartões de despesa: ``movimentoCartoesDeDespesa`` e ``cartoesDeDespesas``."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineCartoes"]


class PipelineCartoes(PipelineBase):
    """Carrega os movimentos e o cadastro dos cartões de despesa.

    **Endpoints** (fonte ``SOF_API``, paginados): ``movimentoCartoesDeDespesa`` e
    ``cartoesDeDespesas``.

    **Transformadores**: ``TRANSFORMADORES[Endpoint.MOVIMENTO_CARTOES_DE_DESPESA]`` e
    ``TRANSFORMADORES[Endpoint.CARTOES_DE_DESPESAS]``.

    **Tabelas de destino**: ``f_movimento_cartao`` (movimentos) e ``d_cartao_despesa`` (cadastro).
    O movimento também infere ``d_cartao_despesa`` (só a chave).

    **Particularidades**:

    - Nenhum dos dois tem ``chave_ano``. ``movimentoCartoesDeDespesa`` usa ``dataInicio`` e
      ``dataFinal`` (primeiro e último dia do mês da competência, ``dd/mm/aaaa``);
      ``cartoesDeDespesas`` não depende de competência.
    - ``cartoesDeDespesas`` exige ao menos um de ``cpfPortador``, ``nmPortador`` e ``numCartao``.
      O plano usa ``nmPortador`` dos movimentos já carregados, então roda depois de
      ``movimentoCartoesDeDespesa``. Nunca se pede CPF.
    - Os itens não trazem CPF nem número do cartão: ``hash_cpf_portador`` e
      ``num_cartao_mascarado`` ficam vazios.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {Endpoint.MOVIMENTO_CARTOES_DE_DESPESA, Endpoint.CARTOES_DE_DESPESAS}
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega os cartões de ``pedido.endpoint`` (ainda não implementado).

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError
