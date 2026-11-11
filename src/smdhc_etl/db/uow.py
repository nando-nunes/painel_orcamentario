"""``UnidadeDeTrabalho``: uma transação com os repositórios de carga, dimensões e fatos.

Faz commit quando não há exceção e rollback quando há.

``UnidadeDeTrabalho`` é o contrato usado por ``audit`` e pelos pipelines.
``UnidadeDeTrabalhoPsycopg`` é a implementação sobre o pool de escrita; nesta fase a entrada e a
saída do contexto são stubs.
"""

from __future__ import annotations

from typing import Any, Protocol, Self

from psycopg import Connection

from smdhc_etl.db.pools import PoolConexoes
from smdhc_etl.db.repositorios.carga import RepositorioCarga, RepositorioCargaPsycopg
from smdhc_etl.db.repositorios.dimensoes import RepositorioDimensoes, RepositorioDimensoesPsycopg
from smdhc_etl.db.repositorios.fatos import RepositorioFatos, RepositorioFatosPsycopg
from smdhc_etl.errors import ErroIntegridadeInterna

__all__ = ["UnidadeDeTrabalho", "UnidadeDeTrabalhoPsycopg"]


class UnidadeDeTrabalho(Protocol):
    """Uma transação: ``commit`` ao sair sem exceção, ``rollback`` ao sair com exceção.

    Os repositórios só são utilizáveis dentro do bloco ``with``. Os três são somente leitura
    para o chamador, que os acessa como atributos (``uow.carga``, ``uow.dimensoes``,
    ``uow.fatos``).
    """

    @property
    def carga(self) -> RepositorioCarga:
        """Repositório de ``controle_carga``, requisições, payloads e rejeições."""
        ...

    @property
    def dimensoes(self) -> RepositorioDimensoes:
        """Repositório que resolve chaves naturais de dimensão em ``sk``."""
        ...

    @property
    def fatos(self) -> RepositorioFatos:
        """Repositório que insere linhas de fato e de ponte."""
        ...

    def __enter__(self) -> Self:
        """Abre a transação e devolve a própria unidade de trabalho."""
        ...

    def __exit__(self, *exc: object) -> None:
        """Encerra a transação: ``commit`` sem exceção, ``rollback`` com exceção."""
        ...


class UnidadeDeTrabalhoPsycopg:
    """Implementação psycopg de ``UnidadeDeTrabalho`` sobre o pool de escrita.

    O construtor guarda o pool e não abre conexão. Cada ``with`` usa uma conexão e uma transação
    próprias. O ``repr`` mostra só o nome do pool: o pool guarda a senha em ``kwargs``, e esta
    classe nunca a lê nem a imprime.
    """

    def __init__(self, pool: PoolConexoes) -> None:
        """Guarda o pool de escrita, sem conectar.

        Args:
            pool: pool criado por ``criar_pool_escrita``; quem o cria o abre e o fecha.
        """
        self._pool = pool
        self._conexao: Connection[Any] | None = None
        self._carga: RepositorioCargaPsycopg | None = None
        self._dimensoes: RepositorioDimensoesPsycopg | None = None
        self._fatos: RepositorioFatosPsycopg | None = None

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pool={self._pool.name!r})"

    @property
    def carga(self) -> RepositorioCargaPsycopg:
        """Repositório de carga da transação em curso.

        Raises:
            ErroIntegridadeInterna: se usado fora do bloco ``with``.
        """
        if self._carga is None:
            raise ErroIntegridadeInterna("UnidadeDeTrabalho usada fora do bloco 'with'.")
        return self._carga

    @property
    def dimensoes(self) -> RepositorioDimensoesPsycopg:
        """Repositório de dimensões da transação em curso.

        Raises:
            ErroIntegridadeInterna: se usado fora do bloco ``with``.
        """
        if self._dimensoes is None:
            raise ErroIntegridadeInterna("UnidadeDeTrabalho usada fora do bloco 'with'.")
        return self._dimensoes

    @property
    def fatos(self) -> RepositorioFatosPsycopg:
        """Repositório de fatos da transação em curso.

        Raises:
            ErroIntegridadeInterna: se usado fora do bloco ``with``.
        """
        if self._fatos is None:
            raise ErroIntegridadeInterna("UnidadeDeTrabalho usada fora do bloco 'with'.")
        return self._fatos

    def __enter__(self) -> Self:
        """Pega uma conexão do pool, abre a transação e cria os três repositórios nela.

        Se o pool não entrega conexão (timeout, banco fora), o erro do pool sobe sem alteração e
        nenhum repositório é criado. Reentrar numa unidade já aberta é erro de programação
        (``ErroIntegridadeInterna``).

        Raises:
            ErroIntegridadeInterna: se a unidade já estiver aberta.
        """
        if self._conexao is not None:
            raise ErroIntegridadeInterna(
                "UnidadeDeTrabalho já está aberta; reentrada não é permitida."
            )
        conexao = self._pool.getconn()
        try:
            self._conexao = conexao
            self._carga = RepositorioCargaPsycopg(conexao)
            self._dimensoes = RepositorioDimensoesPsycopg(conexao)
            self._fatos = RepositorioFatosPsycopg(conexao)
        except BaseException:
            self._conexao = None
            self._carga = None
            self._dimensoes = None
            self._fatos = None
            self._pool.putconn(conexao)
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        """Encerra a transação e devolve a conexão ao pool.

        Sem exceção (``exc[0] is None``), ``commit``; com exceção, ``rollback``. Em ambos os
        casos a conexão volta ao pool (``putconn``) e os repositórios são descartados, então um
        uso posterior falha. Se o ``commit`` falha, faz ``rollback``, devolve a conexão e repassa
        o erro. O método nunca suprime a exceção do bloco (devolve ``None``).

        Raises:
            ErroIntegridadeInterna: se chamado sem que a unidade esteja aberta.
        """
        conexao = self._conexao
        self._conexao = None
        self._carga = None
        self._dimensoes = None
        self._fatos = None
        if conexao is None:
            raise ErroIntegridadeInterna(
                "UnidadeDeTrabalho.__exit__ chamado fora do bloco 'with'."
            )

        houve_excecao = bool(exc and exc[0] is not None)
        try:
            if not houve_excecao:
                try:
                    conexao.commit()
                except BaseException:
                    try:
                        conexao.rollback()
                    except BaseException:
                        pass
                    raise
            else:
                conexao.rollback()
        finally:
            self._pool.putconn(conexao)
