"""``compilar``: converte uma instrução do SQLAlchemy Core em SQL com placeholders do psycopg."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.base import Executable

_DIALETO = postgresql.dialect(paramstyle="pyformat")  # type: ignore[no-untyped-call]


def compilar(stmt: Executable) -> tuple[str, Mapping[str, Any]]:
    """Compila ``stmt`` para PostgreSQL, com placeholders ``%(nome)s`` aceitos pelo psycopg.

    Os valores ficam separados do texto (sem ``literal_binds``), então o resultado vai direto
    para ``cursor.execute(sql, parametros)``. Listas de ``IN`` são expandidas na compilação
    (``render_postcompile``): um placeholder por elemento (``%(cod_orgao_1_1)s``, ...), porque o
    psycopg não entende o marcador ``__[POSTCOMPILE_...]`` que o SQLAlchemy deixaria no texto.

    Exemplo::

        stmt = (
            select(vw_dotacao_atual.c.cod_orgao)
            .where(vw_dotacao_atual.c.cod_orgao == "08")
            .limit(10)
        )
        sql, params = compilar(stmt)
        # sql    -> "SELECT api_smdhc.vw_dotacao_atual.cod_orgao FROM api_smdhc.vw_dotacao_atual
        #            WHERE api_smdhc.vw_dotacao_atual.cod_orgao = %(cod_orgao_1)s
        #            LIMIT %(param_1)s"
        # params -> {"cod_orgao_1": "08", "param_1": 10}

    Args:
        stmt: instrução executável do SQLAlchemy Core (``select``, ``insert`` etc.).

    Returns:
        O par ``(sql, parametros)``; ``parametros`` é um mapeamento somente leitura.
    """
    compilado = stmt.compile(  # type: ignore[attr-defined]
        dialect=_DIALETO, compile_kwargs={"render_postcompile": True}
    )
    return str(compilado), MappingProxyType(dict(compilado.params))
