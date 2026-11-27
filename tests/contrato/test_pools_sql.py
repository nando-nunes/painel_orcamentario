"""Contrato de ``db.sql``, ``db.pools``, ``db.uow`` e ``db.repositorios`` (sem banco, sem rede).

- ``compilar``: SQL com placeholders ``%(nome)s`` (paramstyle ``pyformat`` do psycopg), valores
  fora do texto e ``params`` imutável.
- ``criar_pool_escrita`` e ``criar_pool_leitura``: pools criados fechados (``open=False``), com a
  senha só em ``kwargs`` e fora de ``repr``, ``str`` e ``conninfo``.
- Repositórios e unidade de trabalho: as classes psycopg satisfazem os ``Protocol`` (conferido pelo
  mypy nas funções ``_como_*``), os métodos de I/O são stubs e o ``repr`` não vaza segredo.

Um fixture automático bloqueia ``socket.connect`` e ``psycopg.Connection.connect``: se algum teste
tentasse conectar, falharia na hora.
"""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest
from psycopg import Connection
from sqlalchemy import insert, select

from smdhc_etl.config import Configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_escrita, criar_pool_leitura
from smdhc_etl.db.repositorios.carga import RepositorioCarga, RepositorioCargaPsycopg
from smdhc_etl.db.repositorios.consultas import RepositorioConsultasPsycopg
from smdhc_etl.db.repositorios.dimensoes import RepositorioDimensoes, RepositorioDimensoesPsycopg
from smdhc_etl.db.repositorios.fatos import RepositorioFatos, RepositorioFatosPsycopg
from smdhc_etl.db.repositorios.leitura import RepositorioLeitura, RepositorioLeituraPsycopg
from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.db.schema_dw import TABELAS
from smdhc_etl.db.sql import compilar
from smdhc_etl.db.uow import UnidadeDeTrabalho, UnidadeDeTrabalhoPsycopg
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao, MembroDimensao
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
from smdhc_etl.domain.tipos import HashSha512
from smdhc_etl.errors import ErroConfiguracao, ErroIntegridadeInterna
from smdhc_etl.utils.hashes import hash_registro

SENHA_ESCRITA = "senha-fake-escrita"
SENHA_LEITURA = "senha-fake-leitura"


