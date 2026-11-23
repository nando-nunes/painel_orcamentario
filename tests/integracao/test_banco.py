"""Testes de integração com PostgreSQL 17+ (DDL v5.1.0 e papéis de ``sql/bootstrap``).

Todos os testes que abrem conexão levam ``@pytest.mark.integracao``.

Como a conexão é escolhida
--------------------------
1. **Padrão**: ``carregar_configuracao()`` (lê o ``.env`` da raiz, ou o de ``SMDHC_ENV_FILE``).
   Os testes de escrita usam ``criar_pool_escrita(cfg)`` e os de leitura,
   ``criar_pool_leitura(cfg)``, com os logins reais do ``.env`` (sem ``SET ROLE``). Host, porta,
   banco, usuário e senha seguem para o ``psycopg`` em ``kwargs``: a senha nunca é interpolada
   numa URL, então caracteres como ``@ : / # %`` ou aspas não a quebram.
2. **Alternativa**: ``SMDHC_TEST_DATABASE_URL`` com um login dono/superusuário. A URL é decomposta
   por ``psycopg.conninfo.conninfo_to_dict`` e conectada por ``kwargs``; só neste caso os testes
   usam ``SET LOCAL ROLE`` (``smdhc_etl`` e ``api_smdhc_leitura``) para simular os dois papéis.

Sem configuração utilizável (nem ``.env`` completo nem URL), os testes são pulados com o motivo.
Falha de autenticação ou de conexão **não** é pulada: reprova o teste.

Segurança dos dados do banco
----------------------------
- Cada teste roda numa única transação e termina em ``ROLLBACK``; nenhum repositório faz
  ``commit`` aqui (``ServicoCadastroContratos`` recebe uma unidade de trabalho que não confirma).
- As chaves de negócio usam valores improváveis (exercícios 2097 a 2099, empresa ``98``, CNPJ
  ``000000000099xx``) para não colidirem com dados reais.
- A fixture confere, depois do ``ROLLBACK``, que nenhuma carga dos testes ficou gravada.
- Sequências ``IDENTITY`` não revertem: cada execução consome alguns números de ``id_*``.
- O banco precisa ter o DDL v5.1.0 e os papéis aplicados. **Não** aplique ``dw_smdhc_v5.1.0.sql``
  num banco com dados: ele começa com ``DROP SCHEMA ... CASCADE``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from psycopg import Connection, errors, sql
from psycopg.conninfo import conninfo_to_dict
from psycopg_pool import PoolTimeout

from smdhc_etl.config import Configuracao, carregar_configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_escrita, criar_pool_leitura
from smdhc_etl.db.repositorios.carga import RepositorioCargaPsycopg
from smdhc_etl.db.repositorios.dimensoes import RepositorioDimensoesPsycopg
from smdhc_etl.db.repositorios.fatos import RepositorioFatosPsycopg
from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.db.schema_dw import METADATA as METADATA_DW
from smdhc_etl.db.schema_dw import METADATA_VIEWS as METADATA_VIEWS_DW
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES, ChaveNatural, Dimensao, MembroDimensao
from smdhc_etl.domain.enums import (
    CategoriaErro,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusSof,
    TipoCarga,
)
from smdhc_etl.domain.modelos import (
    ContagensCarga,
    PaginaBruta,
    PedidoExtracao,
    RegistroRejeitado,
)
from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO
from smdhc_etl.errors import ErroCarga, ErroConfiguracao, ErroIntegridadeInterna
from smdhc_etl.services.cadastro_contratos import (
    ComandoCadastroContrato,
    Operador,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.transformers.dimensions import (
    chave_credor,
    chave_dotacao,
    chave_empenho,
    chave_empresa,
    chave_fonte_recurso,
)
from smdhc_etl.utils.hashes import hash_parametros, hash_payload

VARIAVEL_URL_TESTE = "SMDHC_TEST_DATABASE_URL"
OPERADOR_TESTE = "teste-integracao@invalid"
ZERO = "0" * 128
CNPJ_A, CNPJ_B, CNPJ_C = "00000000009901", "00000000009902", "00000000009903"
SEGUNDOS_PARA_CONECTAR = 10


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@dataclass
class _Ambiente:
    """Como os testes chegam ao banco: pools do ``.env`` ou os ``kwargs`` de uma URL."""

    cfg: Configuracao | None = None
    pool_escrita: PoolConexoes | None = None
    pool_leitura: PoolConexoes | None = None
    kwargs_url: dict[str, Any] | None = None

    @property
    def por_url(self) -> bool:
        return self.kwargs_url is not None


def _abrir_pool(pool: PoolConexoes, rotulo: str) -> PoolConexoes:
    try:
        pool.open(wait=True, timeout=SEGUNDOS_PARA_CONECTAR)
    except PoolTimeout:
        pool.close()
        pytest.fail(
            f"Não foi possível conectar ao banco com o login de {rotulo} em "
            f"{SEGUNDOS_PARA_CONECTAR}s (autenticação ou rede). Confira host, porta, usuário e "
            "senha no .env; os detalhes do servidor ficam no log do pool.",
            pytrace=False,
        )
    return pool


@pytest.fixture(scope="session")
def ambiente() -> Iterator[_Ambiente]:
    url = os.environ.get(VARIAVEL_URL_TESTE, "").strip()
    if url:
        yield _Ambiente(kwargs_url=conninfo_to_dict(url))
        return
    try:
        cfg = carregar_configuracao()
        cfg.credenciais_escrita()
        cfg.credenciais_leitura()
        cfg.host_banco()
        cfg.nome_banco()
    except ErroConfiguracao as erro:
        pytest.skip(f"sem {VARIAVEL_URL_TESTE} e sem .env utilizável: {erro}")
    pool_escrita = _abrir_pool(criar_pool_escrita(cfg), "escrita")
    pool_leitura = _abrir_pool(criar_pool_leitura(cfg), "leitura")
    try:
        yield _Ambiente(cfg=cfg, pool_escrita=pool_escrita, pool_leitura=pool_leitura)
    finally:
        pool_escrita.close()
        pool_leitura.close()


def _sobras_dos_testes(conn: Connection[Any]) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT count(*) FROM dw_smdhc.controle_carga
            WHERE codigo_execucao LIKE 'TESTE:%%' OR parametros ->> 'operador' = %s
            """,
            (OPERADOR_TESTE,),
        )
        linha = cur.fetchone()
    assert linha is not None
    return int(linha[0])


