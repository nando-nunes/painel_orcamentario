"""``RepositorioLeitura``: consulta as views de ``api_smdhc`` pelo pool de leitura.

Não importa ``db.schema_dw`` (contrato "caminho de leitura sem schema_dw" do import-linter): o
que ele sabe do banco vem de ``EspecView``, definida em ``db.schema_api``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from sqlalchemy import func, select

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.schema_api import SCHEMA_API, EspecView
from smdhc_etl.db.sql import compilar
from smdhc_etl.errors import ErroIntegridadeInterna

__all__ = ["RepositorioLeitura", "RepositorioLeituraPsycopg"]


def _validar_view(view: EspecView) -> None:
    if not isinstance(view, EspecView):
        raise ErroIntegridadeInterna("view deve ser uma instância de EspecView.")
    if view.tabela_sa.schema != SCHEMA_API:
        raise ErroIntegridadeInterna(f"A view {view.nome!r} não pertence ao schema {SCHEMA_API!r}.")


def _validar_filtros(view: EspecView, filtros: Mapping[str, Any]) -> None:
    permitidas = set(view.colunas_filtraveis)
    for coluna in filtros:
        if coluna not in permitidas:
            raise ErroIntegridadeInterna(
                f"Coluna {coluna!r} não é filtrável na view {view.nome!r}."
            )


def _resolver_ordenacao(view: EspecView, ordenar_por: Sequence[str]) -> list[Any]:
    """Expressões ``ORDER BY``: ``col`` é ascendente e ``-col`` descendente."""
    termos = tuple(ordenar_por) if ordenar_por else view.ordenacao_padrao
    if not termos:
        raise ErroIntegridadeInterna(
            f"A view {view.nome!r} não possui colunas de ordenação definidas."
        )
    permitidas = set(view.colunas)
    expressoes: list[Any] = []
    for termo in termos:
        coluna = termo.removeprefix("-")
        if coluna not in permitidas:
            raise ErroIntegridadeInterna(
                f"Coluna de ordenação {coluna!r} não existe na view {view.nome!r}."
            )
        expressao = view.tabela_sa.c[coluna]
        expressoes.append(expressao.desc() if termo.startswith("-") else expressao.asc())
    return expressoes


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
    """Implementação psycopg de ``RepositorioLeitura``.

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
    - **Ordenação.** Cada nome de ``ordenar_por`` (sem o prefixo ``-``) tem de estar em
      ``view.colunas``; ``col`` ordena ascendente e ``-col`` descendente. Sequência vazia usa
      ``view.ordenacao_padrao``.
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
            ordenar_por: colunas de ordenação (``-col`` é descendente), todas em
                ``view.colunas``; vazia usa a padrão.
            limite: máximo de linhas da página (> 0).
            deslocamento: linhas a pular (>= 0).

        Returns:
            Lista de dicionários, um por linha, com as chaves de ``view.colunas``.

        Raises:
            ErroIntegridadeInterna: se filtro, ordenação, limite ou deslocamento violam as
                regras acima.
        """
        _validar_view(view)
        if isinstance(limite, bool) or not isinstance(limite, int) or limite <= 0:
            raise ErroIntegridadeInterna(f"limite deve ser um inteiro > 0 (recebido: {limite!r}).")
        if isinstance(deslocamento, bool) or not isinstance(deslocamento, int) or deslocamento < 0:
            raise ErroIntegridadeInterna(
                f"deslocamento deve ser um inteiro >= 0 (recebido: {deslocamento!r})."
            )
        _validar_filtros(view, filtros)
        ordenacao = _resolver_ordenacao(view, ordenar_por)

        tabela = view.tabela_sa
        stmt = select(*(tabela.c[col] for col in view.colunas))
        for coluna, valor in filtros.items():
            stmt = stmt.where(tabela.c[coluna] == valor)
        stmt = stmt.order_by(*ordenacao).limit(limite).offset(deslocamento)
        sql_txt, params = compilar(stmt)

        conexao = self._pool.getconn()
        try:
            with conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linhas = cur.fetchall()
        finally:
            try:
                conexao.rollback()
            finally:
                self._pool.putconn(conexao)

        nomes_colunas = view.colunas
        return [dict(zip(nomes_colunas, linha, strict=True)) for linha in linhas]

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
        _validar_view(view)
        _validar_filtros(view, filtros)

        tabela = view.tabela_sa
        stmt = select(func.count()).select_from(tabela)
        for coluna, valor in filtros.items():
            stmt = stmt.where(tabela.c[coluna] == valor)
        sql_txt, params = compilar(stmt)

        conexao = self._pool.getconn()
        try:
            with conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linha = cur.fetchone()
        finally:
            try:
                conexao.rollback()
            finally:
                self._pool.putconn(conexao)

        if linha is None:
            return 0
        return int(linha[0])

    def verificar_conexao(self) -> None:
        """Executa ``SELECT 1`` no pool de leitura para a rota ``/saude/banco``.

        Raises:
            Exception: qualquer erro do pool ou do banco (timeout, conexão recusada) é
                repassado sem alteração; a API o traduz em 503. A mensagem nunca inclui a senha.
        """
        conexao = self._pool.getconn()
        try:
            with conexao.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        finally:
            try:
                conexao.rollback()
            finally:
                self._pool.putconn(conexao)