@pytest.fixture(autouse=True)
def _sem_rede_e_sem_banco(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


HOST_FICTICIO = "banco-ficticio.test"
BANCO_FICTICIO = "banco_ficticio"
USUARIO_ESCRITA_FICTICIO = "usuario_escrita_ficticio"
USUARIO_LEITURA_FICTICIO = "usuario_leitura_ficticio"


def _cfg(**extra: Any) -> Configuracao:
    base: dict[str, Any] = {
        "db_host": HOST_FICTICIO,
        "db_porta": 5432,
        "db_nome": BANCO_FICTICIO,
        "db_escrita_usuario": USUARIO_ESCRITA_FICTICIO,
        "db_leitura_usuario": USUARIO_LEITURA_FICTICIO,
        "db_escrita_senha": SENHA_ESCRITA,
        "db_leitura_senha": SENHA_LEITURA,
        "db_pool_min": 3,
        "db_pool_max": 7,
        "db_statement_timeout_ms": 12345,
    }
    return Configuracao(_env_file=None, **{**base, **extra})


@pytest.fixture
def pool_escrita() -> PoolConexoes:
    return criar_pool_escrita(_cfg())


@pytest.fixture
def pool_leitura() -> PoolConexoes:
    return criar_pool_leitura(_cfg())


@pytest.fixture
def conexao() -> Connection[Any]:
    """Conexão falsa: os stubs só a guardam; qualquer uso real quebraria o teste."""
    return MagicMock(spec=Connection)


# --- compilar -------------------------------------------------------------------------------

_VIEW = VIEWS_API["vw_dotacao_atual"].tabela_sa
_PLACEHOLDER = re.compile(r"%\((?P<nome>\w+)\)s")


def _select_dotacao() -> Any:
    return (
        select(_VIEW.c.cod_orgao, _VIEW.c.ano_execucao, _VIEW.c.vl_orcado_ano)
        .where(_VIEW.c.cod_orgao == "ORGAO-SENTINELA")
        .where(_VIEW.c.ano_execucao == 20267)
        .where(_VIEW.c.vl_orcado_ano >= Decimal("1500.55"))
        .limit(7351)
    )


def test_compilar_select_usa_placeholders_pyformat_e_deixa_valores_fora_do_sql() -> None:
    """Demo: o SQL compilado de um ``SELECT`` em ``api_smdhc.vw_dotacao_atual``.

    Rode ``.venv/bin/pytest tests/contrato/test_pools_sql.py -k compilar_select -s`` para ver o
    texto e os parâmetros que o psycopg recebe em ``cursor.execute(sql, params)``.
    """
    sql, params = compilar(_select_dotacao())
    print(f"\n--- SQL compilado ---\n{sql}\n--- params ---\n{dict(params)}")

    assert "api_smdhc.vw_dotacao_atual" in sql
    assert sql.lstrip().upper().startswith("SELECT")
    assert "LIMIT %(" in sql
    nomes = _PLACEHOLDER.findall(sql)
    assert len(nomes) == 4
    assert set(nomes) == set(params)
    for literal in ("ORGAO-SENTINELA", "20267", "1500.55", "7351"):
        assert literal not in sql
    assert params["cod_orgao_1"] == "ORGAO-SENTINELA"
    assert params["ano_execucao_1"] == 20267
    assert params["vl_orcado_ano_1"] == Decimal("1500.55")
    assert params["param_1"] == 7351
    assert type(params["vl_orcado_ano_1"]) is Decimal


def test_compilar_nao_usa_outros_paramstyles() -> None:
    sql, _ = compilar(_select_dotacao())
    assert "?" not in sql
    assert re.search(r"(?<!:):[A-Za-z_]", sql) is None  # estilo :nome
    assert "%s" not in sql  # estilo posicional


def test_compilar_devolve_params_imutavel() -> None:
    _, params = compilar(_select_dotacao())
    assert isinstance(params, Mapping)
    assert isinstance(params, MappingProxyType)
    with pytest.raises(TypeError):
        params["cod_orgao_1"] = "outro"  # type: ignore[index]


def test_compilar_insert_simples_usa_placeholders() -> None:
    stmt = insert(TABELAS["f_liquidacao"]).values(
        val_transacao=Decimal("10.55"), vl_inss=None, cod_liquidacao="LIQ-SENTINELA"
    )
    sql, params = compilar(stmt)
    assert sql.startswith("INSERT INTO dw_smdhc.f_liquidacao")
    assert "%(val_transacao)s" in sql
    assert "%(vl_inss)s" in sql
    assert "LIQ-SENTINELA" not in sql
    assert "10.55" not in sql
    assert params["val_transacao"] == Decimal("10.55")
    assert type(params["val_transacao"]) is Decimal
    assert "vl_inss" in params
    assert params["vl_inss"] is None
    assert params["cod_liquidacao"] == "LIQ-SENTINELA"


def test_compilar_in_expande_um_placeholder_por_elemento() -> None:
    """O psycopg não entende ``__[POSTCOMPILE_...]``: a lista do ``IN`` tem de vir expandida."""
    stmt = select(_VIEW.c.cod_orgao).where(_VIEW.c.cod_orgao.in_(["ORG-A", "ORG-B", "ORG-C"]))
    sql, params = compilar(stmt)
    assert "POSTCOMPILE" not in sql
    assert re.search(r"IN \(%\(\w+\)s, %\(\w+\)s, %\(\w+\)s\)", sql) is not None
    assert "ORG-A" not in sql
    assert sorted(params.values()) == ["ORG-A", "ORG-B", "ORG-C"]
    assert set(_PLACEHOLDER.findall(sql)) == set(params)


def test_compilar_nao_depende_de_conexao() -> None:
    """O fixture automático proíbe conectar; compilar funciona mesmo assim."""
    sql, params = compilar(select(_VIEW.c.cod_orgao).limit(1))
    assert sql
    assert params == {"param_1": 1}


def _kwargs(pool: PoolConexoes) -> dict[str, Any]:
    """``kwargs`` do pool como dicionário (o tipo declarado também admite função e ``None``)."""
    kwargs = pool.kwargs
    assert isinstance(kwargs, dict)
    return kwargs


def _conninfo(pool: PoolConexoes) -> str:
    """``conninfo`` do pool como texto (o tipo declarado também admite função)."""
    conninfo = pool.conninfo
    assert isinstance(conninfo, str)
    return conninfo


# --- Pools ----------------------------------------------------------------------------------


def test_pool_escrita_nasce_fechado_com_a_configuracao(pool_escrita: PoolConexoes) -> None:
    assert pool_escrita.closed is True
    assert pool_escrita.name == "smdhc-escrita"
    assert (pool_escrita.min_size, pool_escrita.max_size) == (3, 7)
    assert _kwargs(pool_escrita)["user"] == USUARIO_ESCRITA_FICTICIO
    assert _kwargs(pool_escrita)["password"] == SENHA_ESCRITA


def test_pool_leitura_nasce_fechado_com_a_configuracao(pool_leitura: PoolConexoes) -> None:
    assert pool_leitura.closed is True
    assert pool_leitura.name == "smdhc-leitura"
    assert (pool_leitura.min_size, pool_leitura.max_size) == (3, 7)
    assert _kwargs(pool_leitura)["user"] == USUARIO_LEITURA_FICTICIO
    assert _kwargs(pool_leitura)["password"] == SENHA_LEITURA


def test_pools_usam_usuarios_distintos(
    pool_escrita: PoolConexoes, pool_leitura: PoolConexoes
) -> None:
    assert _kwargs(pool_escrita)["user"] != _kwargs(pool_leitura)["user"]
    assert _kwargs(pool_escrita)["password"] != _kwargs(pool_leitura)["password"]


def test_usuarios_vem_da_configuracao() -> None:
    cfg = _cfg(db_escrita_usuario="login_escrita", db_leitura_usuario="login_leitura")
    assert _kwargs(criar_pool_escrita(cfg))["user"] == "login_escrita"
    assert _kwargs(criar_pool_leitura(cfg))["user"] == "login_leitura"


@pytest.mark.parametrize(
    ("criar", "senha"),
    [(criar_pool_escrita, SENHA_ESCRITA), (criar_pool_leitura, SENHA_LEITURA)],
    ids=["escrita", "leitura"],
)
def test_senha_fica_so_em_kwargs_e_nunca_vaza(criar: Any, senha: str) -> None:
    pool: PoolConexoes = criar(_cfg())
    assert _kwargs(pool)["password"] == senha
    for texto in (repr(pool), str(pool), _conninfo(pool), repr(_kwargs(pool).get("options"))):
        assert senha not in texto
        assert SENHA_ESCRITA not in texto
        assert SENHA_LEITURA not in texto


@pytest.mark.parametrize(
    "criar", [criar_pool_escrita, criar_pool_leitura], ids=["escrita", "leitura"]
)
def test_conninfo_so_tem_host_porta_banco_e_sslmode(criar: Any) -> None:
    conninfo = _conninfo(criar(_cfg()))
    assert "password" not in conninfo
    assert "user" not in conninfo
    for parte in (
        f"host={HOST_FICTICIO}",
        "port=5432",
        f"dbname={BANCO_FICTICIO}",
        "sslmode=disable",
    ):
        assert parte in conninfo


def test_pool_de_leitura_e_somente_leitura_com_statement_timeout(
    pool_leitura: PoolConexoes,
) -> None:
    opcoes: str = _kwargs(pool_leitura)["options"]
    assert "default_transaction_read_only=on" in opcoes
    assert "statement_timeout=12345" in opcoes


def test_pool_de_escrita_tem_statement_timeout_e_nao_e_somente_leitura(
    pool_escrita: PoolConexoes,
) -> None:
    opcoes: str = _kwargs(pool_escrita)["options"]
    assert "statement_timeout=12345" in opcoes
    assert "read_only" not in opcoes


def test_pool_escrita_sem_senha_levanta_erro_de_configuracao() -> None:
    cfg = _cfg(db_escrita_senha=None)
    with pytest.raises(ErroConfiguracao, match="DB_ESCRITA_SENHA") as erro:
        criar_pool_escrita(cfg)
    assert SENHA_LEITURA not in str(erro.value)


def test_pool_leitura_sem_senha_levanta_erro_de_configuracao() -> None:
    cfg = _cfg(db_leitura_senha=None)
    with pytest.raises(ErroConfiguracao, match="DB_LEITURA_SENHA") as erro:
        criar_pool_leitura(cfg)
    assert SENHA_ESCRITA not in str(erro.value)


@pytest.mark.parametrize(
    ("campo", "variavel"),
    [
        ("db_host", "SMDHC_DB_HOST"),
        ("db_nome", "SMDHC_DB_NOME"),
        ("db_escrita_usuario", "SMDHC_DB_ESCRITA_USUARIO"),
    ],
)
def test_pool_sem_dado_de_conexao_levanta_erro_citando_so_o_nome(campo: str, variavel: str) -> None:
    cfg = _cfg(**{campo: None})
    with pytest.raises(ErroConfiguracao, match=variavel) as erro:
        criar_pool_escrita(cfg)
    for texto in (HOST_FICTICIO, BANCO_FICTICIO, SENHA_ESCRITA):
        assert texto not in str(erro.value)


# --- Protocols ------------------------------------------------------------------------------
# Estas funções só compilam (mypy --strict) se a classe satisfizer o Protocol.


def _como_carga(repositorio: RepositorioCarga) -> RepositorioCarga:
    return repositorio


def _como_dimensoes(repositorio: RepositorioDimensoes) -> RepositorioDimensoes:
    return repositorio


def _como_fatos(repositorio: RepositorioFatos) -> RepositorioFatos:
    return repositorio


def _como_leitura(repositorio: RepositorioLeitura) -> RepositorioLeitura:
    return repositorio


def _como_uow(uow: UnidadeDeTrabalho) -> UnidadeDeTrabalho:
    return uow


def test_classes_psycopg_satisfazem_os_protocols(
    conexao: Connection[Any], pool_leitura: PoolConexoes, pool_escrita: PoolConexoes
) -> None:
    carga = RepositorioCargaPsycopg(conexao)
    dimensoes = RepositorioDimensoesPsycopg(conexao)
    fatos = RepositorioFatosPsycopg(conexao)
    leitura = RepositorioLeituraPsycopg(pool_leitura)
    uow = UnidadeDeTrabalhoPsycopg(pool_escrita)
    assert _como_carga(carga) is carga
    assert _como_dimensoes(dimensoes) is dimensoes
    assert _como_fatos(fatos) is fatos
    assert _como_leitura(leitura) is leitura
    assert _como_uow(uow) is uow


# --- Repositórios (comportamento sobre cursor/pool simulados) -------------------------------


def _conexao_com_cursor() -> tuple[MagicMock, MagicMock]:
    conn = MagicMock(spec=Connection)
    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    return conn, cur


def test_repositorio_carga_executa_ciclo_completo_sobre_cursor() -> None:
    conn, cur = _conexao_com_cursor()
    cur.fetchone.side_effect = [(10,), (20,), (30,)]
    cur.rowcount = 1
    repositorio = RepositorioCargaPsycopg(conn)

    id_carga = repositorio.inserir_carga(
        codigo_execucao="SOF_API:empenhos:2026-03:a1b2c3d4",
        origem=OrigemDado.SOF_API,
        tipo=TipoCarga.SNAPSHOT,
        janela=(date(2026, 3, 1), date(2026, 3, 31)),
        parametros={"anoEmpenho": "2026", "mesEmpenho": "3"},
    )
    assert id_carga == 10

    pagina = PaginaBruta(
        pedido=PedidoExtracao(
            endpoint=Endpoint.EMPENHOS,
            parametros={"anoEmpenho": "2026", "mesEmpenho": "3", "codEmpresa": "01"},
        ),
        num_pagina=1,
        metodo=MetodoRequisicao.GET,
        url_sem_credencial="https://sof.exemplo.invalid/v4/empenhos",
        http_status=200,
        status_sof=StatusSof.OK,
        mensagem_sof=None,
        qtd_paginas=1,
        payload={"metadados": {"qtdPaginas": 1}, "lstEmpenhos": [{"nrEmpenho": 1}]},
        registros=[{"nrEmpenho": 1}],
        iniciado_em=datetime(2026, 3, 31, 12, 0, tzinfo=UTC),
        finalizado_em=datetime(2026, 3, 31, 12, 1, tzinfo=UTC),
    )
    id_req = repositorio.inserir_requisicao(
        id_carga=10,
        pagina=pagina,
        hash_parametros=HashSha512("a" * 128),
    )
    assert id_req == 20

    sk_stg = repositorio.inserir_payload(
        id_carga=10,
        id_requisicao=20,
        payload={"lstEmpenhos": []},
        hash_payload=HashSha512("b" * 128),
    )
    assert sk_stg == 30

    assert repositorio.inserir_rejeitados(id_carga=10, id_requisicao=20, rejeitados=[]) == 0
    rejeitado = RegistroRejeitado(
        tabela_destino="f_empenho_snapshot_mensal",
        chave_registro="1",
        dados_rejeitados={"nrEmpenho": 1},
        motivo_erro="valor inválido",
        categoria_erro=CategoriaErro.NORMALIZACAO_VALOR,
    )
    assert (
        repositorio.inserir_rejeitados(id_carga=10, id_requisicao=20, rejeitados=[rejeitado]) == 1
    )
    cur.executemany.assert_called_once()
    cur.executemany.reset_mock()
    assert repositorio.inserir_avisos(id_carga=10, id_requisicao=20, avisos=[]) == 0
    cur.executemany.assert_not_called()
    aviso = rejeitado.model_copy(update={"categoria_erro": CategoriaErro.AVISO_QUALIDADE})
    assert repositorio.inserir_avisos(id_carga=10, id_requisicao=20, avisos=[aviso]) == 1
    sql_aviso, lote_aviso = cur.executemany.call_args.args
    assert "status_correcao" in str(sql_aviso)
    assert lote_aviso[0]["status_correcao"] == "IGNORADO"
    assert lote_aviso[0]["categoria_erro"] == "AVISO_QUALIDADE"

    repositorio.atualizar_status(
        id_carga=10,
        status=StatusCarga.SUCESSO,
        contagens=ContagensCarga(qtd_requisicoes=1, qtd_linhas_lidas=1),
        mensagem_erro=None,
    )
    cur.rowcount = 2
    assert (
        repositorio.encerrar_orfas(
            iniciadas_antes_de=datetime(2026, 3, 31, 6, 0, tzinfo=UTC),
            mensagem_erro="carga interrompida: encerrada como órfã",
        )
        == 2
    )

    with pytest.raises(ErroIntegridadeInterna):
        repositorio.inserir_payload(
            id_carga=10,
            id_requisicao=20,
            payload="invalido",
            hash_payload=HashSha512("b" * 128),
        )
    with pytest.raises(ErroIntegridadeInterna):
        repositorio.atualizar_status(
            id_carga=10,
            status=StatusCarga.EM_ANDAMENTO,
            contagens=ContagensCarga(),
            mensagem_erro=None,
        )


def test_repositorio_dimensoes_resolve_pais_recursivos_e_valida_ano_e_scd2() -> None:
    conn, cur = _conexao_com_cursor()
    repositorio = RepositorioDimensoesPsycopg(conn)
    assert repositorio.resolver([], id_carga=1) == {}

    chave_emp_2024 = ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2024, "01"))
    chave_empenho_2024 = ChaveNatural(
        dimensao=Dimensao.EMPENHO,
        valores=(2024, chave_emp_2024, 100),
    )
    cur.fetchall.side_effect = [
        [(501, 2024, "01")],
        [(901, 2024, 501, 100)],
    ]
    resolvidos = repositorio.resolver(
        [MembroDimensao(chave=chave_empenho_2024, atributos={}, inferido=True)],
        id_carga=1,
    )
    assert resolvidos == {chave_emp_2024: 501, chave_empenho_2024: 901}

    # Violação de ano entre filho (2026) e pai aninhado (2024) falha antes do SQL
    chave_orgao_ano_divergente = ChaveNatural(
        dimensao=Dimensao.ORGAO,
        valores=(2026, chave_emp_2024, "08"),
    )
    with pytest.raises(ErroIntegridadeInterna, match="validar_ano_referencias"):
        repositorio.resolver(
            [MembroDimensao(chave=chave_orgao_ano_divergente, atributos={}, inferido=True)],
            id_carga=1,
        )

    # Referência em atributos sem membro declarado falha antes do SQL
    chave_compromisso = ChaveNatural(
        dimensao=Dimensao.COMPROMISSO_PAGAR,
        valores=("2024|01|999|1||",),
    )
    chave_empenho_ausente = ChaveNatural(
        dimensao=Dimensao.EMPENHO,
        valores=(2024, chave_emp_2024, 999),
    )
    with pytest.raises(ErroIntegridadeInterna, match="não consta dos membros"):
        repositorio.resolver(
            [
                MembroDimensao(
                    chave=chave_compromisso,
                    atributos={"sk_empenho": chave_empenho_ausente},
                    inferido=False,
                )
            ],
            id_carga=1,
        )

    # SCD2 (d_credor): fecha versão ativa quando hash_atributos muda e abre versao + 1
    chave_credor = ChaveNatural(dimensao=Dimensao.CREDOR, valores=("12345678000195",))
    hash_antigo = str(
        hash_registro(
            {
                "cod_idt_credor_sof": None,
                "txt_razao_social": "Razão Antiga",
                "txt_nome_fantasia": None,
                "txt_tipo_natureza": "J",
            }
        )
    )
    cur.fetchall.side_effect = [[(70, 1, hash_antigo, "12345678000195")]]
    cur.fetchone.side_effect = [(datetime(2026, 3, 1, tzinfo=UTC),), (71,)]
    resolvidos_scd2 = repositorio.resolver(
        [
            MembroDimensao(
                chave=chave_credor,
                atributos={"txt_razao_social": "Razão Nova", "txt_tipo_natureza": "J"},
                inferido=False,
            )
        ],
        id_carga=2,
    )
    assert resolvidos_scd2 == {chave_credor: 71}