@contextmanager
def _conexao_revertida(
    ambiente: _Ambiente, pool: PoolConexoes | None, papel: str
) -> Iterator[Connection[Any]]:
    """Conexão numa transação que termina sempre em ``ROLLBACK``, sem deixar cargas de teste."""
    if ambiente.kwargs_url is not None:
        conn: Connection[Any] = psycopg.connect(**ambiente.kwargs_url, autocommit=False)
    else:
        assert pool is not None
        conn = pool.getconn()
    try:
        if ambiente.por_url:  # login dono/superusuário: simula o papel com SET LOCAL ROLE
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(papel)))
        yield conn
    finally:
        conn.rollback()
        if ambiente.kwargs_url is not None:
            conn.close()
        else:
            assert pool is not None
            pool.putconn(conn)
    # A verificação usa sempre o login de escrita (o de leitura não enxerga dw_smdhc) e uma
    # conexão nova, para não depender do estado da transação do teste.
    assert _sobras_no_banco(ambiente) == 0, "o teste deixou cargas gravadas no banco"


def _sobras_no_banco(ambiente: _Ambiente) -> int:
    if ambiente.kwargs_url is not None:
        with psycopg.connect(**ambiente.kwargs_url, autocommit=True) as conn:
            return _sobras_dos_testes(conn)
    assert ambiente.pool_escrita is not None
    conn = ambiente.pool_escrita.getconn()
    try:
        sobras = _sobras_dos_testes(conn)
        conn.rollback()
        return sobras
    finally:
        ambiente.pool_escrita.putconn(conn)


@pytest.fixture
def conexao_etl(ambiente: _Ambiente) -> Iterator[Connection[Any]]:
    """Login de escrita: ``criar_pool_escrita(cfg)`` (ou ``SET ROLE smdhc_etl`` com a URL)."""
    with _conexao_revertida(ambiente, ambiente.pool_escrita, "smdhc_etl") as conn:
        yield conn


@pytest.fixture
def conexao_leitura(ambiente: _Ambiente) -> Iterator[Connection[Any]]:
    """Login de leitura: ``criar_pool_leitura(cfg)`` (ou ``SET ROLE api_smdhc_leitura``)."""
    with _conexao_revertida(ambiente, ambiente.pool_leitura, "api_smdhc_leitura") as conn:
        yield conn


def _escalar(conn: Connection[Any], consulta: str, parametros: tuple[Any, ...] = ()) -> Any:
    with conn.cursor() as cur:
        cur.execute(consulta, parametros)
        linha = cur.fetchone()
    assert linha is not None
    return linha[0]


def _abrir_carga(conn: Connection[Any], origem: OrigemDado, sufixo: str) -> int:
    return RepositorioCargaPsycopg(conn).inserir_carga(
        codigo_execucao=f"TESTE:{origem.value}:{sufixo}",
        origem=origem,
        tipo=TipoCarga.SNAPSHOT,
        janela=None,
        parametros={},
    )


def _pagina(endpoint: Endpoint, parametros: dict[str, str]) -> PaginaBruta:
    espec = ESPECIFICACOES[endpoint]
    arquivo = Path("teste.json") if espec.metodo is MetodoRequisicao.FILE else None
    agora = datetime.now(UTC)
    return PaginaBruta(
        pedido=PedidoExtracao(endpoint=endpoint, parametros=parametros, arquivo=arquivo),
        num_pagina=1,
        metodo=espec.metodo,
        url_sem_credencial=None if arquivo else "https://sof.exemplo.invalid/v4",
        http_status=None if arquivo else 200,
        status_sof=StatusSof.OK,
        mensagem_sof=None,
        qtd_paginas=1,
        payload={"itens": []},
        registros=[],
        iniciado_em=agora,
        finalizado_em=agora,
    )


def _abrir_requisicao(
    conn: Connection[Any], id_carga: int, endpoint: Endpoint, parametros: dict[str, str]
) -> int:
    return RepositorioCargaPsycopg(conn).inserir_requisicao(
        id_carga=id_carga,
        pagina=_pagina(endpoint, parametros),
        hash_parametros=hash_parametros(parametros),
    )


def _inferido(chave: ChaveNatural) -> MembroDimensao:
    return MembroDimensao(chave=chave, atributos={}, inferido=True)


# ---------------------------------------------------------------------------
# Esquema e papéis
# ---------------------------------------------------------------------------


@pytest.mark.integracao
def test_schema_dw_e_schema_api_coincidem_com_information_schema(
    conexao_etl: Connection[Any],
) -> None:
    with conexao_etl.cursor() as cur:
        cur.execute(
            """
            SELECT c.table_name, c.column_name, c.is_nullable, t.table_type
            FROM information_schema.columns c
            JOIN information_schema.tables t USING (table_schema, table_name)
            WHERE c.table_schema = 'dw_smdhc'
            ORDER BY c.table_name, c.ordinal_position
            """
        )
        colunas_dw: dict[str, list[tuple[str, bool]]] = {}
        tipos: dict[str, str] = {}
        for tabela, coluna, anulavel, tipo in cur.fetchall():
            colunas_dw.setdefault(tabela, []).append((coluna, anulavel == "YES"))
            tipos[tabela] = tipo

        tabelas_sa = list(METADATA_DW.tables.values())
        assert len(tabelas_sa) == 55
        assert {n for n, t in tipos.items() if t == "BASE TABLE"} == {t.name for t in tabelas_sa}
        for tabela_sa in tabelas_sa:
            esperadas = [(c.name, bool(c.nullable)) for c in tabela_sa.columns]
            assert colunas_dw[tabela_sa.name] == esperadas, tabela_sa.name
        for view_sa in METADATA_VIEWS_DW.tables.values():
            assert [c for c, _ in colunas_dw[view_sa.name]] == [c.name for c in view_sa.columns]

        cur.execute(
            """
            SELECT table_name, column_name FROM information_schema.columns
            WHERE table_schema = 'api_smdhc' ORDER BY table_name, ordinal_position
            """
        )
        colunas_api: dict[str, list[str]] = {}
        for view_nome, coluna in cur.fetchall():
            colunas_api.setdefault(view_nome, []).append(coluna)
        assert len(VIEWS_API) == 22
        assert set(colunas_api) == set(VIEWS_API)
        for nome_view, espec in VIEWS_API.items():
            assert tuple(colunas_api[nome_view]) == espec.colunas, nome_view


@pytest.mark.integracao
def test_cfg_endpoint_e_membros_menos_um_no_banco(conexao_etl: Connection[Any]) -> None:
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT cod_endpoint, cod_origem_dado, caminho, paginado "
            "FROM dw_smdhc.cfg_endpoint ORDER BY cod_endpoint"
        )
        linhas = cur.fetchall()
        assert len(linhas) == len(ESPECIFICACOES) == len(Endpoint) == 31
        for cod_endpoint, cod_origem, caminho, paginado in linhas:
            espec = ESPECIFICACOES[Endpoint(cod_endpoint)]
            assert (espec.origem.value, espec.caminho, espec.paginado) == (
                cod_origem,
                caminho,
                paginado,
            )

        assert len(DIMENSOES) == 30
        for dimensao in DIMENSOES.values():
            cur.execute(
                sql.SQL("SELECT COUNT(*) FROM dw_smdhc.{} WHERE {} = %s").format(
                    sql.Identifier(dimensao.tabela), sql.Identifier(dimensao.coluna_sk)
                ),
                (MEMBRO_DESCONHECIDO,),
            )
            linha = cur.fetchone()
            assert linha is not None and linha[0] == 1, f"membro -1 ausente em {dimensao.tabela}"


