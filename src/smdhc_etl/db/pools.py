"""Pools de conexão (psycopg_pool), criados com ``open=False``.
Escrita: login membro de ``service_role``. Leitura: login membro de ``authenticated``, com
``default_transaction_read_only=on``. A senha vai em ``kwargs``, nunca na string de conexão.

Os pools são criados fechados: nada conecta ao banco até o chamador chamar ``open()``. A API
abre o pool de leitura no ``lifespan``, com ``wait=False``, para subir mesmo com o banco
indisponível.
Importa do pacote apenas ``smdhc_etl.config``.
"""

from __future__ import annotations

from typing import Any

from psycopg import Connection
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from smdhc_etl.config import Configuracao

PoolConexoes = ConnectionPool[Connection[Any]]
"""Pool de conexões síncronas do psycopg, com a conexão padrão (tupla) do ``psycopg``."""

_NOME_POOL_ESCRITA = "smdhc-escrita"
_NOME_POOL_LEITURA = "smdhc-leitura"


def _conninfo(cfg: Configuracao) -> str:
    """Monta a conninfo só com host, porta, banco e ``sslmode``; nunca com usuário ou senha."""
    return make_conninfo(
        host=cfg.host_banco(),
        port=cfg.db_porta,
        dbname=cfg.nome_banco(),
        sslmode=cfg.db_sslmode,
    )


def _opcoes(cfg: Configuracao, *, somente_leitura: bool) -> str:
    """Monta o parâmetro ``options`` do libpq com ``statement_timeout`` e, se pedido, leitura."""
    opcoes = [f"-c statement_timeout={cfg.db_statement_timeout_ms}"]
    if somente_leitura:
        opcoes.append("-c default_transaction_read_only=on")
    return " ".join(opcoes)


def _criar_pool(
    cfg: Configuracao, *, nome: str, usuario: str, senha: str, somente_leitura: bool
) -> PoolConexoes:
    """Cria o pool fechado; a senha só entra em ``kwargs``, que o ``repr`` do pool não mostra."""
    return ConnectionPool(
        _conninfo(cfg),
        kwargs={
            "user": usuario,
            "password": senha,
            "options": _opcoes(cfg, somente_leitura=somente_leitura),
        },
        min_size=cfg.db_pool_min,
        max_size=cfg.db_pool_max,
        open=False,
        name=nome,
    )


def criar_pool_escrita(cfg: Configuracao) -> PoolConexoes:
    """Cria o pool de escrita do ETL, usado pela unidade de trabalho das cargas.

    O login de escrita (``db_escrita_usuario``) é membro de ``service_role``. O pool aplica
    ``statement_timeout`` e fica fechado: o chamador deve chamar ``open()`` e ``close()``.

    Args:
        cfg: configuração com host, porta, banco, ``sslmode``, tamanhos do pool e timeout.

    Returns:
        O pool ``smdhc-escrita``, ainda fechado e sem nenhuma conexão aberta.

    Raises:
        ErroConfiguracao: se ``SMDHC_DB_ESCRITA_SENHA`` não foi informada.
    """
    usuario, senha = cfg.credenciais_escrita()
    return _criar_pool(
        cfg, nome=_NOME_POOL_ESCRITA, usuario=usuario, senha=senha, somente_leitura=False
    )


def criar_pool_leitura(cfg: Configuracao) -> PoolConexoes:
    """Cria o pool de leitura da API, restrito às views de ``api_smdhc``.

    O login de leitura (``db_leitura_usuario``) é membro de ``authenticated``, sem escrita.
    Além do ``statement_timeout``, o pool força ``default_transaction_read_only=on``. O pool
    fica fechado: o ``lifespan`` da API o abre com ``open(wait=False)`` e o fecha ao encerrar.

    Args:
        cfg: configuração com host, porta, banco, ``sslmode``, tamanhos do pool e timeout.

    Returns:
        O pool ``smdhc-leitura``, ainda fechado e sem nenhuma conexão aberta.

    Raises:
        ErroConfiguracao: se ``SMDHC_DB_LEITURA_SENHA`` não foi informada.
    """
    usuario, senha = cfg.credenciais_leitura()
    return _criar_pool(
        cfg, nome=_NOME_POOL_LEITURA, usuario=usuario, senha=senha, somente_leitura=True
    )