def test_repositorio_fatos_inserir_copy_e_valor_sk_ausente() -> None:
    conn, cur = _conexao_com_cursor()
    copia = MagicMock()
    cur.copy.return_value.__enter__.return_value = copia
    repositorio = RepositorioFatosPsycopg(conn)

    assert repositorio.inserir("f_liquidacao", []) == 0
    gravadas = repositorio.inserir(
        "f_liquidacao",
        [
            {
                "id_carga": 1,
                "id_requisicao": 2,
                "cod_origem_dado": "PAINEL",
                "sk_empenho": None,
                "sk_credor": None,
                "ordinal_registro": 1,
                "cod_liquidacao": 1001,
                "ano_liquidacao": 2026,
                "hash_registro": "0" * 128,
            }
        ],
    )
    assert gravadas == 1
    copia.write_row.assert_called_once()
    tupla_enviada = copia.write_row.call_args.args[0]
    assert -1 in tupla_enviada  # sk_empenho None -> -1 (MEMBRO_DESCONHECIDO)

    with pytest.raises(ErroIntegridadeInterna, match="Tabela inexistente"):
        repositorio.inserir("f_inexistente", [])
    with pytest.raises(ErroIntegridadeInterna, match="Chave obrigatória"):
        repositorio.inserir(
            "f_reserva_snapshot",
            [{"id_carga": 1, "sk_reserva": None}],
        )


