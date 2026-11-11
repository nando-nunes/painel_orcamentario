"""``ServicoLeitura``: lista e descreve as 22 views públicas de ``api_smdhc``.

Este módulo compõe o caminho de leitura da API HTTP e **não** importa ``smdhc_etl.db.schema_dw``
(contrato ``caminho de leitura sem schema_dw`` do ``import-linter``). O conhecimento das views vem
exclusivamente de ``EspecView`` e ``VIEWS_API`` em ``smdhc_etl.db.schema_api``.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.db.repositorios.leitura import RepositorioLeitura
from smdhc_etl.db.schema_api import VIEWS_API, EspecView

__all__ = [
    "VIEWS_POR_RECURSO",
    "ConsultaView",
    "DescricaoView",
    "PaginaView",
    "ServicoLeitura",
    "ServicoLeituraPadrao",
    "descrever_views_catalogo",
]

VIEWS_POR_RECURSO: dict[str, EspecView] = {espec.recurso: espec for espec in VIEWS_API.values()}
"""Mapeamento ``recurso`` (sem ``vw_``) -> ``EspecView`` para as 22 views de ``api_smdhc``."""


class ConsultaView(BaseModel):
    """Parâmetros já validados de uma consulta paginada sobre uma view de ``api_smdhc``.

    Attributes:
        filtros: pares ``coluna -> valor`` de igualdade; só colunas de ``colunas_filtraveis``.
        ordenar_por: colunas de ordenação (prefixo ``-`` indica ordem decrescente).
        limite: máximo de linhas retornadas na página (1 a 1000).
        deslocamento: quantidade de linhas iniciais a pular (>= 0).
        incluir_total: quando ``True``, inclui a contagem total de linhas em ``PaginaView.total``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    filtros: dict[str, str] = Field(default_factory=dict)
    ordenar_por: list[str] = Field(default_factory=list)
    limite: int = Field(default=100, ge=1, le=1000)
    deslocamento: int = Field(default=0, ge=0)
    incluir_total: bool = False


class DescricaoView(BaseModel):
    """Metadados públicos de uma view expostos em ``GET /v1/views``.

    Attributes:
        nome: nome da view no schema ``api_smdhc`` (ex.: ``vw_dotacao_atual``).
        recurso: nome do recurso HTTP em ``/v1/<recurso>`` (ex.: ``dotacao_atual``).
        colunas: nomes das colunas na ordem exata do DDL.
        colunas_filtraveis: colunas não ``Numeric`` que aceitam filtro de igualdade.
        ordenacao_padrao: colunas usadas na ordenação quando ``ordenar_por`` não é informado.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    nome: str = Field(min_length=1)
    recurso: str = Field(min_length=1)
    colunas: tuple[str, ...]
    colunas_filtraveis: tuple[str, ...]
    ordenacao_padrao: tuple[str, ...]


class PaginaView(BaseModel):
    """Página de resultados devolvida por ``ServicoLeitura.listar``.

    Attributes:
        recurso: identificador do recurso consultado (sem o prefixo ``vw_``).
        itens: linhas da página atual como dicionários ``coluna -> valor``.
        limite: limite aplicado na consulta (1 a 1000).
        deslocamento: deslocamento aplicado na consulta (>= 0).
        total: total de linhas que atendem aos filtros quando ``incluir_total=True``, ou ``None``.
    """

    model_config = ConfigDict(extra="forbid")

    recurso: str = Field(min_length=1)
    itens: list[dict[str, Any]] = Field(default_factory=list)
    limite: int = Field(ge=1, le=1000)
    deslocamento: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)


def descrever_views_catalogo() -> list[DescricaoView]:
    """Monta a descrição das 22 views de ``api_smdhc`` a partir de ``VIEWS_API``."""
    return [
        DescricaoView(
            nome=espec.nome,
            recurso=espec.recurso,
            colunas=espec.colunas,
            colunas_filtraveis=espec.colunas_filtraveis,
            ordenacao_padrao=espec.ordenacao_padrao,
        )
        for espec in VIEWS_API.values()
    ]


@runtime_checkable
class ServicoLeitura(Protocol):
    """Contrato do serviço de leitura consumido pelas rotas HTTP da API."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        """Lista uma página de ``recurso`` aplicando filtros, ordenação e paginação."""
        ...

    def descrever(self) -> list[DescricaoView]:
        """Devolve o catálogo das views disponíveis em ``api_smdhc``."""
        ...

    def verificar_conexao(self) -> None:
        """Verifica se o banco de dados responde pelo pool de leitura."""
        ...


class ServicoLeituraPadrao:
    """Implementação padrão de ``ServicoLeitura`` sobre ``RepositorioLeitura`` (stub nesta fase).

    O construtor apenas armazena o repositório de leitura, sem abrir conexões. Nesta fase,
    ``listar`` levanta ``NotImplementedError`` (traduzido pela API em ``501 Not Implemented`` no
    formato ``application/problem+json``), ``descrever`` devolve os metadados declarativos de
    ``VIEWS_API`` e ``verificar_conexao`` delega ao repositório de leitura.
    """

    def __init__(self, repositorio: RepositorioLeitura) -> None:
        """Guarda o repositório de leitura, sem realizar I/O."""
        self._repositorio = repositorio

    def __repr__(self) -> str:
        return f"{type(self).__name__}(repositorio={self._repositorio!r})"

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        """Consulta uma página da view correspondente a ``recurso`` (stub nesta fase).

        Comportamento esperado na implementação:

        1. Resolver ``recurso`` em ``VIEWS_POR_RECURSO``; recurso desconhecido é erro de
           programação (``ErroIntegridadeInterna``) quando chamado fora das rotas tipadas.
        2. Validar que todas as chaves de ``consulta.filtros`` pertencem a
           ``view.colunas_filtraveis`` e que todas as colunas de ``consulta.ordenar_por`` (sem o
           prefixo ``-``) pertencem a ``view.colunas``.
        3. Consultar ``RepositorioLeitura.listar`` e, se ``consulta.incluir_total`` for verdadeiro,
           ``RepositorioLeitura.contar``.
        4. Devolver ``PaginaView`` com os itens e metadados de paginação.

        Raises:
            NotImplementedError: sempre, nesta fase.
        """
        raise NotImplementedError("A leitura das views no banco ainda não foi implementada.")

    def descrever(self) -> list[DescricaoView]:
        """Devolve o catálogo declarativo das 22 views de ``api_smdhc``."""
        return descrever_views_catalogo()

    def verificar_conexao(self) -> None:
        """Delega a verificação de conectividade ao ``RepositorioLeitura``."""
        self._repositorio.verificar_conexao()