@pytest.mark.integracao
def test_papel_de_leitura_le_as_22_views_e_e_barrado_em_dw_smdhc_e_em_escrita(
    ambiente: _Ambiente, conexao_leitura: Connection[Any]
) -> None:
    with conexao_leitura.cursor() as cur:
        if ambiente.cfg is not None:  # login real do .env
            cur.execute("SELECT current_user")
            assert cur.fetchone() == (ambiente.cfg.usuario_leitura(),)
            cur.execute("SELECT current_setting('default_transaction_read_only')")
            assert cur.fetchone() == ("on",)
        for nome_view in VIEWS_API:
            cur.execute(
                sql.SQL("SELECT COUNT(*) FROM api_smdhc.{}").format(sql.Identifier(nome_view))
            )
            assert cur.fetchone() is not None
            # COUNT(*) não avalia as colunas: ler uma linha inteira exercita, por exemplo, as
            # funções de mascaramento do credor (EXECUTE), que o COUNT(*) dispensa.
            cur.execute(
                sql.SQL("SELECT * FROM api_smdhc.{} LIMIT 1").format(sql.Identifier(nome_view))
            )
            cur.fetchall()

        cur.execute("SAVEPOINT sp_select")
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("SELECT COUNT(*) FROM dw_smdhc.controle_carga")
        cur.execute("ROLLBACK TO SAVEPOINT sp_select")

        for corpo in (
            "INSERT INTO dw_smdhc.d_funcao (ano_exercicio, cod_funcao, desc_funcao) "
            "VALUES (2099, '98', 'Teste')",
            "UPDATE dw_smdhc.d_funcao SET desc_funcao = 'x'",
            "DELETE FROM dw_smdhc.d_funcao",
        ):
            cur.execute("SAVEPOINT sp_escrita")
            with pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)):
                cur.execute(corpo)
            cur.execute("ROLLBACK TO SAVEPOINT sp_escrita")


@pytest.mark.integracao
def test_papel_de_escrita_grava_no_dw_le_api_smdhc_e_nao_cria_objetos(
    ambiente: _Ambiente, conexao_etl: Connection[Any]
) -> None:
    if ambiente.cfg is not None:  # login real do .env
        assert _escalar(conexao_etl, "SELECT current_user") == ambiente.cfg.usuario_escrita()
        assert (
            _escalar(conexao_etl, "SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            is False
        ), "o login de escrita do ETL não deve ser superusuário"
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "papel")
    assert id_carga > 0
    assert _escalar(conexao_etl, "SELECT COUNT(*) FROM api_smdhc.vw_dotacao_atual") >= 0
    assert (
        _escalar(conexao_etl, "SELECT has_schema_privilege(current_user, 'dw_smdhc', 'CREATE')")
        is False
    ), "o login de escrita não deve poder criar objetos em dw_smdhc"
    with conexao_etl.cursor() as cur:
        cur.execute("SAVEPOINT sp_ddl")
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("CREATE TABLE dw_smdhc.tabela_nao_permitida (x INT)")
        cur.execute("ROLLBACK TO SAVEPOINT sp_ddl")


@pytest.mark.integracao
def test_pools_do_env_conectam_com_kwargs_e_senha_fora_da_conninfo(ambiente: _Ambiente) -> None:
    """Com o ``.env``, os dois pools abrem e a senha não aparece na conninfo nem no ``repr``."""
    if ambiente.cfg is None or ambiente.pool_escrita is None or ambiente.pool_leitura is None:
        pytest.skip("usa os logins do .env (nenhum com SMDHC_TEST_DATABASE_URL)")
    segredos = {
        ambiente.cfg.credenciais_escrita()[1],
        ambiente.cfg.credenciais_leitura()[1],
    }
    for pool, usuario in (
        (ambiente.pool_escrita, ambiente.cfg.usuario_escrita()),
        (ambiente.pool_leitura, ambiente.cfg.usuario_leitura()),
    ):
        with pool.connection() as conn:
            assert _escalar(conn, "SELECT current_user") == usuario
            conn.rollback()
        for segredo in segredos:
            assert segredo not in repr(pool)
            assert segredo not in str(conn.info.dsn)


# ---------------------------------------------------------------------------
# Ajuste 2 (SQL puro): sk_empenho e a trigger validar_ano_referencias
# ---------------------------------------------------------------------------


@pytest.mark.integracao
def test_ajuste_2_f_liquidacao_sk_empenho_e_trigger_validar_ano_referencias(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "ajuste2")
    id_requisicao = _abrir_requisicao(
        conexao_etl, id_carga, Endpoint.PAINEL_LIQUIDACOES, {"anoReferencia": "2099"}
    )
    insert_liquidacao = """
        INSERT INTO dw_smdhc.f_liquidacao (
            id_carga, id_requisicao, cod_origem_dado, sk_empenho,
            ordinal_registro, cod_liquidacao, ano_liquidacao, hash_registro
        ) VALUES (%s, %s, 'PAINEL', %s, %s, %s, 2099, %s)
    """
    with conexao_etl.cursor() as cur:
        cur.execute("SAVEPOINT sp_null")
        with pytest.raises(errors.NotNullViolation):
            cur.execute(insert_liquidacao, (id_carga, id_requisicao, None, 1, 1001, ZERO))
        cur.execute("ROLLBACK TO SAVEPOINT sp_null")

        cur.execute("SAVEPOINT sp_inexistente")
        with pytest.raises(errors.ForeignKeyViolation):
            cur.execute(insert_liquidacao, (id_carga, id_requisicao, 999999999, 2, 1002, ZERO))
        cur.execute("ROLLBACK TO SAVEPOINT sp_inexistente")

        cur.execute(insert_liquidacao, (id_carga, id_requisicao, -1, 3, 1003, ZERO))

        sks = {}
        for ano in (2099, 2097):
            cur.execute(
                "INSERT INTO dw_smdhc.d_empresa (ano_exercicio, cod_empresa, nom_empresa) "
                "VALUES (%s, '98', %s) RETURNING sk_empresa",
                (ano, f"TESTE {ano}"),
            )
            linha = cur.fetchone()
            assert linha is not None
            sks[ano] = int(linha[0])

        inserir_empenho = (
            "INSERT INTO dw_smdhc.d_empenho (nk_empenho, ano_empenho, sk_empresa, cod_empenho) "
            "VALUES ('2097|98|100', 2097, %s, 100)"
        )
        cur.execute("SAVEPOINT sp_ano")
        with pytest.raises(errors.RaiseException):
            cur.execute(inserir_empenho, (sks[2099],))  # empenho de 2097 com empresa de 2099
        cur.execute("ROLLBACK TO SAVEPOINT sp_ano")
        cur.execute(inserir_empenho, (sks[2097],))  # com a empresa de 2097, passa


