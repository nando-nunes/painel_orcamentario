"""Pipeline dos catálogos do exercício, incluindo ``credores``."""

from __future__ import annotations

from typing import ClassVar

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga, PipelineBase

__all__ = ["PipelineCatalogos"]


class PipelineCatalogos(PipelineBase):
    """Carrega os 16 catálogos da API-SOF (dimensões), um endpoint por ``PedidoCarga``.

    **Endpoints** (todos ``SOF_API``): ``empresas``, ``orgaos``, ``unidades``, ``funcoes``,
    ``subFuncoes``, ``programas``, ``projetosAtividades``, ``categorias``, ``grupos``,
    ``modalidades``, ``elementos``, ``subElementos``, ``itensDespesa``, ``fonteRecursos``,
    ``contasReceita`` e ``credores``.

    **Transformadores**: ``TRANSFORMADORES[endpoint]`` de cada um. Todos devolvem só membros de
    dimensão (``linhas`` vazia, tipo ``SemLinhas``).

    **Tabelas de destino**: a dimensão de mesmo nome de cada endpoint: ``d_empresa``,
    ``d_orgao``, ``d_unidade``, ``d_funcao``, ``d_subfuncao``, ``d_programa``,
    ``d_projeto_atividade``, ``d_categoria_despesa``, ``d_grupo_despesa``, ``d_modalidade``,
    ``d_elemento``, ``d_subelemento``, ``d_item_despesa``, ``d_fonte_recurso``,
    ``d_conta_receita`` e ``d_credor``.

    **Particularidades**:

    - Os catálogos são **por exercício e por empresa**: cada requisição leva ``anoExercicio`` (o
      ano da competência), e os membros nascem no ano do exercício. A empresa do escopo vem de
      ``codEmpresa`` quando o endpoint o aceita (``empresas`` e ``unidades``) e, nos demais, de
      ``cod_empresa_escopo``.
    - A hierarquia da natureza da despesa é carregada de cima para baixo (``categorias`` →
      ``grupos`` → ``modalidades`` → ``elementos`` → ``subElementos`` → ``itensDespesa``), porque
      o planejador pede o caminho completo do pai e o lê dos níveis já gravados. A ordem entre
      endpoints está em ``orquestrador.ORDEM_EXECUCAO``.
    - ``credores`` é o **último** da execução completa: ele consulta só os CNPJ dos credores que
      os demais endpoints inferiram em ``d_credor`` (nunca CPF) e completa esses membros. Por isso
      não pertence à fase dos catálogos do exercício, embora o módulo seja o mesmo.
    - Não há ``PAINEL`` neste pipeline: a competência vem do pedido, não de data de extração.
    """

    endpoints: ClassVar[frozenset[Endpoint]] = frozenset(
        {
            Endpoint.EMPRESAS,
            Endpoint.ORGAOS,
            Endpoint.UNIDADES,
            Endpoint.FUNCOES,
            Endpoint.SUB_FUNCOES,
            Endpoint.PROGRAMAS,
            Endpoint.PROJETOS_ATIVIDADES,
            Endpoint.CATEGORIAS,
            Endpoint.GRUPOS,
            Endpoint.MODALIDADES,
            Endpoint.ELEMENTOS,
            Endpoint.SUB_ELEMENTOS,
            Endpoint.ITENS_DESPESA,
            Endpoint.FONTE_RECURSOS,
            Endpoint.CONTAS_RECEITA,
            Endpoint.CREDORES,
        }
    )

    def executar(self, pedido: PedidoCarga) -> ResumoCarga:
        """Carrega o catálogo de ``pedido.endpoint``.

        Args:
            pedido: o que carregar; o ``endpoint`` tem de estar em ``endpoints``.

        Returns:
            O resumo da carga finalizada.

        Raises:
            ErroIntegridadeInterna: se ``pedido.endpoint`` não está em ``endpoints``.
        """
        return self._executar_carga(pedido)