def test_repositorio_leitura_listar_contar_e_verificar_conexao(pool_leitura: PoolConexoes) -> None:
    pool_mock = MagicMock(spec=PoolConexoes)
    conn, cur = _conexao_com_cursor()
    pool_mock.getconn.return_value = conn
    repositorio = RepositorioLeituraPsycopg(pool_mock)
    view = VIEWS_API["vw_dotacao_atual"]

    cur.fetchall.return_value = [tuple(range(len(view.colunas)))]
    linhas = repositorio.listar(view, {"cod_orgao": "08"}, ["cod_orgao"], 10, 0)
    assert len(linhas) == 1
    assert linhas[0]["cod_orgao"] == view.colunas.index("cod_orgao")
    conn.rollback.assert_called()
    pool_mock.putconn.assert_called_with(conn)

    cur.fetchone.return_value = (42,)
    assert repositorio.contar(view, {"cod_orgao": "08"}) == 42

    cur.fetchone.return_value = (1,)
    repositorio.verificar_conexao()

    with pytest.raises(ErroIntegridadeInterna):
        repositorio.listar(view, {"vl_orcado_ano": Decimal("1.00")}, [], 10, 0)
    with pytest.raises(ErroIntegridadeInterna):
        repositorio.listar(view, {}, ["coluna_inexistente"], 10, 0)
    with pytest.raises(ErroIntegridadeInterna):
        repositorio.listar(view, {}, [], 0, 0)
    assert pool_leitura.closed is True


