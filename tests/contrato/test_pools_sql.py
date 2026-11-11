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
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Any
from unittest.mock import MagicMock

import pytest
from psycopg import Connection
from sqlalchemy import insert, select

from smdhc_etl.config import Configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_escrita, criar_pool_leitura
from smdhc_etl.db.repositorios.carga import RepositorioCarga, RepositorioCargaPsycopg
from smdhc_etl.db.repositorios.dimensoes import RepositorioDimensoes, RepositorioDimensoesPsycopg
from smdhc_etl.db.repositorios.fatos import RepositorioFatos, RepositorioFatosPsycopg
from smdhc_etl.db.repositorios.leitura import RepositorioLeitura, RepositorioLeituraPsycopg
from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.db.schema_dw import TABELAS
from smdhc_etl.db.sql import compilar
from smdhc_etl.db.uow import UnidadeDeTrabalho, UnidadeDeTrabalhoPsycopg
from smdhc_etl.domain.enums import OrigemDado, StatusCarga, TipoCarga
from smdhc_etl.domain.modelos import ContagensCarga
from smdhc_etl.errors import ErroConfiguracao, ErroIntegridadeInterna

SENHA_ESCRITA = "senha-fake-escrita"
SENHA_LEITURA = "senha-fake-leitura"
_QUALQUER: Any = None
"""Argumento que os stubs nunca leem: eles levantam ``NotImplementedError`` antes de usá-lo."""


@pytest.fixture(autouse=True)
def _sem_rede_e_sem_banco(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


def _cfg(**extra: Any) -> Configuracao:
    base: dict[str, Any] = {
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
    assert _kwargs(pool_escrita)["user"] == "smdhc_etl"
    assert _kwargs(pool_escrita)["password"] == SENHA_ESCRITA


def test_pool_leitura_nasce_fechado_com_a_configuracao(pool_leitura: PoolConexoes) -> None:
    assert pool_leitura.closed is True
    assert pool_leitura.name == "smdhc-leitura"
    assert (pool_leitura.min_size, pool_leitura.max_size) == (3, 7)
    assert _kwargs(pool_leitura)["user"] == "smdhc_api_leitura"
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
    for parte in ("host=127.0.0.1", "port=54321", "dbname=app_production", "sslmode=disable"):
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
    cfg = Configuracao(_env_file=None, db_leitura_senha=SENHA_LEITURA)
    with pytest.raises(ErroConfiguracao, match="DB_ESCRITA_SENHA") as erro:
        criar_pool_escrita(cfg)
    assert SENHA_LEITURA not in str(erro.value)


def test_pool_leitura_sem_senha_levanta_erro_de_configuracao() -> None:
    cfg = Configuracao(_env_file=None, db_escrita_senha=SENHA_ESCRITA)
    with pytest.raises(ErroConfiguracao, match="DB_LEITURA_SENHA") as erro:
        criar_pool_leitura(cfg)
    assert SENHA_ESCRITA not in str(erro.value)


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


# --- Stubs de I/O ---------------------------------------------------------------------------


def test_repositorio_carga_stubs_levantam_not_implemented(conexao: Connection[Any]) -> None:
    repositorio = RepositorioCargaPsycopg(conexao)
    with pytest.raises(NotImplementedError):
        repositorio.inserir_carga(
            codigo_execucao="exec-1",
            origem=OrigemDado.SOF_API,
            tipo=TipoCarga.SNAPSHOT,
            janela=(date(2026, 1, 1), date(2026, 1, 31)),
            parametros={},
        )
    with pytest.raises(NotImplementedError):
        repositorio.inserir_requisicao(id_carga=1, pagina=_QUALQUER, hash_parametros=_QUALQUER)
    with pytest.raises(NotImplementedError):
        repositorio.inserir_payload(id_carga=1, id_requisicao=1, payload={}, hash_payload=_QUALQUER)
    with pytest.raises(NotImplementedError):
        repositorio.inserir_rejeitados(id_carga=1, id_requisicao=1, rejeitados=[])
    with pytest.raises(NotImplementedError):
        repositorio.atualizar_status(
            id_carga=1,
            status=StatusCarga.SUCESSO,
            contagens=ContagensCarga(),
            mensagem_erro=None,
        )


def test_repositorio_dimensoes_resolver_levanta_not_implemented(conexao: Connection[Any]) -> None:
    with pytest.raises(NotImplementedError):
        RepositorioDimensoesPsycopg(conexao).resolver([], id_carga=1)


def test_repositorio_fatos_inserir_levanta_not_implemented(conexao: Connection[Any]) -> None:
    with pytest.raises(NotImplementedError):
        RepositorioFatosPsycopg(conexao).inserir("f_liquidacao", [])


def test_repositorio_leitura_stubs_levantam_not_implemented(pool_leitura: PoolConexoes) -> None:
    repositorio = RepositorioLeituraPsycopg(pool_leitura)
    view = VIEWS_API["vw_dotacao_atual"]
    with pytest.raises(NotImplementedError):
        repositorio.listar(view, {}, [], 10, 0)
    with pytest.raises(NotImplementedError):
        repositorio.contar(view, {})
    with pytest.raises(NotImplementedError):
        repositorio.verificar_conexao()
    assert pool_leitura.closed is True  # nada abriu o pool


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


def test_uow_enter_e_exit_sao_stubs(pool_escrita: PoolConexoes) -> None:
    uow = UnidadeDeTrabalhoPsycopg(pool_escrita)
    with pytest.raises(NotImplementedError), uow:
        pytest.fail("o corpo do with não deve executar")
    with pytest.raises(NotImplementedError):
        uow.__exit__(None, None, None)
    assert pool_escrita.closed is True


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
