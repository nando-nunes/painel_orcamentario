"""Testes de integração com PostgreSQL 17+ (Task 13.2).

Todos os testes que abrem conexão são marcados com ``@pytest.mark.integracao`` e exigem a variável
``SMDHC_TEST_DATABASE_URL`` apontando obrigatoriamente para um banco cujo nome termine em
``_teste`` (ex.: ``smdhc_teste``). Sem a variável, são pulados com motivo explícito. Qualquer banco
que não termine em ``_teste`` é recusado imediatamente.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg import Connection, errors, sql

from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.db.schema_dw import METADATA as METADATA_DW
from smdhc_etl.db.schema_dw import METADATA_VIEWS as METADATA_VIEWS_DW
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES
from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO
from smdhc_etl.errors import ErroConfiguracao

VARIAVEL_URL_TESTE = "SMDHC_TEST_DATABASE_URL"
SUFIXO_OBRIGATORIO = "_teste"


def validar_url_banco_teste(url: str) -> str:
    """Garante que ``url`` aponta para um banco cujo nome termina em ``_teste``.

    Raises:
        ErroConfiguracao: se o nome do banco está vazio ou não termina em ``_teste``.
    """
    parsed = urlparse(url.strip())
    nome_banco = parsed.path.lstrip("/")
    if not nome_banco or "/" in nome_banco or not nome_banco.endswith(SUFIXO_OBRIGATORIO):
        raise ErroConfiguracao(
            f"Banco de integração recusado ({nome_banco!r}): o nome deve terminar em "
            f"{SUFIXO_OBRIGATORIO!r}."
        )
    return url


def _obter_url_integracao() -> str:
    url = os.environ.get(VARIAVEL_URL_TESTE, "").strip()
    if not url:
        pytest.skip(f"{VARIAVEL_URL_TESTE} não definida (integração roda apenas em banco *_teste)")
    return validar_url_banco_teste(url)


@pytest.fixture
def conexao_teste() -> Iterator[Connection[Any]]:
    """Abre conexão com o banco ``*_teste`` em transação revertida (rollback) ao final."""
    url = _obter_url_integracao()
    with psycopg.connect(url, autocommit=False) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


@pytest.mark.parametrize(
    "url_invalida",
    [
        "postgresql://postgres:postgres@127.0.0.1:5432/app_production",
        "postgresql://postgres:postgres@127.0.0.1:5432/smdhc",
        "postgresql://postgres:postgres@127.0.0.1:5432/smdhc_teste_prod",
        "postgresql://postgres:postgres@127.0.0.1:5432/",
    ],
)
def test_guarda_recusa_banco_que_nao_termina_em_teste(url_invalida: str) -> None:
    with pytest.raises(ErroConfiguracao, match="_teste"):
        validar_url_banco_teste(url_invalida)


def test_guarda_aceita_banco_terminado_em_teste() -> None:
    url = "postgresql://postgres:postgres@127.0.0.1:5432/smdhc_teste"
    assert validar_url_banco_teste(url) == url


@pytest.mark.integracao
def test_schema_dw_e_schema_api_coincidem_com_information_schema(
    conexao_teste: Connection[Any],
) -> None:
    with conexao_teste.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'dw_smdhc'
            ORDER BY table_name, ordinal_position
            """
        )
        colunas_dw_banco: dict[str, list[str]] = {}
        for tabela, coluna in cur.fetchall():
            colunas_dw_banco.setdefault(tabela, []).append(coluna)

        todas_tabelas_dw = list(METADATA_DW.tables.values()) + list(
            METADATA_VIEWS_DW.tables.values()
        )
        for tabela_sa in todas_tabelas_dw:
            nome_tabela = tabela_sa.name
            assert nome_tabela in colunas_dw_banco, f"Tabela/view ausente no banco: {nome_tabela}"
            esperadas = [c.name for c in tabela_sa.columns]
            assert colunas_dw_banco[nome_tabela] == esperadas

        cur.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'api_smdhc'
            ORDER BY table_name, ordinal_position
            """
        )
        colunas_api_banco: dict[str, list[str]] = {}
        for view_nome, coluna in cur.fetchall():
            colunas_api_banco.setdefault(view_nome, []).append(coluna)

        assert set(colunas_api_banco) == set(VIEWS_API)
        for nome_view, espec in VIEWS_API.items():
            assert tuple(colunas_api_banco[nome_view]) == espec.colunas


@pytest.mark.integracao
def test_cfg_endpoint_e_membros_menos_um_no_banco(
    conexao_teste: Connection[Any],
) -> None:
    with conexao_teste.cursor() as cur:
        cur.execute(
            """
            SELECT cod_endpoint, cod_origem_dado, caminho, paginado
            FROM dw_smdhc.cfg_endpoint
            ORDER BY cod_endpoint
            """
        )
        linhas = cur.fetchall()
        assert len(linhas) == len(ESPECIFICACOES) == 33
        for cod_endpoint, cod_origem, caminho, paginado in linhas:
            ep = Endpoint(cod_endpoint)
            espec = ESPECIFICACOES[ep]
            assert espec.origem.value == cod_origem
            assert espec.caminho == caminho
            assert espec.paginado == paginado

        for espec_dim in DIMENSOES.values():
            consulta = sql.SQL("SELECT COUNT(*) FROM dw_smdhc.{} WHERE {} = %s").format(
                sql.Identifier(espec_dim.tabela),
                sql.Identifier(espec_dim.coluna_sk),
            )
            cur.execute(consulta, (MEMBRO_DESCONHECIDO,))
            linha = cur.fetchone()
            assert linha is not None and linha[0] == 1, (
                f"Membro -1 ausente em dw_smdhc.{espec_dim.tabela}"
            )


@pytest.mark.integracao
def test_permissoes_do_papel_de_leitura_nas_views_e_bloqueio_em_dw_smdhc(
    conexao_teste: Connection[Any],
) -> None:
    with conexao_teste.cursor() as cur:
        cur.execute("SET LOCAL ROLE smdhc_api_leitura")
        for nome_view in VIEWS_API:
            consulta_view = sql.SQL("SELECT COUNT(*) FROM api_smdhc.{}").format(
                sql.Identifier(nome_view)
            )
            cur.execute(consulta_view)
            assert cur.fetchone() is not None

        cur.execute("SAVEPOINT antes_select_privado")
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("SELECT COUNT(*) FROM dw_smdhc.controle_carga")
        cur.execute("ROLLBACK TO SAVEPOINT antes_select_privado")

        cur.execute("SAVEPOINT antes_insert_privado")
        with pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)):
            cur.execute(
                """
                INSERT INTO dw_smdhc.d_funcao (ano_exercicio, cod_funcao, desc_funcao)
                VALUES (2026, '99', 'Teste')
                """
            )
        cur.execute("ROLLBACK TO SAVEPOINT antes_insert_privado")


@pytest.mark.integracao
def test_ajuste_2_f_liquidacao_sk_empenho_e_trigger_validar_ano_referencias(
    conexao_teste: Connection[Any],
) -> None:
    hash_zero = "0" * 128
    with conexao_teste.cursor() as cur:
        cur.execute("SET LOCAL ROLE smdhc_etl")
        cur.execute(
            """
            INSERT INTO dw_smdhc.controle_carga (
                codigo_execucao, cod_origem_dado, tipo_carga, status
            )
            VALUES (
                'PAINEL:PAINEL_LIQUIDACOES:2026-10:teste001',
                'PAINEL',
                'SNAPSHOT',
                'EM_ANDAMENTO'
            )
            RETURNING id_carga
            """
        )
        linha_carga = cur.fetchone()
        assert linha_carga is not None
        id_carga = int(linha_carga[0])

        cur.execute(
            """
            INSERT INTO dw_smdhc.etl_requisicao (
                id_carga, cod_endpoint, metodo, finalidade,
                parametros, hash_parametros, ano_referencia, mes_referencia, num_pagina, status_sof
            )
            VALUES (
                %s, 'PAINEL_LIQUIDACOES', 'FILE', 'PUBLICACAO',
                '{"anoReferencia": 2026, "mesReferencia": 10}'::jsonb, %s, 2026, 10, 1, 'OK'
            )
            RETURNING id_requisicao
            """,
            (id_carga, hash_zero),
        )
        linha_req = cur.fetchone()
        assert linha_req is not None
        id_requisicao = int(linha_req[0])

        # 1. sk_empenho NULL em f_liquidacao falha (NOT NULL)
        cur.execute("SAVEPOINT sp_sk_null")
        with pytest.raises(errors.NotNullViolation):
            cur.execute(
                """
                INSERT INTO dw_smdhc.f_liquidacao (
                    id_carga, id_requisicao, cod_origem_dado, sk_empenho,
                    ordinal_registro, cod_liquidacao, ano_liquidacao, hash_registro
                )
                VALUES (%s, %s, 'PAINEL', NULL, 1, 1001, 2026, %s)
                """,
                (id_carga, id_requisicao, hash_zero),
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_sk_null")

        # 2. sk_empenho inexistente falha (FK)
        cur.execute("SAVEPOINT sp_sk_inexistente")
        with pytest.raises(errors.ForeignKeyViolation):
            cur.execute(
                """
                INSERT INTO dw_smdhc.f_liquidacao (
                    id_carga, id_requisicao, cod_origem_dado, sk_empenho,
                    ordinal_registro, cod_liquidacao, ano_liquidacao, hash_registro
                )
                VALUES (%s, %s, 'PAINEL', 999999999, 2, 1002, 2026, %s)
                """,
                (id_carga, id_requisicao, hash_zero),
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_sk_inexistente")

        # 3. sk_empenho = -1 passa
        cur.execute(
            """
            INSERT INTO dw_smdhc.f_liquidacao (
                id_carga, id_requisicao, cod_origem_dado, sk_empenho,
                ordinal_registro, cod_liquidacao, ano_liquidacao, hash_registro
            )
            VALUES (%s, %s, 'PAINEL', -1, 3, 1003, 2026, %s)
            """,
            (id_carga, id_requisicao, hash_zero),
        )

        # 4. Trigger validar_ano_referencias em d_empenho:
        #    barra empenho de 2024 com empresa de 2026 e aceita com empresa de 2024.
        cur.execute(
            """
            INSERT INTO dw_smdhc.d_empresa (ano_exercicio, cod_empresa, nom_empresa)
            VALUES (2026, '01', 'PMSP 2026')
            RETURNING sk_empresa
            """
        )
        linha_emp_2026 = cur.fetchone()
        assert linha_emp_2026 is not None
        sk_empresa_2026 = int(linha_emp_2026[0])

        cur.execute(
            """
            INSERT INTO dw_smdhc.d_empresa (ano_exercicio, cod_empresa, nom_empresa)
            VALUES (2024, '01', 'PMSP 2024')
            RETURNING sk_empresa
            """
        )
        linha_emp_2024 = cur.fetchone()
        assert linha_emp_2024 is not None
        sk_empresa_2024 = int(linha_emp_2024[0])

        cur.execute("SAVEPOINT sp_empenho_ano_divergente")
        with pytest.raises(errors.RaiseException):
            cur.execute(
                """
                INSERT INTO dw_smdhc.d_empenho (
                    nk_empenho, ano_empenho, sk_empresa, cod_empenho
                )
                VALUES ('2024:01:100', 2024, %s, 100)
                """,
                (sk_empresa_2026,),
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_empenho_ano_divergente")

        cur.execute(
            """
            INSERT INTO dw_smdhc.d_empenho (
                nk_empenho, ano_empenho, sk_empresa, cod_empenho
            )
            VALUES ('2024:01:100', 2024, %s, 100)
            RETURNING sk_empenho
            """,
            (sk_empresa_2024,),
        )
        assert cur.fetchone() is not None