def _pool_com_cursor() -> tuple[MagicMock, MagicMock]:
    """Pool falso cujo ``getconn()`` devolve uma conexão/cursor simulados."""
    pool = MagicMock(spec=PoolConexoes)
    conn, cur = _conexao_com_cursor()
    pool.getconn.return_value = conn
    return pool, cur


_CHAVES_LISTAR_CARGAS = [
    "id_carga",
    "codigo_execucao",
    "cod_origem_dado",
    "iniciado_em",
    "finalizado_em",
    "status",
    "tipo_carga",
    "janela_inicial",
    "janela_final",
    "parametros",
    "qtd_requisicoes",
    "qtd_linhas_lidas",
    "qtd_linhas_inseridas",
    "qtd_linhas_atualizadas",
    "qtd_linhas_rejeitadas",
    "mensagem_erro",
    "qtd_requisicoes_registrada",
    "qtd_requisicoes_ok",
    "qtd_requisicoes_erro",
    "erros_pendentes",
]


def test_listar_cargas_aplica_limit_antes_de_agregar_requisicoes_e_erros() -> None:
    """A CTE ``cargas_recentes`` já limitada é a única fonte das agregações de qualidade.

    Reproduz o que causava o ``QueryCanceled`` por ``statement_timeout`` com
    ``ultimas=250``: ``vw_qualidade_carga`` agregava todo o histórico de ``etl_requisicao`` e
    ``erro_registro_carga`` antes do ``LIMIT`` externo. Aqui o ``LIMIT`` roda primeiro.
    """
    pool, cur = _pool_com_cursor()
    cur.fetchall.return_value = []
    repo = RepositorioConsultasPsycopg(lambda: pool)

    repo.listar_cargas(ultimas=250)

    sql, params = cur.execute.call_args.args
    assert params["param_1"] == 250
    pos_cte_cargas = sql.index("cargas_recentes AS")
    pos_limit = sql.index("LIMIT %(param_1)s")
    pos_cte_requisicoes = sql.index("requisicoes_das_recentes AS")
    pos_cte_erros = sql.index("erros_das_recentes AS")
    assert pos_cte_cargas < pos_limit < pos_cte_requisicoes < pos_cte_erros
    assert "JOIN cargas_recentes ON dw_smdhc.etl_requisicao.id_carga" in sql
    assert "JOIN cargas_recentes ON dw_smdhc.erro_registro_carga.id_carga" in sql


