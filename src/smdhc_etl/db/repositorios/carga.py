"""``RepositorioCarga``: ``controle_carga``, ``etl_requisicao``, ``stg_raw_json`` e rejeições.

As rejeições vão para ``erro_registro_carga``.

O ``Protocol`` ``RepositorioCarga`` é o contrato usado por ``audit`` e pelos pipelines.
``RepositorioCargaPsycopg`` é a implementação sobre uma conexão em transação. O SQL é montado com
``smdhc_etl.db.sql.compilar`` sobre as tabelas de ``smdhc_etl.db.schema_dw`` e executado pelo
psycopg na conexão da unidade de trabalho, sem ``commit`` próprio.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, Protocol

import psycopg
from psycopg import Connection
from psycopg.types.json import Jsonb
from sqlalchemy import func, insert, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from smdhc_etl.db.schema_dw import (
    CONTROLE_CARGA,
    ERRO_REGISTRO_CARGA,
    ETL_REQUISICAO,
    STG_RAW_JSON,
)
from smdhc_etl.db.sql import compilar
from smdhc_etl.domain.catalogo import ESPECIFICACOES
from smdhc_etl.domain.enums import OrigemDado, StatusCarga, StatusSof, TipoCarga
from smdhc_etl.domain.modelos import ContagensCarga, PaginaBruta, RegistroRejeitado
from smdhc_etl.domain.tipos import HashSha512, ValorJson
from smdhc_etl.errors import ErroCarga, ErroIntegridadeInterna
from smdhc_etl.utils.hashes import json_canonico

__all__ = ["RepositorioCarga", "RepositorioCargaPsycopg"]

_RE_INTEIRO = re.compile(r"^[+-]?\d+$")


def _jsonb_canonico(valor: ValorJson) -> Jsonb:
    """Empacota ``valor`` como ``Jsonb`` já validado e serializado por ``json_canonico``."""
    texto = json_canonico(valor).decode("utf-8")
    return Jsonb(valor, dumps=lambda _: texto)


def _extrair_inteiro_referencia(
    parametros: Mapping[str, str],
    chave: str | None,
    *,
    minimo: int,
    maximo: int,
    rotulo: str,
) -> int | None:
    """Extrai ``ano_referencia`` ou ``mes_referencia`` de ``parametros`` quando aplicável."""
    if chave is None or chave not in parametros:
        return None
    bruto = str(parametros[chave]).strip()
    if not _RE_INTEIRO.fullmatch(bruto):
        raise ErroCarga(f"Parâmetro {chave!r} inválido para {rotulo}: {bruto!r}.")
    valor = int(bruto)
    if not minimo <= valor <= maximo:
        raise ErroCarga(
            f"Parâmetro {chave!r} fora da faixa [{minimo}, {maximo}] para {rotulo}: {valor}."
        )
    return valor


class RepositorioCarga(Protocol):
    """Grava o ciclo de vida de uma carga e o que ela recebeu da origem."""

    def inserir_carga(
        self,
        *,
        codigo_execucao: str,
        origem: OrigemDado,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> int:
        """Abre uma carga em ``controle_carga`` e devolve o ``id_carga``."""
        ...

    def inserir_requisicao(
        self, *, id_carga: int, pagina: PaginaBruta, hash_parametros: HashSha512
    ) -> int:
        """Grava a requisição (página) já respondida em ``etl_requisicao`` e devolve o id."""
        ...

    def inserir_payload(
        self, *, id_carga: int, id_requisicao: int, payload: ValorJson, hash_payload: HashSha512
    ) -> int:
        """Grava o corpo bruto da resposta em ``stg_raw_json`` e devolve o ``sk_staging``."""
        ...

    def inserir_rejeitados(
        self, *, id_carga: int, id_requisicao: int, rejeitados: Sequence[RegistroRejeitado]
    ) -> int:
        """Grava os registros rejeitados em ``erro_registro_carga`` e devolve quantos gravou."""
        ...

    def inserir_avisos(
        self, *, id_carga: int, id_requisicao: int, avisos: Sequence[RegistroRejeitado]
    ) -> int:
        """Grava avisos de qualidade em ``erro_registro_carga`` como ``IGNORADO``."""
        ...

    def atualizar_status(
        self,
        *,
        id_carga: int,
        status: StatusCarga,
        contagens: ContagensCarga,
        mensagem_erro: str | None,
    ) -> None:
        """Atualiza o status final e as contagens de ``controle_carga``."""
        ...

    def encerrar_orfas(self, *, iniciadas_antes_de: datetime, mensagem_erro: str) -> int:
        """Fecha como ``ERRO`` as cargas ``EM_ANDAMENTO`` anteriores a ``iniciadas_antes_de``."""
        ...


class RepositorioCargaPsycopg:
    """Implementação psycopg de ``RepositorioCarga``.

    A conexão pertence à unidade de trabalho (``UnidadeDeTrabalhoPsycopg``): o repositório só
    executa comandos nela e nunca chama ``commit``, ``rollback`` nem ``close``. O construtor
    apenas guarda a conexão. O ``repr`` não expõe a conexão nem dados de acesso.
    """

    def __init__(self, conexao: Connection[Any]) -> None:
        """Guarda a conexão da transação, sem abrir nem usar a conexão.

        Args:
            conexao: conexão do pool de escrita, já dentro da transação da unidade de trabalho.
        """
        self._conexao = conexao

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def inserir_carga(
        self,
        *,
        codigo_execucao: str,
        origem: OrigemDado,
        tipo: TipoCarga,
        janela: tuple[date, date] | None,
        parametros: Mapping[str, ValorJson],
    ) -> int:
        """Insere a carga em ``dw_smdhc.controle_carga`` e devolve ``id_carga``.

        Args:
            codigo_execucao: identificador único da execução, até 100 caracteres.
            origem: origem dos dados, gravada em ``cod_origem_dado``.
            tipo: ``SNAPSHOT`` ou ``INCREMENTAL``.
            janela: par ``(inicial, final)`` ou ``None`` quando a carga não tem janela.
            parametros: parâmetros da carga, sem credenciais.

        Returns:
            O ``id_carga`` gerado.

        Raises:
            ErroCarga: se ``codigo_execucao`` já existe, a janela é inválida ou o banco recusa.
        """
        if janela is not None:
            janela_inicial, janela_final = janela
            if janela_final < janela_inicial:
                raise ErroCarga(
                    f"Janela inválida para controle_carga: {janela_final} < {janela_inicial}."
                )
        else:
            janela_inicial, janela_final = None, None

        stmt = (
            insert(CONTROLE_CARGA)
            .values(
                codigo_execucao=codigo_execucao,
                cod_origem_dado=origem.value,
                tipo_carga=tipo.value,
                janela_inicial=janela_inicial,
                janela_final=janela_final,
                parametros=_jsonb_canonico(dict(parametros)),
            )
            .returning(CONTROLE_CARGA.c.id_carga)
        )
        sql_txt, params = compilar(stmt)
        try:
            with self._conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linha = cur.fetchone()
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao inserir carga em controle_carga ({type(exc).__name__})."
            ) from exc

        if linha is None:
            raise ErroCarga("INSERT em controle_carga não devolveu id_carga.")
        return int(linha[0])

    def inserir_requisicao(
        self, *, id_carga: int, pagina: PaginaBruta, hash_parametros: HashSha512
    ) -> int:
        """Insere uma linha em ``dw_smdhc.etl_requisicao`` e devolve ``id_requisicao``.

        Args:
            id_carga: carga a que a página pertence.
            pagina: resposta bruta da página.
            hash_parametros: SHA-512 dos parâmetros, calculado por ``utils.hashes``.

        Returns:
            O ``id_requisicao`` gerado (``INSERT ... RETURNING``).

        Raises:
            ErroIntegridadeInterna: se ``pagina`` não é ``PaginaBruta``.
            ErroCarga: se a página já foi gravada ou se o banco recusa a linha.
        """
        if not isinstance(pagina, PaginaBruta):
            raise ErroIntegridadeInterna("pagina deve ser uma instância de PaginaBruta.")

        espec = ESPECIFICACOES[pagina.pedido.endpoint]
        ano_referencia = _extrair_inteiro_referencia(
            pagina.pedido.parametros,
            espec.chave_ano,
            minimo=2000,
            maximo=2100,
            rotulo="ano_referencia",
        )
        mes_referencia = _extrair_inteiro_referencia(
            pagina.pedido.parametros,
            espec.chave_mes,
            minimo=1,
            maximo=12,
            rotulo="mes_referencia",
        )

        stmt = (
            pg_insert(ETL_REQUISICAO)
            .values(
                id_carga=id_carga,
                cod_endpoint=pagina.pedido.endpoint.value,
                metodo=pagina.metodo.value,
                finalidade=pagina.pedido.finalidade.value,
                url_sem_credencial=pagina.url_sem_credencial,
                parametros=_jsonb_canonico(dict(pagina.pedido.parametros)),
                hash_parametros=str(hash_parametros),
                num_pagina=pagina.num_pagina,
                ano_referencia=ano_referencia,
                mes_referencia=mes_referencia,
                qtd_paginas=pagina.qtd_paginas,
                http_status=pagina.http_status,
                status_sof=pagina.status_sof.value,
                mensagem_sof=pagina.mensagem_sof,
                qtd_registros=len(pagina.registros),
                iniciado_em=pagina.iniciado_em,
                finalizado_em=pagina.finalizado_em,
            )
            .on_conflict_do_update(
                constraint="uq_requisicao_pagina",
                set_={
                    "url_sem_credencial": pagina.url_sem_credencial,
                    "qtd_paginas": pagina.qtd_paginas,
                    "http_status": pagina.http_status,
                    "status_sof": pagina.status_sof.value,
                    "mensagem_sof": pagina.mensagem_sof,
                    "qtd_registros": len(pagina.registros),
                    "iniciado_em": pagina.iniciado_em,
                    "finalizado_em": pagina.finalizado_em,
                },
                where=(ETL_REQUISICAO.c.status_sof == StatusSof.ERRO_HTTP.value),
            )
            .returning(ETL_REQUISICAO.c.id_requisicao)
        )
        sql_txt, params = compilar(stmt)
        try:
            with self._conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linha = cur.fetchone()
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao inserir requisição em etl_requisicao ({type(exc).__name__})."
            ) from exc

        if linha is None:
            raise ErroCarga("INSERT em etl_requisicao não devolveu id_requisicao.")
        return int(linha[0])

    def inserir_payload(
        self, *, id_carga: int, id_requisicao: int, payload: ValorJson, hash_payload: HashSha512
    ) -> int:
        """Insere o corpo bruto em ``dw_smdhc.stg_raw_json`` e devolve ``sk_staging``.

        Args:
            id_carga: carga da requisição.
            id_requisicao: requisição já gravada por ``inserir_requisicao``.
            payload: corpo da resposta (objeto ou lista JSON).
            hash_payload: SHA-512 do payload.

        Returns:
            O ``sk_staging`` gerado.

        Raises:
            ErroIntegridadeInterna: se ``payload`` não é objeto nem lista.
            ErroCarga: se a requisição já tem payload ou o banco recusa a linha.
        """
        if not isinstance(payload, (dict, list)):
            raise ErroIntegridadeInterna(
                "payload em stg_raw_json deve ser objeto (dict) ou lista (list) JSON."
            )

        stmt = (
            insert(STG_RAW_JSON)
            .values(
                id_requisicao=id_requisicao,
                id_carga=id_carga,
                payload=_jsonb_canonico(payload),
                hash_payload=str(hash_payload),
            )
            .returning(STG_RAW_JSON.c.sk_staging)
        )
        sql_txt, params = compilar(stmt)
        try:
            with self._conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linha = cur.fetchone()
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao inserir payload em stg_raw_json ({type(exc).__name__})."
            ) from exc

        if linha is None:
            raise ErroCarga("INSERT em stg_raw_json não devolveu sk_staging.")
        return int(linha[0])

    def inserir_rejeitados(
        self, *, id_carga: int, id_requisicao: int, rejeitados: Sequence[RegistroRejeitado]
    ) -> int:
        """Insere os registros recusados em ``dw_smdhc.erro_registro_carga``.

        Args:
            id_carga: carga das requisições.
            id_requisicao: requisição de onde vieram os registros.
            rejeitados: registros recusados pelo transformador.

        Returns:
            Quantas linhas foram gravadas, igual a ``len(rejeitados)``.

        Raises:
            ErroCarga: se o banco recusa alguma linha.
        """
        return self._inserir_erros(id_carga, id_requisicao, rejeitados, status_correcao=None)

    def inserir_avisos(
        self, *, id_carga: int, id_requisicao: int, avisos: Sequence[RegistroRejeitado]
    ) -> int:
        """Insere avisos de qualidade em ``erro_registro_carga`` como ``IGNORADO``.

        Não exigem ação (o registro foi carregado), então ficam fora de ``erros_pendentes``.

        Returns:
            Quantas linhas foram gravadas, igual a ``len(avisos)``.

        Raises:
            ErroCarga: se o banco recusa alguma linha.
        """
        return self._inserir_erros(id_carga, id_requisicao, avisos, status_correcao="IGNORADO")

    def _inserir_erros(
        self,
        id_carga: int,
        id_requisicao: int,
        rejeitados: Sequence[RegistroRejeitado],
        *,
        status_correcao: str | None,
    ) -> int:
        if not rejeitados:
            return 0

        stmt_modelo = insert(ERRO_REGISTRO_CARGA).values(
            id_carga=id_carga,
            id_requisicao=id_requisicao,
            tabela_destino="",
            chave_registro=None,
            dados_rejeitados=_jsonb_canonico({}),
            motivo_erro="",
            categoria_erro="",
            **({} if status_correcao is None else {"status_correcao": ""}),
        )
        sql_txt, _ = compilar(stmt_modelo)
        lote_params = [
            {
                "id_carga": id_carga,
                "id_requisicao": id_requisicao,
                "tabela_destino": item.tabela_destino,
                "chave_registro": item.chave_registro,
                "dados_rejeitados": _jsonb_canonico(item.dados_rejeitados),
                "motivo_erro": item.motivo_erro,
                "categoria_erro": item.categoria_erro.value,
                **({} if status_correcao is None else {"status_correcao": status_correcao}),
            }
            for item in rejeitados
        ]
        try:
            with self._conexao.cursor() as cur:
                cur.executemany(sql_txt, lote_params)
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao inserir rejeitados em erro_registro_carga ({type(exc).__name__})."
            ) from exc

        return len(rejeitados)

    def atualizar_status(
        self,
        *,
        id_carga: int,
        status: StatusCarga,
        contagens: ContagensCarga,
        mensagem_erro: str | None,
    ) -> None:
        """Fecha a carga: ``UPDATE`` de ``controle_carga`` com status, contagens e erro.

        Args:
            id_carga: carga a finalizar.
            status: ``SUCESSO``, ``PARCIAL``, ``ERRO`` ou ``CANCELADO``.
            contagens: contadores finais.
            mensagem_erro: texto do erro, sem credenciais; ``None`` quando não há erro.

        Raises:
            ErroIntegridadeInterna: se ``status`` é ``EM_ANDAMENTO``.
            ErroCarga: se a carga não existe ou o banco recusa a atualização.
        """
        if status is StatusCarga.EM_ANDAMENTO:
            raise ErroIntegridadeInterna(
                "atualizar_status só aceita status final (não EM_ANDAMENTO)."
            )

        stmt = (
            update(CONTROLE_CARGA)
            .where(CONTROLE_CARGA.c.id_carga == id_carga)
            .values(
                status=status.value,
                finalizado_em=func.current_timestamp(),
                qtd_requisicoes=contagens.qtd_requisicoes,
                qtd_linhas_lidas=contagens.qtd_linhas_lidas,
                qtd_linhas_inseridas=contagens.qtd_linhas_inseridas,
                qtd_linhas_atualizadas=contagens.qtd_linhas_atualizadas,
                qtd_linhas_rejeitadas=contagens.qtd_linhas_rejeitadas,
                mensagem_erro=mensagem_erro,
            )
        )
        sql_txt, params = compilar(stmt)
        try:
            with self._conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                linhas_afetadas = cur.rowcount
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao atualizar status em controle_carga ({type(exc).__name__})."
            ) from exc

        if linhas_afetadas == 0:
            raise ErroCarga(f"Carga {id_carga} não encontrada em controle_carga.")

    def encerrar_orfas(self, *, iniciadas_antes_de: datetime, mensagem_erro: str) -> int:
        """Fecha como ``ERRO`` as cargas ``EM_ANDAMENTO`` anteriores a ``iniciadas_antes_de``.

        Args:
            iniciadas_antes_de: limite de ``iniciado_em`` para considerar a carga órfã.
            mensagem_erro: mensagem gravada em ``mensagem_erro``.

        Returns:
            Quantas cargas foram atualizadas.

        Raises:
            ErroCarga: se o banco recusa a atualização.
        """
        stmt = (
            update(CONTROLE_CARGA)
            .where(CONTROLE_CARGA.c.status == StatusCarga.EM_ANDAMENTO.value)
            .where(CONTROLE_CARGA.c.iniciado_em < iniciadas_antes_de)
            .values(
                status=StatusCarga.ERRO.value,
                finalizado_em=func.current_timestamp(),
                mensagem_erro=mensagem_erro,
            )
        )
        sql_txt, params = compilar(stmt)
        try:
            with self._conexao.cursor() as cur:
                cur.execute(sql_txt, params)
                return max(0, int(cur.rowcount or 0))
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao encerrar cargas órfãs em controle_carga ({type(exc).__name__})."
            ) from exc
