"""``RepositorioFatos``: insere linhas de fato e de ponte via COPY.

Recebe mapeamentos já montados (``db`` não importa ``transformers``). O repositório não resolve
chaves naturais: as colunas ``sk_*`` chegam como inteiros, resolvidos antes por
``RepositorioDimensoes.resolver``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, Final, Protocol

import psycopg
from psycopg import Connection, sql
from sqlalchemy.dialects.postgresql import JSONB

from smdhc_etl.db.schema_dw import SCHEMA_DW, TABELAS, valor_sk_ausente
from smdhc_etl.errors import ErroCarga, ErroIntegridadeInterna
from smdhc_etl.utils.hashes import json_canonico

__all__ = ["RepositorioFatos", "RepositorioFatosPsycopg"]

_SK_OBRIGATORIAS_POR_TABELA: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {
        "f_dotacao_sof_snapshot": frozenset({"sk_dotacao"}),
        "f_reserva_snapshot": frozenset({"sk_reserva"}),
        "f_empenho_snapshot_mensal": frozenset({"sk_empenho"}),
        "f_compromisso_pagar_snapshot": frozenset({"sk_compromisso"}),
        "f_contrato_snapshot": frozenset({"sk_contrato"}),
        "f_contrato_mensal": frozenset({"sk_contrato"}),
        "f_contrato_evento": frozenset({"sk_contrato"}),
        "f_contrato_indice_anual": frozenset({"sk_contrato"}),
        "b_dotacao_coordenacao": frozenset({"sk_dotacao", "sk_coordenacao"}),
        "b_dotacao_politica": frozenset({"sk_dotacao", "sk_politica"}),
        "b_contrato_credor": frozenset({"sk_contrato", "sk_credor"}),
        "b_contrato_dotacao": frozenset({"sk_contrato", "sk_dotacao"}),
        "b_contrato_coordenacao": frozenset({"sk_contrato", "sk_coordenacao"}),
    }
)


class RepositorioFatos(Protocol):
    """Grava linhas de tabelas fato e ponte de ``dw_smdhc``."""

    def inserir(self, tabela: str, linhas: Sequence[Mapping[str, Any]]) -> int:
        """Insere ``linhas`` em ``tabela`` via COPY e devolve quantas gravou."""
        ...


class RepositorioFatosPsycopg:
    """Implementação psycopg de ``RepositorioFatos``.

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
        definicao = TABELAS.get(tabela)
        if definicao is None:
            raise ErroIntegridadeInterna(f"Tabela inexistente em dw_smdhc: {tabela!r}.")
        if not linhas:
            return 0

        chaves_uniao: set[str] = set()
        for linha in linhas:
            if not isinstance(linha, Mapping):
                raise ErroIntegridadeInterna("Cada linha de fatos deve ser um mapeamento.")
            for chave in linha:
                if chave not in definicao.columns:
                    raise ErroIntegridadeInterna(
                        f"Coluna inexistente em dw_smdhc.{definicao.name}: {chave!r}."
                    )
                col_sa = definicao.columns[chave]
                if col_sa.identity is not None or col_sa.computed is not None:
                    raise ErroIntegridadeInterna(
                        f"Coluna gerada/identidade não pode entrar no COPY: "
                        f"dw_smdhc.{definicao.name}.{chave}."
                    )
                chaves_uniao.add(col_sa.name)

        sk_obrigatorias = _SK_OBRIGATORIAS_POR_TABELA.get(definicao.name, frozenset())
        for col_obrig in sk_obrigatorias:
            if col_obrig not in chaves_uniao:
                raise ErroIntegridadeInterna(
                    f"Chave obrigatória do grão ausente em dw_smdhc.{definicao.name}: "
                    f"{col_obrig!r}."
                )

        if definicao.name == "f_liquidacao" and "sk_empenho" in definicao.columns:
            chaves_uniao.add(definicao.columns["sk_empenho"].name)

        colunas_copy = tuple(definicao.columns[nome].name for nome in sorted(chaves_uniao))
        colunas_jsonb = frozenset(
            nome for nome in colunas_copy if isinstance(definicao.columns[nome].type, JSONB)
        )

        linhas_preparadas: list[tuple[Any, ...]] = []
        for indice, linha in enumerate(linhas):
            valores_linha: list[Any] = []
            for coluna in colunas_copy:
                valor = linha.get(coluna, None)
                if coluna.startswith("sk_"):
                    if valor is None:
                        if coluna in sk_obrigatorias:
                            raise ErroIntegridadeInterna(
                                f"Chave obrigatória do grão {coluna!r} não pode ser None em "
                                f"dw_smdhc.{definicao.name} (linha {indice})."
                            )
                        valor = valor_sk_ausente(definicao.name, coluna)
                    elif isinstance(valor, bool) or not isinstance(valor, int):
                        raise ErroIntegridadeInterna(
                            f"Coluna {coluna!r} em dw_smdhc.{definicao.name} exige int ou None, "
                            f"mas recebeu {type(valor).__name__} (linha {indice})."
                        )
                elif coluna in colunas_jsonb and valor is not None:
                    valor = json_canonico(valor).decode("utf-8")
                elif isinstance(valor, float):
                    raise ErroIntegridadeInterna(
                        f"Coluna {coluna!r} em dw_smdhc.{definicao.name} recebeu float nativo "
                        f"(use Decimal)."
                    )
                valores_linha.append(valor)
            linhas_preparadas.append(tuple(valores_linha))

        comando = sql.SQL("COPY {}.{} ({}) FROM STDIN").format(
            sql.Identifier(SCHEMA_DW),
            sql.Identifier(definicao.name),
            sql.SQL(", ").join(sql.Identifier(col) for col in colunas_copy),
        )
        try:
            with self._conexao.cursor() as cur, cur.copy(comando) as copia:
                for tupla in linhas_preparadas:
                    copia.write_row(tupla)
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha no COPY para dw_smdhc.{definicao.name} ({type(exc).__name__})."
            ) from exc

        return len(linhas_preparadas)