def test_listar_cargas_agrega_requisicoes_e_erros_sem_duplicar_linhas_por_carga() -> None:
    """``etl_requisicao`` e ``erro_registro_carga`` só aparecem agrupados por ``id_carga``.

    Uma carga com muitas requisições e muitos erros não pode gerar mais de uma linha no
    resultado final: a consulta externa só enxerga as CTEs já agregadas, nunca as tabelas de
    auditoria em bruto, então não há produto cartesiano entre elas.
    """
    pool, cur = _pool_com_cursor()
    cur.fetchall.return_value = []
    repo = RepositorioConsultasPsycopg(lambda: pool)

    repo.listar_cargas(ultimas=10)

    sql, _ = cur.execute.call_args.args
    sql_das_ctes, sql_consulta_final = sql.split(")\n SELECT", 1)
    assert "dw_smdhc.etl_requisicao" not in sql_consulta_final
    assert "dw_smdhc.erro_registro_carga" not in sql_consulta_final
    assert "GROUP BY dw_smdhc.etl_requisicao.id_carga" in sql_das_ctes
    assert "GROUP BY dw_smdhc.erro_registro_carga.id_carga" in sql_das_ctes


def test_listar_cargas_usa_coalesce_para_cargas_sem_requisicoes_ou_erros() -> None:
    """``COALESCE(..., 0)`` garante contagem 0 (não ``NULL``) quando não há requisição/erro."""
    pool, cur = _pool_com_cursor()
    cur.fetchall.return_value = [
        (
            1,
            "SOF_API:empresas:2026-03:abcd1234",
            "SOF_API",
            datetime(2026, 3, 1, tzinfo=UTC),
            None,
            "EM_ANDAMENTO",
            "SNAPSHOT",
            None,
            None,
            {},
            0,
            0,
            0,
            0,
            0,
            None,
            0,
            0,
            0,
            0,
        )
    ]
    repo = RepositorioConsultasPsycopg(lambda: pool)

    [carga] = repo.listar_cargas(ultimas=10)

    sql, params = cur.execute.call_args.args
    assert "coalesce(requisicoes_das_recentes.qtd_requisicoes_registrada, %(coalesce_1)s)" in sql
    assert "coalesce(requisicoes_das_recentes.qtd_requisicoes_ok, %(coalesce_2)s)" in sql
    assert "coalesce(requisicoes_das_recentes.qtd_requisicoes_erro, %(coalesce_3)s)" in sql
    assert "coalesce(erros_das_recentes.erros_pendentes, %(coalesce_4)s)" in sql
    assert all(params[f"coalesce_{n}"] == 0 for n in (1, 2, 3, 4))
    assert carga["qtd_requisicoes_registrada"] == 0
    assert carga["qtd_requisicoes_ok"] == 0
    assert carga["qtd_requisicoes_erro"] == 0
    assert carga["erros_pendentes"] == 0


