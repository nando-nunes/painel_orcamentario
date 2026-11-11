"""``RepositorioLeitura``: consulta as views de ``api_smdhc`` pelo pool de leitura.

Não importa ``db.schema_dw`` (contrato "caminho de leitura sem schema_dw" do import-linter): o
que ele sabe do banco vem de ``EspecView``, definida em ``db.schema_api``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.schema_api import EspecView

__all__ = ["RepositorioLeitura", "RepositorioLeituraPsycopg"]


class RepositorioLeitura(Protocol):
    """Consulta somente leitura das views públicas de ``api_smdhc``."""

    def listar(
        self,
        view: EspecView,
        filtros: Mapping[str, Any],
        ordenar_por: Sequence[str],
        limite: int,
        deslocamento: int,
    ) -> list[dict[str, Any]]:
        """Devolve uma página de linhas da view, cada uma como dicionário coluna -> valor."""
        ...

    def contar(self, view: EspecView, filtros: Mapping[str, Any]) -> int:
        """Conta as linhas da view que atendem aos filtros."""
        ...

    def verificar_conexao(self) -> None:
        """Confere que o banco responde; levanta exceção se não responde."""
        ...


class RepositorioLeituraPsycopg:
    """Implementação psycopg de ``RepositorioLeitura`` (stub de I/O nesta fase).

    Usa o pool de **leitura** (``criar_pool_leitura``): login membro de ``authenticated`` e
    sessão com ``default_transaction_read_only=on``. O repositório pega uma conexão do pool por
    chamada e a devolve ao final; não abre transação de escrita e não faz ``commit``.

    Regras comuns a ``listar`` e ``contar``:

    - **Só views de ``api_smdhc``.** A consulta parte de ``view.tabela_sa`` (uma ``Table`` do
      schema ``api_smdhc``), nunca de um nome de tabela recebido como texto. Este módulo não
      importa ``schema_dw``, e o login de leitura não tem acesso a ``dw_smdhc``.
    - **Filtros.** Cada chave de ``filtros`` tem de estar em ``view.colunas_filtraveis``, e o
      filtro é de igualdade, com o valor como parâmetro (nunca no texto do SQL). Chave fora
      dessa lista é erro de programação (``ErroIntegridadeInterna``): a camada de serviço
      valida antes e responde 422.
    - **Ordenação.** Cada nome de ``ordenar_por`` tem de estar em ``view.colunas``. Sequência
      vazia usa ``view.ordenacao_padrao``. Um prefixo ``-`` não é interpretado aqui.
    - **Paginação.** ``limite`` e ``deslocamento`` viram ``LIMIT`` e ``OFFSET``. ``limite``
      deve ser > 0 e ``deslocamento`` >= 0, senão ``ErroIntegridadeInterna``. O teto de 1000 é
      imposto pela camada de serviço e pela API (422), não por este repositório.
    - **SQL.** O ``SELECT`` é montado com SQLAlchemy Core sobre ``view.tabela_sa`` e compilado
      por ``smdhc_etl.db.sql.compilar``, que devolve texto com placeholders ``%(nome)s`` e os
      valores à parte, executados por ``cursor.execute(sql, parametros)``. Colunas ``NUMERIC``
      voltam como ``Decimal``.
    """

    def __init__(self, pool: PoolConexoes) -> None:
        """Guarda o pool de leitura, sem abrir o pool nem conectar.

        Args:
            pool: pool criado por ``criar_pool_leitura``; quem o cria o abre e o fecha.
        """
        self._pool = pool

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool={self._pool.name!r})"

    def listar(
        self,
        view: EspecView,
        filtros: Mapping[str, Any],
        ordenar_por: Sequence[str],
        limite: int,
        deslocamento: int,
    ) -> list[dict[str, Any]]:
        """Lê uma página da view, com filtros de igualdade, ordenação, ``LIMIT`` e ``OFFSET``.

        Args:
            view: especificação da view de ``api_smdhc``.
            filtros: igualdades ``coluna -> valor``; só colunas de ``view.colunas_filtraveis``.
            ordenar_por: colunas de ordenação, todas em ``view.colunas``; vazia usa a padrão.
            limite: máximo de linhas da página (> 0).
            deslocamento: linhas a pular (>= 0).

        Returns:
            Lista de dicionários, um por linha, com as chaves de ``view.colunas``.

        Raises:
            ErroIntegridadeInterna: se filtro, ordenação, limite ou deslocamento violam as
                regras acima.
        """
        raise NotImplementedError

    def contar(self, view: EspecView, filtros: Mapping[str, Any]) -> int:
        """Conta as linhas da view com os mesmos filtros de ``listar``.

        Args:
            view: especificação da view de ``api_smdhc``.
            filtros: igualdades ``coluna -> valor``; só colunas de ``view.colunas_filtraveis``.

        Returns:
            O número de linhas que atendem aos filtros.

        Raises:
            ErroIntegridadeInterna: se um filtro cita coluna fora de ``colunas_filtraveis``.
        """
        raise NotImplementedError

    def verificar_conexao(self) -> None:
        """Executa ``SELECT 1`` no pool de leitura para a rota ``/saude/banco``.

        Raises:
            Exception: qualquer erro do pool ou do banco (timeout, conexão recusada) é
                repassado sem alteração; a API o traduz em 503. A mensagem nunca inclui a senha.
        """
        raise NotImplementedError
