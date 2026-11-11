"""``RepositorioFatos``: insere linhas de fato e de ponte via COPY.

Recebe mapeamentos já montados (``db`` não importa ``transformers``). O repositório não resolve
chaves naturais: as colunas ``sk_*`` chegam como inteiros, resolvidos antes por
``RepositorioDimensoes.resolver``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from psycopg import Connection

__all__ = ["RepositorioFatos", "RepositorioFatosPsycopg"]


class RepositorioFatos(Protocol):
    """Grava linhas de tabelas fato e ponte de ``dw_smdhc``."""

    def inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int:
        """Insere ``linhas`` em ``tabela`` via COPY e devolve quantas gravou."""
        ...


class RepositorioFatosPsycopg:
    """Implementação psycopg de ``RepositorioFatos`` (stub nesta fase).

    Usa a conexão da transação da unidade de trabalho e nunca chama ``commit``, ``rollback`` nem
    ``close``. O construtor apenas guarda a conexão. O ``repr`` não expõe a conexão.
    """

    def __init__(self, conexao: Connection[Any]) -> None:
        """Guarda a conexão da transação, sem abrir nem usar a conexão.

        Args:
            conexao: conexão do pool de escrita, já dentro da transação da unidade de trabalho.
        """
        self._conexao = conexao

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int:
        """Insere as linhas em ``dw_smdhc.<tabela>`` com ``COPY ... FROM STDIN`` e conta.

        **Tabela.** ``tabela`` tem de existir em ``schema_dw.TABELAS`` (nome sem o schema); caso
        contrário o repositório levanta ``ErroIntegridadeInterna`` antes de qualquer SQL. O nome
        de tabela e de colunas nunca é interpolado de texto externo: o comando usa os nomes de
        ``TABELAS[tabela]`` (identificadores quotados pelo psycopg).

        **Colunas.** O conjunto de colunas do COPY é a união ordenada das chaves das linhas, e
        toda chave tem de ser coluna da tabela. Colunas geradas ou de identidade (``Identity`` e
        ``Computed`` em ``schema_dw``) nunca entram no COPY; se uma linha as traz, é
        ``ErroIntegridadeInterna``. As linhas são enviadas com ``cursor.copy(...)`` e
        ``copy.write_row``, com ``Decimal`` preservado nos valores monetários e ``JSONB``
        serializado por ``json_canonico``.

        **Chaves substitutas.** As linhas chegam com todos os ``sk_*`` já como inteiros. Os
        ``sk_*`` vêm de ``RepositorioDimensoes.resolver`` (o transformador usa ``ChaveNatural``
        e o pipeline a troca pelo ``sk`` antes de chamar este método). Um ``ChaveNatural`` ou
        outro valor que não seja ``int`` nem ``None`` numa coluna ``sk_*`` é erro de programação
        (``ErroIntegridadeInterna``).

        **-1 ou NULL.** Quando o valor de uma coluna ``sk_*`` é ``None`` (a fonte não informou),
        o repositório o substitui por ``valor_sk_ausente(tabela, coluna)``: ``-1``
        (``MEMBRO_DESCONHECIDO``) se a coluna é ``NOT NULL`` no DDL e ``NULL`` se ela aceita
        ``NULL``. Assim ``f_liquidacao.sk_empenho`` ausente grava ``-1``, e um ``sk_*`` opcional
        de ``f_despesa_sof_snapshot`` grava ``NULL``. As chaves do grão (``sk_dotacao``,
        ``sk_reserva``, o ``sk_empenho`` do snapshot mensal, ``sk_compromisso`` e
        ``sk_contrato``) são obrigatórias: ``None`` nelas é recusado, porque a linha descreve o
        próprio membro. Uma coluna ``sk_*`` ausente da linha segue a mesma regra, para todas as
        linhas terem as mesmas colunas.

        **Contexto.** As colunas de contexto (``id_carga``, ``id_requisicao``,
        ``cod_origem_dado``, ``extraido_em``, ``hash_filtros``) já vêm preenchidas pelo
        pipeline. O trigger ``validar_ano_referencias`` da tabela (por exemplo
        ``trg_fres_validar_ano``) roda no COPY; um ``sk_*`` de outro ano é erro do banco e o
        repositório o repassa como ``ErroCarga`` (a unidade de trabalho faz o rollback).

        Uma sequência vazia não executa nada e devolve 0.

        Args:
            tabela: nome da tabela fato ou ponte, sem o schema.
            linhas: linhas já montadas, uma por registro, com as colunas da tabela.

        Returns:
            O número de linhas gravadas, igual a ``len(linhas)``.

        Raises:
            ErroIntegridadeInterna: se a tabela não está em ``TABELAS``, se uma coluna não
                existe, se uma linha traz coluna gerada ou se um ``sk_*`` tem tipo inválido ou
                falta numa chave obrigatória.
            ErroCarga: se o banco recusa o COPY.
        """
        raise NotImplementedError