def test_listar_cargas_mantem_as_mesmas_chaves_de_hoje() -> None:
    pool, cur = _pool_com_cursor()
    cur.fetchall.return_value = [tuple(range(len(_CHAVES_LISTAR_CARGAS)))]
    repo = RepositorioConsultasPsycopg(lambda: pool)

    [carga] = repo.listar_cargas(ultimas=10)

    assert list(carga) == _CHAVES_LISTAR_CARGAS


def test_listar_cargas_recusa_ultimas_menor_que_1() -> None:
    pool, _ = _pool_com_cursor()
    repo = RepositorioConsultasPsycopg(lambda: pool)
    with pytest.raises(ErroIntegridadeInterna, match="ultimas deve ser >= 1"):
        repo.listar_cargas(ultimas=0)


def test_detalhar_carga_filtra_por_id_carga_antes_de_agregar_e_nao_usa_a_view() -> None:
    """A CTE ``carga_pedida`` filtra por ``id_carga`` antes de qualquer agregação.

    Reproduz o ``statement_timeout`` das cargas 405, 457 e 509: ``vw_qualidade_carga``
    agregava todo o histórico antes do filtro por ``id_carga``.
    """
    pool, cur = _pool_com_cursor()
    cur.fetchall.return_value = []
    repo = RepositorioConsultasPsycopg(lambda: pool)
    repo.detalhar_carga(405)
    sql, params = cur.execute.call_args_list[0].args
    assert "vw_qualidade_carga" not in sql
    assert 405 in params.values()
    pos_cte_carga = sql.index("carga_pedida AS")
    pos_filtro = sql.index("WHERE dw_smdhc.controle_carga.id_carga = %(id_carga_1)s")
    pos_cte_requisicoes = sql.index("requisicoes_da_pedida AS")
    pos_cte_erros = sql.index("erros_da_pedida AS")
    assert pos_cte_carga < pos_filtro < pos_cte_requisicoes < pos_cte_erros
    assert "JOIN carga_pedida ON dw_smdhc.etl_requisicao.id_carga" in sql
    assert "JOIN carga_pedida ON dw_smdhc.erro_registro_carga.id_carga" in sql
    assert "GROUP BY dw_smdhc.etl_requisicao.id_carga" in sql
    assert "GROUP BY dw_smdhc.erro_registro_carga.id_carga" in sql