# ---------------------------------------------------------------------------
# RepositorioCargaPsycopg
# ---------------------------------------------------------------------------


@pytest.mark.integracao
def test_aviso_de_qualidade_fica_ignorado_e_fora_dos_erros_pendentes(
    conexao_etl: Connection[Any],
) -> None:
    repo = RepositorioCargaPsycopg(conexao_etl)
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "aviso")
    parametros = {"anoReferencia": "2099", "mesReferencia": "4"}
    pagina = _pagina(Endpoint.PAINEL_DOTACOES, parametros)
    id_requisicao = repo.inserir_requisicao(
        id_carga=id_carga, pagina=pagina, hash_parametros=hash_parametros(parametros)
    )

    def registro(categoria: CategoriaErro) -> RegistroRejeitado:
        return RegistroRejeitado(
            tabela_destino="f_dotacao_sof_snapshot",
            chave_registro=categoria.value,
            dados_rejeitados={"dataVencimento": "01/01/2099"},
            motivo_erro="teste",
            categoria_erro=categoria,
        )

    assert (
        repo.inserir_avisos(
            id_carga=id_carga,
            id_requisicao=id_requisicao,
            avisos=[registro(CategoriaErro.AVISO_QUALIDADE)],
        )
        == 1
    )
    assert (
        repo.inserir_rejeitados(
            id_carga=id_carga,
            id_requisicao=id_requisicao,
            rejeitados=[registro(CategoriaErro.REGRA_NEGOCIO)],
        )
        == 1
    )
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT categoria_erro, status_correcao FROM dw_smdhc.erro_registro_carga "
            "WHERE id_carga = %s ORDER BY id_erro",
            (id_carga,),
        )
        assert cur.fetchall() == [("AVISO_QUALIDADE", "IGNORADO"), ("REGRA_NEGOCIO", "PENDENTE")]
        cur.execute(
            "SELECT erros_pendentes FROM dw_smdhc.vw_qualidade_carga WHERE id_carga = %s",
            (id_carga,),
        )
        assert cur.fetchone() == (1,)


@pytest.mark.integracao
def test_resolver_em_varios_lotes_resolve_todos_os_membros(
    conexao_etl: Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com o teto de parâmetros baixo, o lote vira vários comandos e todos os ``sk`` voltam."""
    import smdhc_etl.db.repositorios.dimensoes as modulo_dimensoes

    monkeypatch.setattr(modulo_dimensoes, "LIMITE_PARAMETROS_POR_COMANDO", 40)
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "lotes")
    membros = [
        MembroDimensao(chave=chave_empenho(2099, "98", 990_000 + n), atributos={}, inferido=True)
        for n in range(1, 61)
    ]
    reais = [
        MembroDimensao(
            chave=chave_empenho(2099, "98", 990_000 + n),
            atributos={"objeto": f"EMPENHO DE TESTE {n}"},
            inferido=False,
        )
        for n in range(1, 21)
    ]
    repo = RepositorioDimensoesPsycopg(conexao_etl)

    sks = repo.resolver(membros, id_carga=id_carga)
    sks_reais = repo.resolver(reais, id_carga=id_carga)

    assert len({sks[m.chave] for m in membros}) == 60
    assert all(sks_reais[m.chave] == sks[m.chave] for m in reais)


@pytest.mark.integracao
def test_empenhos_sof_grava_funcao_e_natureza_e_menos_um_quando_ausente(
    conexao_etl: Connection[Any],
) -> None:
    """``TransformadorEmpenhosSof`` resolve função/natureza ou grava ``-1`` quando ausente."""
    from smdhc_etl.domain.modelos import ContextoTransformacao
    from smdhc_etl.domain.tipos import Competencia, ValorJson
    from smdhc_etl.transformers.registro import TRANSFORMADORES

    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "empenhos-funcao-natureza")
    id_req = _abrir_requisicao(
        conexao_etl,
        id_carga,
        Endpoint.EMPENHOS,
        {"anoEmpenho": "2098", "mesEmpenho": "12", "codEmpresa": "01", "codOrgao": "34"},
    )
    contexto = ContextoTransformacao(
        id_carga=id_carga,
        endpoint=Endpoint.EMPENHOS,
        competencia=Competencia(ano=2098, mes=12),
    )
    registros: list[dict[str, ValorJson]] = [
        {
            "anoEmpenho": 2098,
            "codEmpresa": "01",
            "codEmpenho": 980_001,
            "codOrgao": "34",
            "codUnidade": "10",
            "codFuncao": "14",
            "codSubFuncao": "422",
            "codPrograma": "3013",
            "codProjetoAtividade": "6178",
            "codCategoria": "3",
            "codGrupo": "3",
            "codModalidade": "90",
            "codElemento": "39",
            "codFonteRecurso": "00",
        },
        {
            "anoEmpenho": 2098,
            "codEmpresa": "01",
            "codEmpenho": 980_002,
            "codOrgao": "34",
            # Sem codFuncao e sem classificação de despesa -> deve gravar -1.
        },
    ]
    resultado = TRANSFORMADORES[Endpoint.EMPENHOS]().transformar(registros, contexto)
    assert resultado.rejeitados == []

    repo_dim = RepositorioDimensoesPsycopg(conexao_etl)
    sks = repo_dim.resolver(resultado.membros, id_carga=id_carga)
    linhas_db = []
    for linha in resultado.linhas:
        dados = linha.model_dump()
        for campo in list(dados):
            if campo.startswith("sk_") and dados[campo] is not None:
                dados[campo] = sks[getattr(linha, campo)]
        dados.update(
            {
                "id_carga": id_carga,
                "id_requisicao": id_req,
                "cod_origem_dado": OrigemDado.SOF_API.value,
                "extraido_em": datetime(2098, 12, 31, 12, 0, tzinfo=UTC),
            }
        )
        linhas_db.append(dados)

    repo_fatos = RepositorioFatosPsycopg(conexao_etl)
    assert repo_fatos.inserir("f_empenho_snapshot_mensal", linhas_db) == 2

    with conexao_etl.cursor() as cur:
        cur.execute(
            """
            SELECT e.cod_empenho, f.sk_funcao, f.sk_natureza_despesa,
                   fu.cod_funcao, nd.cod_cta_desp_sof, el.cod_elemento
            FROM dw_smdhc.f_empenho_snapshot_mensal AS f
            JOIN dw_smdhc.d_empenho AS e ON e.sk_empenho = f.sk_empenho
            JOIN dw_smdhc.d_funcao AS fu ON fu.sk_funcao = f.sk_funcao
            JOIN dw_smdhc.d_natureza_despesa AS nd
              ON nd.sk_natureza_despesa = f.sk_natureza_despesa
            JOIN dw_smdhc.d_elemento AS el ON el.sk_elemento = nd.sk_elemento
            WHERE f.id_carga = %s
            ORDER BY e.cod_empenho
            """,
            (id_carga,),
        )
        cheio, ausente = cur.fetchall()
    assert cheio[0] == 980_001
    assert cheio[1] > 0 and cheio[2] > 0
    assert (cheio[3], cheio[4], cheio[5]) == ("14", "33903900", "39")
    assert ausente[0] == 980_002
    assert (ausente[1], ausente[2]) == (-1, -1)


@pytest.mark.integracao
def test_ciclo_completo_de_uma_carga(conexao_etl: Connection[Any]) -> None:
    repo = RepositorioCargaPsycopg(conexao_etl)
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "ciclo")
    parametros = {"anoReferencia": "2099", "mesReferencia": "4"}
    pagina = _pagina(Endpoint.PAINEL_DOTACOES, parametros)
    id_requisicao = repo.inserir_requisicao(
        id_carga=id_carga, pagina=pagina, hash_parametros=hash_parametros(parametros)
    )
    assert pagina.payload is not None
    repo.inserir_payload(
        id_carga=id_carga,
        id_requisicao=id_requisicao,
        payload=pagina.payload,
        hash_payload=hash_payload(pagina.payload),
    )
    gravados = repo.inserir_rejeitados(
        id_carga=id_carga,
        id_requisicao=id_requisicao,
        rejeitados=[
            RegistroRejeitado(
                tabela_destino="f_dotacao_sof_snapshot",
                chave_registro="DOTACAO_FORMATADA=x",
                dados_rejeitados={"a": Decimal("1.50"), "b": [None, True]},
                motivo_erro="teste",
                categoria_erro=CategoriaErro.NORMALIZACAO_VALOR,
            )
        ],
    )
    assert gravados == 1

    assert (
        _escalar(
            conexao_etl,
            "SELECT ano_referencia::text || '/' || mes_referencia::text "
            "FROM dw_smdhc.etl_requisicao WHERE id_requisicao = %s",
            (id_requisicao,),
        )
        == "2099/4"
    )
    assert (
        _escalar(
            conexao_etl,
            "SELECT dados_rejeitados ->> 'a' FROM dw_smdhc.erro_registro_carga WHERE id_carga = %s",
            (id_carga,),
        )
        == "1.50"
    )

    repo.atualizar_status(
        id_carga=id_carga,
        status=StatusCarga.PARCIAL,
        contagens=ContagensCarga(qtd_requisicoes=1, qtd_linhas_lidas=1, qtd_linhas_rejeitadas=1),
        mensagem_erro="1 rejeitada",
    )
    assert (
        _escalar(
            conexao_etl,
            "SELECT status FROM dw_smdhc.controle_carga WHERE id_carga = %s",
            (id_carga,),
        )
        == "PARCIAL"
    )
    qualidade = _escalar(
        conexao_etl,
        "SELECT qtd_requisicoes_registrada FROM dw_smdhc.vw_qualidade_carga WHERE id_carga = %s",
        (id_carga,),
    )
    assert qualidade == 1

    # Carga órfã: EM_ANDAMENTO antiga é fechada como ERRO.
    orfa = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "orfa")
    conexao_etl.execute(
        "UPDATE dw_smdhc.controle_carga SET iniciado_em = iniciado_em - interval '2 days' "
        "WHERE id_carga = %s",
        (orfa,),
    )
    fechadas = repo.encerrar_orfas(
        iniciadas_antes_de=datetime.now(UTC), mensagem_erro="órfã de teste"
    )
    assert fechadas >= 1
    assert (
        _escalar(
            conexao_etl, "SELECT status FROM dw_smdhc.controle_carga WHERE id_carga = %s", (orfa,)
        )
        == "ERRO"
    )


@pytest.mark.integracao
def test_requisicao_repetida_e_parametro_fora_do_catalogo_viram_erro_de_carga(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "requisicao")
    parametros = {"anoExercicio": "2099"}
    _abrir_requisicao(conexao_etl, id_carga, Endpoint.FUNCOES, parametros)
    with conexao_etl.cursor() as cur:
        cur.execute("SAVEPOINT sp_repetida")
        with pytest.raises(ErroCarga):
            _abrir_requisicao(conexao_etl, id_carga, Endpoint.FUNCOES, parametros)
        cur.execute("ROLLBACK TO SAVEPOINT sp_repetida")
        cur.execute("SAVEPOINT sp_origem")
        with pytest.raises(ErroCarga):  # endpoint PAINEL numa carga SOF_API
            _abrir_requisicao(
                conexao_etl, id_carga, Endpoint.PAINEL_DOTACOES, {"anoReferencia": "2099"}
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_origem")


# ---------------------------------------------------------------------------
# RepositorioDimensoesPsycopg.resolver
# ---------------------------------------------------------------------------


@pytest.mark.integracao
def test_empenho_inferido_de_exercicio_anterior_usa_a_empresa_do_mesmo_ano(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "empenho")
    repo = RepositorioDimensoesPsycopg(conexao_etl)
    k_empenho = chave_empenho(2097, "98", 5)
    k_empresa = chave_empresa(2097, "98")

    sks = repo.resolver([_inferido(k_empenho)], id_carga=id_carga)
    assert set(sks) == {k_empenho, k_empresa}
    consulta = """
        SELECT e.ano_empenho, emp.ano_exercicio, e.nk_empenho, e.objeto
        FROM dw_smdhc.d_empenho e JOIN dw_smdhc.d_empresa emp USING (sk_empresa)
        WHERE e.sk_empenho = %s
    """
    with conexao_etl.cursor() as cur:
        cur.execute(consulta, (sks[k_empenho],))
        assert cur.fetchone() == (2097, 2097, "2097|98|5", None)

    # O membro real completa a MESMA linha; um inferido posterior não apaga o atributo.
    real = MembroDimensao(chave=k_empenho, atributos={"objeto": "COMPRA DE TESTE"}, inferido=False)
    assert repo.resolver([real], id_carga=id_carga)[k_empenho] == sks[k_empenho]
    assert repo.resolver([_inferido(k_empenho)], id_carga=id_carga)[k_empenho] == sks[k_empenho]
    with conexao_etl.cursor() as cur:
        cur.execute(consulta, (sks[k_empenho],))
        assert cur.fetchone() == (2097, 2097, "2097|98|5", "COMPRA DE TESTE")
    assert (
        _escalar(
            conexao_etl, "SELECT COUNT(*) FROM dw_smdhc.d_empenho WHERE nk_empenho = '2097|98|5'"
        )
        == 1
    )

    # Um membro cujo pai é de outro ano nem chega ao banco.
    empresa_2099 = chave_empresa(2099, "98")
    invalido = ChaveNatural(dimensao=Dimensao.EMPENHO, valores=(2097, empresa_2099, 6))
    with pytest.raises(ErroIntegridadeInterna, match="validar_ano_referencias"):
        repo.resolver([_inferido(invalido)], id_carga=id_carga)


@pytest.mark.integracao
def test_credor_scd2_abre_versao_so_com_mudanca_real_e_sem_sobreposicao(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "credor")
    repo = RepositorioDimensoesPsycopg(conexao_etl)
    k_credor = chave_credor(CNPJ_A)

    def membro(**atributos: Any) -> list[MembroDimensao]:
        return [MembroDimensao(chave=k_credor, atributos=atributos, inferido=False)]

    def versoes() -> list[tuple[Any, ...]]:
        with conexao_etl.cursor() as cur:
            cur.execute(
                "SELECT versao, versao_ativa, txt_razao_social, txt_nome_fantasia, "
                "txt_tipo_natureza FROM dw_smdhc.d_credor WHERE num_cpf_cnpj = %s ORDER BY versao",
                (CNPJ_A,),
            )
            return cur.fetchall()

    sk_1 = repo.resolver(
        membro(txt_razao_social="ACME", txt_nome_fantasia="Acme SA", txt_tipo_natureza="J"),
        id_carga=id_carga,
    )[k_credor]

    # Mesmos valores, ou um subconjunto dos atributos: nada muda (sem ping-pong).
    assert (
        repo.resolver(membro(txt_razao_social="ACME", txt_tipo_natureza="J"), id_carga=id_carga)[
            k_credor
        ]
        == sk_1
    )
    assert (
        repo.resolver(
            membro(txt_razao_social="ACME", txt_nome_fantasia="Acme SA", txt_tipo_natureza="J"),
            id_carga=id_carga,
        )[k_credor]
        == sk_1
    )
    assert len(versoes()) == 1

    # Mudança real de valor: versão 2, que herda o nome fantasia que o endpoint não trouxe.
    sk_2 = repo.resolver(
        membro(txt_razao_social="ACME NOVA", txt_tipo_natureza="J"), id_carga=id_carga
    )[k_credor]
    assert sk_2 != sk_1
    assert versoes() == [
        (1, False, "ACME", "Acme SA", "J"),
        (2, True, "ACME NOVA", "Acme SA", "J"),
    ]
    sobrepostos = _escalar(
        conexao_etl,
        """
        SELECT COUNT(*) FROM dw_smdhc.d_credor a
        JOIN dw_smdhc.d_credor b
          ON a.num_cpf_cnpj = b.num_cpf_cnpj AND a.sk_credor < b.sk_credor
        WHERE a.num_cpf_cnpj = %s
          AND tstzrange(a.valido_de, a.valido_ate, '[)')
              && tstzrange(b.valido_de, b.valido_ate, '[)')
        """,
        (CNPJ_A,),
    )
    assert sobrepostos == 0

    # O inferido nunca altera nem abre versão.
    assert repo.resolver([_inferido(k_credor)], id_carga=id_carga)[k_credor] == sk_2
    assert len(versoes()) == 2


@pytest.mark.integracao
def test_dotacao_scd2_com_datas_gravadas_nao_abre_versao_sem_mudanca(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "dotacao")
    repo = RepositorioDimensoesPsycopg(conexao_etl)
    k_dotacao = chave_dotacao(2099, "TESTE.DOTACAO.1")
    atributos: dict[str, Any] = {
        "dt_cria_dotacao": "2099-01-01",
        "criado_na_origem_em": "2099-01-01T10:00:00-03:00",
        "cod_idt_dota_sof": 7,
        "ind_actc_redc": "N",
    }
    membro = MembroDimensao(chave=k_dotacao, atributos=atributos, inferido=False)
    sk = repo.resolver([membro], id_carga=id_carga)[k_dotacao]
    # date/timestamptz voltam do banco com outro tipo e fuso: o hash canônico tem que coincidir.
    assert repo.resolver([membro], id_carga=id_carga)[k_dotacao] == sk
    parcial = MembroDimensao(chave=k_dotacao, atributos={"cod_idt_dota_sof": 7}, inferido=False)
    assert repo.resolver([parcial], id_carga=id_carga)[k_dotacao] == sk
    assert (
        _escalar(
            conexao_etl,
            "SELECT COUNT(*) FROM dw_smdhc.d_dotacao WHERE nk_dotacao = 'TESTE.DOTACAO.1'",
        )
        == 1
    )

    mudou = MembroDimensao(chave=k_dotacao, atributos={"cod_idt_dota_sof": 8}, inferido=False)
    assert repo.resolver([mudou], id_carga=id_carga)[k_dotacao] != sk
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT versao, versao_ativa, cod_idt_dota_sof, dt_cria_dotacao "
            "FROM dw_smdhc.d_dotacao WHERE nk_dotacao = 'TESTE.DOTACAO.1' ORDER BY versao"
        )
        assert cur.fetchall() == [
            (1, False, 7, date(2099, 1, 1)),
            (2, True, 8, date(2099, 1, 1)),  # a data não informada é herdada
        ]


@pytest.mark.integracao
def test_fonte_recurso_usa_unique_nulls_not_distinct(conexao_etl: Connection[Any]) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "fonte")
    repo = RepositorioDimensoesPsycopg(conexao_etl)
    curta = chave_fonte_recurso(2099, "98")
    com_destinacao = chave_fonte_recurso(2099, "98", cod_destinacao_recurso="1")

    primeira = repo.resolver([_inferido(curta)], id_carga=id_carga)[curta]
    assert repo.resolver([_inferido(curta)], id_carga=id_carga)[curta] == primeira
    real = MembroDimensao(
        chave=curta, atributos={"desc_fonte_recurso": "FONTE TESTE"}, inferido=False
    )
    assert repo.resolver([real], id_carga=id_carga)[curta] == primeira
    outra = repo.resolver([_inferido(com_destinacao)], id_carga=id_carga)[com_destinacao]
    assert outra != primeira
    assert (
        _escalar(
            conexao_etl,
            "SELECT COUNT(*) FROM dw_smdhc.d_fonte_recurso "
            "WHERE ano_exercicio = 2099 AND cod_fonte_recurso = '98'",
        )
        == 2
    )

    with conexao_etl.cursor() as cur:  # NULL = NULL na chave: a duplicata é recusada pelo banco
        cur.execute("SAVEPOINT sp_nulls")
        with pytest.raises(errors.UniqueViolation):
            cur.execute(
                "INSERT INTO dw_smdhc.d_fonte_recurso (ano_exercicio, cod_fonte_recurso) "
                "VALUES (2099, '98')"
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_nulls")


# ---------------------------------------------------------------------------
# RepositorioFatosPsycopg: COPY e triggers
# ---------------------------------------------------------------------------


def _linha_despesa(id_carga: int, id_requisicao: int, hash_filtros: str) -> dict[str, Any]:
    return {
        "id_carga": id_carga,
        "id_requisicao": id_requisicao,
        "cod_origem_dado": "SOF_API",
        "hash_filtros": hash_filtros,
        "hash_registro": ZERO,
        "ordinal_registro": 1,
        "ano_dotacao": 2099,
        "mes_dotacao": 3,
        "data_competencia": date(2099, 3, 1),
        "sk_orgao": None,  # dimensão fora do filtro: NULL
        "val_empenhado": Decimal("10.50"),
    }


@pytest.mark.integracao
def test_fatos_inserir_via_copy_e_triggers_de_contexto_e_hash_filtros(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "fatos")
    parametros = {"anoDotacao": "2099", "mesDotacao": "3"}
    id_requisicao = _abrir_requisicao(conexao_etl, id_carga, Endpoint.DESPESAS, parametros)
    fatos = RepositorioFatosPsycopg(conexao_etl)

    assert fatos.inserir("f_despesa_sof_snapshot", []) == 0
    linha = _linha_despesa(id_carga, id_requisicao, hash_parametros(parametros))
    assert fatos.inserir("f_despesa_sof_snapshot", [linha]) == 1
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT sk_orgao, val_empenhado FROM dw_smdhc.f_despesa_sof_snapshot "
            "WHERE id_requisicao = %s",
            (id_requisicao,),
        )
        assert cur.fetchone() == (None, Decimal("10.50"))

    with conexao_etl.cursor() as cur:
        cur.execute("SAVEPOINT sp_hash")
        with pytest.raises(ErroCarga) as hash_errado:
            fatos.inserir(
                "f_despesa_sof_snapshot",
                [{**linha, "ordinal_registro": 2, "hash_filtros": "f" * 128}],
            )
        assert isinstance(hash_errado.value.__cause__, errors.RaiseException)
        assert "hash_filtros" in str(hash_errado.value.__cause__)
        cur.execute("ROLLBACK TO SAVEPOINT sp_hash")

        # Requisição de outro endpoint (empenhos) para uma tabela de despesas.
        outros = {"anoEmpenho": "2099", "mesEmpenho": "3"}
        id_outra = _abrir_requisicao(conexao_etl, id_carga, Endpoint.EMPENHOS, outros)
        cur.execute("SAVEPOINT sp_contexto")
        with pytest.raises(ErroCarga) as contexto_errado:
            fatos.inserir(
                "f_despesa_sof_snapshot",
                [_linha_despesa(id_carga, id_outra, hash_parametros(outros))],
            )
        assert isinstance(contexto_errado.value.__cause__, errors.RaiseException)
        assert "invalido para tabela" in str(contexto_errado.value.__cause__)
        cur.execute("ROLLBACK TO SAVEPOINT sp_contexto")


@pytest.mark.integracao
def test_fatos_liquidacao_sk_empenho_none_grava_menos_um(conexao_etl: Connection[Any]) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.PAINEL, "liquidacao")
    id_requisicao = _abrir_requisicao(
        conexao_etl, id_carga, Endpoint.PAINEL_LIQUIDACOES, {"anoReferencia": "2099"}
    )
    linha = {
        "id_carga": id_carga,
        "id_requisicao": id_requisicao,
        "cod_origem_dado": "PAINEL",
        "sk_empenho": None,
        "ordinal_registro": 1,
        "cod_liquidacao": 1,
        "ano_liquidacao": 2099,
        "hash_registro": ZERO,
    }
    fatos = RepositorioFatosPsycopg(conexao_etl)
    assert fatos.inserir("f_liquidacao", [linha, {**linha, "ordinal_registro": 2}]) == 2
    assert (
        _escalar(
            conexao_etl,
            "SELECT COUNT(*) FROM dw_smdhc.f_liquidacao WHERE id_carga = %s AND sk_empenho = -1",
            (id_carga,),
        )
        == 2
    )


def _pontes_ativas(conn: Connection[Any], sk_contrato: int) -> set[int]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT sk_credor FROM dw_smdhc.b_contrato_credor WHERE sk_contrato = %s AND ativo",
            (sk_contrato,),
        )
        return {int(linha[0]) for linha in cur.fetchall()}


@pytest.mark.integracao
def test_sincronizar_ponte_abre_fecha_e_respeita_a_trigger_de_intervalo(
    conexao_etl: Connection[Any],
) -> None:
    id_carga = _abrir_carga(conexao_etl, OrigemDado.SOF_API, "ponte")
    dimensoes = RepositorioDimensoesPsycopg(conexao_etl)
    fatos = RepositorioFatosPsycopg(conexao_etl)
    k_contrato = ChaveNatural(dimensao=Dimensao.CONTRATO, valores=("2099|98|1",))
    chaves = [chave_credor(c) for c in (CNPJ_A, CNPJ_B, CNPJ_C)]
    sks = dimensoes.resolver(
        [_inferido(k_contrato), *(_inferido(k) for k in chaves)], id_carga=id_carga
    )
    sk_contrato = sks[k_contrato]
    sk_a, sk_b, sk_c = (sks[k] for k in chaves)

    def vinculos(*credores: int) -> list[dict[str, Any]]:
        return [
            {
                "sk_contrato": sk_contrato,
                "sk_credor": sk,
                "cod_origem_dado": "SOF_API",
                "id_carga": id_carga,
            }
            for sk in credores
        ]

    grupo = ("sk_contrato", "cod_origem_dado")
    # Carga 1: A e B (repetir A na lista não duplica o vínculo).
    assert (
        fatos.sincronizar_ponte(
            "b_contrato_credor", vinculos(sk_a, sk_b, sk_a), id_carga=id_carga, colunas_grupo=grupo
        )
        == 2
    )
    assert _pontes_ativas(conexao_etl, sk_contrato) == {sk_a, sk_b}

    # Repetir a mesma carga não muda nada.
    assert (
        fatos.sincronizar_ponte(
            "b_contrato_credor", vinculos(sk_a, sk_b), id_carga=id_carga, colunas_grupo=grupo
        )
        == 0
    )

    # Carga 2, na mesma transação: o fechamento nunca é anterior a valido_de + 1 µs.
    assert (
        fatos.sincronizar_ponte(
            "b_contrato_credor", vinculos(sk_a, sk_c), id_carga=id_carga, colunas_grupo=grupo
        )
        == 1
    )
    assert _pontes_ativas(conexao_etl, sk_contrato) == {sk_a, sk_c}
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT ativo, valido_ate IS NOT NULL, id_carga_fim = %s "
            "FROM dw_smdhc.b_contrato_credor WHERE sk_contrato = %s AND sk_credor = %s",
            (id_carga, sk_contrato, sk_b),
        )
        assert cur.fetchone() == (False, True, True)

        # validar_intervalo_ponte: um vínculo encerrado que se sobrepõe ao de B é recusado.
        cur.execute("SAVEPOINT sp_sobreposicao")
        with pytest.raises(errors.RaiseException):
            cur.execute(
                """
                INSERT INTO dw_smdhc.b_contrato_credor (
                    sk_contrato, sk_credor, cod_origem_dado, id_carga, id_carga_fim,
                    valido_de, valido_ate, ativo
                ) VALUES (%s, %s, 'SOF_API', %s, %s,
                          CURRENT_TIMESTAMP - interval '12 hours',
                          CURRENT_TIMESTAMP + interval '1 hour', FALSE)
                """,
                (sk_contrato, sk_b, id_carga, id_carga),
            )
        cur.execute("ROLLBACK TO SAVEPOINT sp_sobreposicao")

    # Lista vazia no grupo encerra todos os vínculos do contrato.
    assert (
        fatos.sincronizar_ponte(
            "b_contrato_credor",
            [],
            id_carga=id_carga,
            colunas_grupo=grupo,
            grupos=[{"sk_contrato": sk_contrato, "cod_origem_dado": "SOF_API"}],
        )
        == 0
    )
    assert _pontes_ativas(conexao_etl, sk_contrato) == set()


# ---------------------------------------------------------------------------
# ServicoCadastroContratos.aplicar
# ---------------------------------------------------------------------------


class _UnidadeSemCommit:
    """Unidade de trabalho sobre a conexão do teste: nunca confirma (o teste faz ROLLBACK)."""

    def __init__(self, conexao: Connection[Any]) -> None:
        self.carga = RepositorioCargaPsycopg(conexao)
        self.dimensoes = RepositorioDimensoesPsycopg(conexao)
        self.fatos = RepositorioFatosPsycopg(conexao)

    def __enter__(self) -> _UnidadeSemCommit:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


@pytest.mark.integracao
def test_cadastro_de_contrato_grava_carga_cadastro_snapshot_e_pontes(
    conexao_etl: Connection[Any],
) -> None:
    unidade = _UnidadeSemCommit(conexao_etl)
    servico = ServicoCadastroContratosPadrao(lambda: cast(UnidadeDeTrabalho, unidade))
    operador = Operador(identificador=OPERADOR_TESTE)

    def comando(**extras: Any) -> ComandoCadastroContrato:
        return ComandoCadastroContrato(
            ano_contrato=2099,
            nk_contrato="CT-TESTE-1",
            cod_empresa="98",
            cod_orgao="97",
            objeto_contrato="OBJETO DE TESTE",
            data_assinatura=date(2099, 2, 1),
            val_original_contrato=Decimal("1500.00"),
            atributos_extras=extras,
        )

    resultado = servico.aplicar(
        comando(
            credores=[CNPJ_A, CNPJ_B],
            dotacoes=[{"nk_dotacao": "TESTE.CONTRATO.DOT", "percentual_alocacao": "0.5"}],
            coordenacoes=["TESTE-COORD"],
            gestor="Fulano",
        ),
        operador,
    )
    with conexao_etl.cursor() as cur:
        cur.execute(
            "SELECT cod_origem_dado, status FROM dw_smdhc.controle_carga WHERE id_carga = %s",
            (resultado.id_carga,),
        )
        assert cur.fetchone() == ("CADASTRO", "SUCESSO")
        cur.execute(
            "SELECT cod_endpoint, metodo, status_sof FROM dw_smdhc.etl_requisicao "
            "WHERE id_requisicao = %s",
            (resultado.id_requisicao,),
        )
        assert cur.fetchone() == ("CADASTRO_CONTRATOS", "FILE", "OK")
        cur.execute(
            "SELECT payload -> 'comando' ->> 'nk_contrato', payload ->> 'operador' "
            "FROM dw_smdhc.stg_raw_json WHERE id_requisicao = %s",
            (resultado.id_requisicao,),
        )
        assert cur.fetchone() == ("CT-TESTE-1", OPERADOR_TESTE)
        cur.execute(
            "SELECT nk_contrato, ano_contrato, objeto, gestor FROM dw_smdhc.d_contrato "
            "WHERE sk_contrato = %s",
            (resultado.sk_contrato,),
        )
        assert cur.fetchone() == ("2099|CT-TESTE-1", 2099, "OBJETO DE TESTE", "Fulano")
        cur.execute(
            "SELECT valor_principal FROM dw_smdhc.f_contrato_snapshot WHERE sk_contrato = %s",
            (resultado.sk_contrato,),
        )
        assert cur.fetchall() == [(Decimal("1500.00"),)]
    for tabela in ("b_contrato_credor", "b_contrato_dotacao", "b_contrato_coordenacao"):
        ativos = _escalar(
            conexao_etl,
            sql.SQL("SELECT COUNT(*) FROM dw_smdhc.{} WHERE sk_contrato = %s AND ativo")
            .format(sql.Identifier(tabela))
            .as_string(conexao_etl),
            (resultado.sk_contrato,),
        )
        assert ativos == (2 if tabela == "b_contrato_credor" else 1), tabela

    # Segunda aplicação, na mesma transação: a lista de credores vazia encerra os vínculos;
    # as pontes que o comando não menciona continuam como estão.
    segundo = servico.aplicar(comando(credores=[]), operador)
    assert segundo.sk_contrato == resultado.sk_contrato
    assert segundo.id_carga != resultado.id_carga
    assert _pontes_ativas(conexao_etl, resultado.sk_contrato) == set()
    assert (
        _escalar(
            conexao_etl,
            "SELECT COUNT(*) FROM dw_smdhc.b_contrato_dotacao WHERE sk_contrato = %s AND ativo",
            (resultado.sk_contrato,),
        )
        == 1
    )
    assert (
        _escalar(
            conexao_etl,
            "SELECT COUNT(*) FROM dw_smdhc.f_contrato_snapshot WHERE sk_contrato = %s",
            (resultado.sk_contrato,),
        )
        == 2
    )