def test_detalhar_carga_mantem_as_mesmas_chaves_e_a_ordem_de_hoje() -> None:
    pool, cur = _pool_com_cursor()
    cur.fetchall.side_effect = [[tuple(range(len(_CHAVES_LISTAR_CARGAS)))], [], []]
    repo = RepositorioConsultasPsycopg(lambda: pool)
    resultado = repo.detalhar_carga(1)
    assert list(resultado) == ["carga", "requisicoes", "rejeitados"]
    assert list(resultado["carga"]) == _CHAVES_LISTAR_CARGAS


def test_repr_dos_repositorios_nao_vaza_segredo(
    conexao: Connection[Any], pool_leitura: PoolConexoes, pool_escrita: PoolConexoes
) -> None:
    sem_pool = [
        RepositorioCargaPsycopg(conexao),
        RepositorioDimensoesPsycopg(conexao),
        RepositorioFatosPsycopg(conexao),
    ]
    assert [repr(r) for r in sem_pool] == [
        "RepositorioCargaPsycopg()",
        "RepositorioDimensoesPsycopg()",
        "RepositorioFatosPsycopg()",
    ]
    assert repr(RepositorioLeituraPsycopg(pool_leitura)) == (
        "RepositorioLeituraPsycopg(pool='smdhc-leitura')"
    )
    assert repr(UnidadeDeTrabalhoPsycopg(pool_escrita)) == (
        "UnidadeDeTrabalhoPsycopg(pool='smdhc-escrita')"
    )
    todos = [
        *map(repr, sem_pool),
        repr(RepositorioLeituraPsycopg(pool_leitura)),
        repr(UnidadeDeTrabalhoPsycopg(pool_escrita)),
    ]
    for texto in todos:
        assert SENHA_ESCRITA not in texto
        assert SENHA_LEITURA not in texto


# --- Unidade de trabalho --------------------------------------------------------------------


def test_uow_fora_do_with_recusa_os_repositorios(pool_escrita: PoolConexoes) -> None:
    uow = UnidadeDeTrabalhoPsycopg(pool_escrita)
    with pytest.raises(ErroIntegridadeInterna, match="fora do bloco 'with'"):
        _ = uow.carga
    with pytest.raises(ErroIntegridadeInterna, match="fora do bloco 'with'"):
        _ = uow.dimensoes
    with pytest.raises(ErroIntegridadeInterna, match="fora do bloco 'with'"):
        _ = uow.fatos


def test_uow_construir_nao_abre_o_pool(pool_escrita: PoolConexoes) -> None:
    UnidadeDeTrabalhoPsycopg(pool_escrita)
    assert pool_escrita.closed is True


def test_uow_enter_e_exit_gerenciam_commit_rollback_e_putconn() -> None:
    pool_mock = MagicMock(spec=PoolConexoes)
    conn = MagicMock(spec=Connection)
    pool_mock.getconn.return_value = conn
    uow = UnidadeDeTrabalhoPsycopg(pool_mock)

    with uow as ativa:
        assert isinstance(ativa.carga, RepositorioCargaPsycopg)
        assert isinstance(ativa.dimensoes, RepositorioDimensoesPsycopg)
        assert isinstance(ativa.fatos, RepositorioFatosPsycopg)
        with pytest.raises(ErroIntegridadeInterna, match="reentrada"):
            uow.__enter__()

    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()
    pool_mock.putconn.assert_called_once_with(conn)

    conn_erro = MagicMock(spec=Connection)
    pool_mock.getconn.return_value = conn_erro
    with pytest.raises(RuntimeError, match="falha"), uow:
        raise RuntimeError("falha")
    conn_erro.rollback.assert_called_once()
    conn_erro.commit.assert_not_called()

    # Falha no commit faz rollback e devolve conexão
    conn_falha_commit = MagicMock(spec=Connection)
    conn_falha_commit.commit.side_effect = psycopg.OperationalError("commit falhou")
    pool_mock.getconn.return_value = conn_falha_commit
    with pytest.raises(psycopg.OperationalError), uow:
        pass
    conn_falha_commit.rollback.assert_called_once()

    with pytest.raises(ErroIntegridadeInterna):
        uow.__exit__(None, None, None)


# --- Documentação do Ajuste 2 ---------------------------------------------------------------


@pytest.mark.parametrize(
    "trecho",
    [
        "ErroIntegridadeInterna",
        "inferido",
        "validar_ano_referencias",
        "trg_empenho_validar_ano",
        "antes do COPY",
        "recursiv",
        "pais",
        "ON CONFLICT",
        "SCD2",
    ],
)
def test_docstring_de_resolver_documenta_as_regras_do_ajuste_2(trecho: str) -> None:
    documentacao = RepositorioDimensoesPsycopg.resolver.__doc__
    assert documentacao is not None
    assert trecho.lower() in documentacao.lower()
