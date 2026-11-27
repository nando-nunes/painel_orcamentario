"""Contrato de ``db.schema_dw``, ``db.schema_api`` e ``valor_sk_ausente`` com o DDL.

O oráculo é ``apoio.ddl_catalogo`` (leitura estática de ``referencias/ddl/dw_smdhc_v5.1.0.sql``).
Nenhum teste abre conexão: os módulos só declaram metadados do SQLAlchemy Core.

- ``schema_dw``: as 55 tabelas, com as mesmas colunas na mesma ordem, ``nullable``, tipo base,
  comprimento, precisão e escala, chave primária, ``Identity`` e ``Computed``. A view
  ``vw_qualidade_carga`` não está no oráculo (ele só expõe as views de ``api_smdhc``); suas
  colunas saem do ``CREATE VIEW`` por uma regex mínima neste arquivo.
- ``schema_api``: as 22 views, com os mesmos nomes e colunas, e o registro ``VIEWS_API``.
- ``valor_sk_ausente``: ``-1`` para ``sk_*`` ``NOT NULL`` e ``None`` para ``sk_*`` anulável, sempre
  derivado do oráculo.
"""

from __future__ import annotations

import ast
import dataclasses
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import pytest
from apoio.ddl_catalogo import Catalogo, Coluna, Tabela, carregar_catalogo, ler_ddl
from sqlalchemy import (
    BIGINT,
    BOOLEAN,
    CHAR,
    DATE,
    INTEGER,
    NUMERIC,
    SMALLINT,
    TEXT,
    TIMESTAMP,
    VARCHAR,
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.types import TypeEngine

from smdhc_etl.db import schema_api, schema_dw
from smdhc_etl.db.schema_api import METADATA as METADATA_API
from smdhc_etl.db.schema_api import VIEWS_API, EspecView
from smdhc_etl.db.schema_dw import (
    METADATA,
    METADATA_VIEWS,
    TABELAS,
    VIEW_QUALIDADE_CARGA,
    valor_sk_ausente,
)
from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO
from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.transformers.facts import MODELOS_FATO, MODELOS_PONTE

_MODELOS = (*MODELOS_FATO, *MODELOS_PONTE)

_CLASSES_POR_TIPO: dict[str, tuple[type[TypeEngine[Any]], ...]] = {
    "BIGINT": (BigInteger, BIGINT),
    "INT": (Integer, INTEGER),
    "SMALLINT": (SmallInteger, SMALLINT),
    "TEXT": (Text, TEXT),
    "BOOLEAN": (Boolean, BOOLEAN),
    "DATE": (Date, DATE),
    "TIMESTAMPTZ": (DateTime, TIMESTAMP),
    "JSONB": (JSONB,),
    "UUID": (UUID,),
    "VARCHAR": (String, VARCHAR),
    "CHAR": (CHAR,),
    "NUMERIC": (Numeric, NUMERIC),
}
_RE_TIPO = re.compile(r"^(?P<base>[A-Z]+)(?:\((?P<args>[\d,\s]+)\))?$")


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _normalizar(texto: str) -> str:
    return " ".join(texto.split())


def _tipo_ddl(catalogo: Catalogo, coluna: Coluna) -> tuple[str, tuple[int, ...]]:
    """Tipo base e argumentos numéricos da coluna; os domínios viram o tipo base."""
    tipo = coluna.tipo
    if tipo.startswith("dw_smdhc."):
        tipo = catalogo.dominio(tipo.removeprefix("dw_smdhc.")).tipo
    achado = _RE_TIPO.match(tipo)
    assert achado is not None, f"tipo fora do padrão no DDL: {tipo!r}"
    argumentos = achado["args"]
    numeros = tuple(int(n) for n in argumentos.split(",")) if argumentos else ()
    return achado["base"], numeros


def _conferir_tipo(real: Column[Any], esperada: Coluna, catalogo: Catalogo) -> None:
    """Falha se tipo base, comprimento, precisão, escala ou fuso de ``real`` diferem do DDL."""
    base, numeros = _tipo_ddl(catalogo, esperada)
    onde = f"{real.table.name}.{real.name} ({esperada.tipo})"
    tipo = real.type
    assert type(tipo) in _CLASSES_POR_TIPO[base], f"{onde}: tipo SQLAlchemy {type(tipo)!r}"
    if base in {"VARCHAR", "CHAR"}:
        assert isinstance(tipo, String)
        assert tipo.length == numeros[0], f"{onde}: comprimento {tipo.length}"
    elif base == "NUMERIC":
        assert isinstance(tipo, Numeric)
        assert (tipo.precision, tipo.scale) == numeros, f"{onde}: {tipo.precision},{tipo.scale}"
    elif base == "TIMESTAMPTZ":
        assert isinstance(tipo, DateTime)
        assert tipo.timezone is True, f"{onde}: TIMESTAMPTZ exige timezone=True"
    elif base == "TEXT":
        assert isinstance(tipo, String)
        assert tipo.length is None, f"{onde}: TEXT não tem comprimento"


# --- schema_dw: tabelas e colunas -----------------------------------------------------------


def test_schema_dw_tem_as_mesmas_55_tabelas_do_ddl(catalogo: Catalogo) -> None:
    nomes_ddl = {t.nome for t in catalogo.tabelas}
    nomes_metadata = {t.name for t in METADATA.tables.values()}
    assert len(nomes_ddl) == 55
    assert nomes_metadata == nomes_ddl
    assert set(TABELAS) == nomes_ddl
    assert all(t.schema == "dw_smdhc" for t in METADATA.tables.values())
    assert all(TABELAS[n] is METADATA.tables[f"dw_smdhc.{n}"] for n in TABELAS)


def test_metadata_views_so_tem_vw_qualidade_carga_fora_das_55(catalogo: Catalogo) -> None:
    assert {t.name for t in METADATA_VIEWS.tables.values()} == {"vw_qualidade_carga"}
    assert VIEW_QUALIDADE_CARGA is METADATA_VIEWS.tables["dw_smdhc.vw_qualidade_carga"]
    assert "vw_qualidade_carga" not in TABELAS
    assert "vw_qualidade_carga" not in {t.nome for t in catalogo.tabelas}


def test_tabelas_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        TABELAS["x"] = TABELAS["f_liquidacao"]  # type: ignore[index]


def test_dominios_mapeiam_para_o_tipo_base(catalogo: Catalogo) -> None:
    assert catalogo.dominio("hash_sha512").tipo == "VARCHAR(128)"
    assert catalogo.dominio("valor_monetario").tipo == "NUMERIC(18,2)"
    hash_ = TABELAS["etl_requisicao"].columns["hash_parametros"].type
    assert isinstance(hash_, String)
    assert hash_.length == 128
    monetario = TABELAS["f_liquidacao"].columns["val_transacao"].type
    assert isinstance(monetario, Numeric)
    assert (monetario.precision, monetario.scale) == (18, 2)


def test_schema_dw_cobre_todos_os_tipos_do_ddl(catalogo: Catalogo) -> None:
    """Garante que ``_CLASSES_POR_TIPO`` não deixa tipo do DDL sem conferência."""
    bases = {_tipo_ddl(catalogo, c)[0] for t in catalogo.tabelas for c in t.colunas}
    assert bases <= set(_CLASSES_POR_TIPO)


@pytest.mark.parametrize("nome", list(TABELAS), ids=str)
def test_colunas_na_mesma_ordem_e_com_o_mesmo_nullable(catalogo: Catalogo, nome: str) -> None:
    esperada = catalogo.tabela(nome)
    real = TABELAS[nome]
    assert [c.name for c in real.columns] == list(esperada.nomes_colunas)
    for coluna in esperada.colunas:
        assert real.columns[coluna.nome].nullable is (not coluna.nao_nulo), (
            f"{nome}.{coluna.nome}: nullable difere do DDL"
        )


@pytest.mark.parametrize("nome", list(TABELAS), ids=str)
def test_tipos_comprimentos_precisao_e_escala_batem_com_o_ddl(
    catalogo: Catalogo, nome: str
) -> None:
    for coluna in catalogo.tabela(nome).colunas:
        _conferir_tipo(TABELAS[nome].columns[coluna.nome], coluna, catalogo)


@pytest.mark.parametrize("nome", list(TABELAS), ids=str)
def test_chave_primaria_bate_com_o_ddl(catalogo: Catalogo, nome: str) -> None:
    esperada = catalogo.tabela(nome)
    assert tuple(c.name for c in TABELAS[nome].primary_key.columns) == esperada.chave_primaria


@pytest.mark.parametrize("nome", list(TABELAS), ids=str)
def test_identity_e_computed_batem_com_o_ddl(catalogo: Catalogo, nome: str) -> None:
    for coluna in catalogo.tabela(nome).colunas:
        real = TABELAS[nome].columns[coluna.nome]
        onde = f"{nome}.{coluna.nome}"
        if coluna.identidade:
            assert real.identity is not None, f"{onde}: falta Identity"
            assert real.identity.always is (coluna.geracao == "ALWAYS"), f"{onde}: always/default"
        else:
            assert real.identity is None, f"{onde}: Identity não existe no DDL"
        if coluna.armazenada:
            assert real.computed is not None, f"{onde}: falta Computed"
            assert real.computed.persisted is True, f"{onde}: Computed precisa ser STORED"
            assert coluna.expressao_geracao is not None
            assert _normalizar(str(real.computed.sqltext)) == _normalizar(
                coluna.expressao_geracao
            ), f"{onde}: expressão gerada difere do DDL"
        else:
            assert real.computed is None, f"{onde}: Computed não existe no DDL"


def test_ha_identity_always_by_default_e_computed_para_conferir(catalogo: Catalogo) -> None:
    """Evita que os testes de ``Identity`` e ``Computed`` passem sem conferir nada."""
    colunas = [c for t in catalogo.tabelas for c in t.colunas]
    assert {c.geracao for c in colunas if c.identidade} == {"ALWAYS", "BY DEFAULT"}
    assert sum(c.armazenada for c in colunas) >= 3


# --- schema_dw: vw_qualidade_carga ----------------------------------------------------------


def _itens_select_vw_qualidade_carga() -> list[str]:
    """Itens do ``SELECT`` de ``dw_smdhc.vw_qualidade_carga``, lidos do DDL por regex mínima.

    O oráculo só expõe as views de ``api_smdhc``. Cada item do ``SELECT`` começa em linha nova com
    4 espaços de recuo; as linhas de continuação têm recuo maior.
    """
    ddl = ler_ddl()
    achado = re.search(
        r"CREATE\s+VIEW\s+dw_smdhc\.vw_qualidade_carga\s+AS\s+SELECT\s+(?P<corpo>.*?)\n\s*FROM\s",
        ddl,
        re.DOTALL | re.IGNORECASE,
    )
    assert achado is not None, "CREATE VIEW dw_smdhc.vw_qualidade_carga não encontrado no DDL"
    itens = re.split(r",[ \t]*\n(?= {4}\S)", achado["corpo"].strip())
    return [_normalizar(item) for item in itens]


def _nome_do_item(item: str) -> str:
    alias = re.search(r"\bAS\s+(\w+)$", item)
    return alias[1] if alias else item.split(".")[-1]


def test_vw_qualidade_carga_tem_as_colunas_do_ddl_na_ordem() -> None:
    """As colunas da view saem do ``CREATE VIEW``; o oráculo não expõe views de ``dw_smdhc``."""
    esperadas = [_nome_do_item(item) for item in _itens_select_vw_qualidade_carga()]
    assert len(esperadas) == 11
    assert [c.name for c in VIEW_QUALIDADE_CARGA.columns] == esperadas


def test_vw_qualidade_carga_herda_tipos_de_controle_carga_e_conta_em_bigint(
    catalogo: Catalogo,
) -> None:
    """Colunas ``c.<coluna>`` herdam tipo e ``nullable`` de ``controle_carga``; ``COUNT`` é BIGINT.

    Os ``COUNT(...)`` nunca devolvem ``NULL``, então essas colunas são ``NOT NULL``.
    """
    controle = catalogo.tabela("controle_carga")
    herdadas = contagens = 0
    for item in _itens_select_vw_qualidade_carga():
        real = VIEW_QUALIDADE_CARGA.columns[_nome_do_item(item)]
        origem = re.match(r"^c\.(\w+)(?: AS \w+)?$", item)
        if origem is not None:
            esperada = controle.coluna(origem[1])
            _conferir_tipo(real, esperada, catalogo)
            assert real.nullable is (not esperada.nao_nulo), real.name
            herdadas += 1
        else:
            assert item.startswith("COUNT("), item
            assert type(real.type) is BigInteger, real.name
            assert real.nullable is False, real.name
            contagens += 1
    assert (herdadas, contagens) == (7, 4)


# --- schema_api -----------------------------------------------------------------------------


def test_schema_api_tem_as_22_views_do_oraculo_na_mesma_ordem(catalogo: Catalogo) -> None:
    nomes_ddl = [v.nome for v in catalogo.views_api]
    assert len(nomes_ddl) == 22
    assert list(VIEWS_API) == nomes_ddl
    assert {t.name for t in METADATA_API.tables.values()} == set(nomes_ddl)
    assert len(METADATA_API.tables) == 22


@pytest.mark.parametrize("nome", list(VIEWS_API), ids=str)
def test_view_tem_as_mesmas_colunas_do_oraculo_na_mesma_ordem(
    catalogo: Catalogo, nome: str
) -> None:
    esperadas = catalogo.view(nome).colunas
    espec = VIEWS_API[nome]
    assert tuple(c.name for c in espec.tabela_sa.columns) == esperadas
    assert espec.colunas == esperadas


@pytest.mark.parametrize("nome", list(VIEWS_API), ids=str)
def test_espec_view_e_coerente(nome: str) -> None:
    espec = VIEWS_API[nome]
    assert espec.nome == nome
    assert espec.recurso == nome.removeprefix("vw_")
    assert not espec.recurso.startswith("vw_")
    assert espec.tabela_sa.name == nome
    assert espec.tabela_sa.schema == "api_smdhc"
    assert espec.tabela_sa is METADATA_API.tables[f"api_smdhc.{nome}"]
    assert espec.ordenacao_padrao
    assert len(set(espec.ordenacao_padrao)) == len(espec.ordenacao_padrao)
    assert set(espec.ordenacao_padrao) <= set(espec.colunas)


@pytest.mark.parametrize("nome", list(VIEWS_API), ids=str)
def test_colunas_filtraveis_sao_exatamente_as_nao_numeric(nome: str) -> None:
    espec = VIEWS_API[nome]
    nao_numeric = tuple(c.name for c in espec.tabela_sa.columns if not isinstance(c.type, Numeric))
    assert espec.colunas_filtraveis == nao_numeric
    excluidas = set(espec.colunas) - set(espec.colunas_filtraveis)
    assert all(isinstance(espec.tabela_sa.columns[n].type, Numeric) for n in excluidas)


def test_recursos_sao_unicos() -> None:
    recursos = [e.recurso for e in VIEWS_API.values()]
    assert len(recursos) == len(set(recursos)) == 22


def test_filtraveis_cobrem_tipos_nao_numeric_e_excluem_os_numeric() -> None:
    """Amostra concreta, para o teste de regra acima não depender só da própria regra."""
    dotacao = VIEWS_API["vw_dotacao_atual"]
    assert "cod_orgao" in dotacao.colunas_filtraveis
    assert "data_competencia" in dotacao.colunas_filtraveis
    assert "sk_fato_dotacao_sof" in dotacao.colunas_filtraveis
    assert "ano_exercicio" in dotacao.colunas_filtraveis
    assert "mes_referencia" in dotacao.colunas_filtraveis
    assert "vl_orcado_ano" not in dotacao.colunas_filtraveis
    credor = VIEWS_API["vw_catalogo_credor"]
    assert "versao_ativa" in credor.colunas_filtraveis
    assert "sk_credor" in credor.colunas_filtraveis
    compromisso = VIEWS_API["vw_compromisso_pagar_atual"]
    assert "numero_sei" in compromisso.colunas_filtraveis
    assert "numero_documento_digitos" in compromisso.colunas_filtraveis
    assert type(compromisso.tabela_sa.columns["numero_sei"].type) is Text
    assert type(compromisso.tabela_sa.columns["numero_documento_digitos"].type) is Text
    assert "val_em_aberto" not in compromisso.colunas_filtraveis


def test_espec_view_e_congelada() -> None:
    espec = VIEWS_API["vw_dotacao_atual"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        espec.nome = "outra"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        espec.colunas = ()  # type: ignore[misc]
    assert dataclasses.is_dataclass(EspecView)


def test_views_api_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        VIEWS_API["vw_nova"] = VIEWS_API["vw_dotacao_atual"]  # type: ignore[index]
    with pytest.raises(TypeError):
        del VIEWS_API["vw_dotacao_atual"]  # type: ignore[attr-defined]


# --- Isolamento: o caminho de leitura não importa schema_dw ---------------------------------

_SRC = Path(schema_api.__file__).resolve().parents[2]
_ALVO_PROIBIDO = "smdhc_etl.db.schema_dw"


def _arquivo_do_modulo(modulo: str) -> Path | None:
    base = _SRC.joinpath(*modulo.split("."))
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    pacote = base / "__init__.py"
    return pacote if pacote.is_file() else None


def _importados_diretos(arquivo: Path) -> Iterator[str]:
    """Módulos ``smdhc_etl.*`` citados por ``import`` e ``from ... import`` (por AST)."""
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            yield from (a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module and no.level == 0:
            yield no.module
            yield from (f"{no.module}.{a.name}" for a in no.names)


def _fecho_de_imports(inicial: str) -> set[str]:
    """Todos os módulos ``smdhc_etl.*`` que importar ``inicial`` carregaria, sem executar nada."""
    visitados: set[str] = set()
    pendentes = [inicial]
    while pendentes:
        modulo = pendentes.pop()
        partes = modulo.split(".")
        # Importar a.b.c carrega também os pacotes a e a.b.
        for i in range(1, len(partes) + 1):
            candidato = ".".join(partes[:i])
            arquivo = _arquivo_do_modulo(candidato)
            if candidato in visitados or arquivo is None:
                continue
            visitados.add(candidato)
            pendentes.extend(m for m in _importados_diretos(arquivo) if m.startswith("smdhc_etl"))
    return visitados


def test_schema_api_nao_importa_schema_dw() -> None:
    fecho = _fecho_de_imports("smdhc_etl.db.schema_api")
    assert "smdhc_etl.db.schema_api" in fecho
    assert _ALVO_PROIBIDO not in fecho
    assert schema_dw.__name__ == _ALVO_PROIBIDO  # o nome proibido é mesmo o do módulo real


def test_repositorio_leitura_nao_importa_schema_dw_nem_direta_nem_indiretamente() -> None:
    fecho = _fecho_de_imports("smdhc_etl.db.repositorios.leitura")
    assert {"smdhc_etl.db.schema_api", "smdhc_etl.db.pools"} <= fecho
    assert _ALVO_PROIBIDO not in fecho


# --- valor_sk_ausente -----------------------------------------------------------------------


def _pares_sk(tabelas: Iterable[str]) -> list[tuple[str, str]]:
    return [(t, c.name) for t in tabelas for c in TABELAS[t].columns if c.name.startswith("sk_")]


_TABELAS_FATO_E_PONTE = [m.TABELA for m in _MODELOS]
_PARES_FATO_E_PONTE = _pares_sk(_TABELAS_FATO_E_PONTE)
_PARES_TODAS = _pares_sk(list(TABELAS))


def _esperado(tabela: Tabela, coluna: str) -> int | None:
    return None if not tabela.coluna(coluna).nao_nulo else MEMBRO_DESCONHECIDO


def test_pares_sk_do_schema_sao_os_do_oraculo(catalogo: Catalogo) -> None:
    do_ddl = {(t.nome, c.nome) for t in catalogo.tabelas for c in t.colunas if c.nome[:3] == "sk_"}
    assert set(_PARES_TODAS) == do_ddl
    assert len(_PARES_TODAS) == len(do_ddl) == 183


@pytest.mark.parametrize(("tabela", "coluna"), _PARES_FATO_E_PONTE, ids=lambda p: str(p))
def test_valor_sk_ausente_de_fatos_e_pontes_vem_do_nullable_do_ddl(
    catalogo: Catalogo, tabela: str, coluna: str
) -> None:
    assert valor_sk_ausente(tabela, coluna) == _esperado(catalogo.tabela(tabela), coluna)


@pytest.mark.parametrize(
    ("tabela", "coluna"),
    [par for par in _PARES_TODAS if par not in set(_PARES_FATO_E_PONTE)],
    ids=lambda p: str(p),
)
def test_valor_sk_ausente_de_dimensoes_vem_do_nullable_do_ddl(
    catalogo: Catalogo, tabela: str, coluna: str
) -> None:
    """Vale para as demais tabelas também, por ex. ``d_tempo.sk_tempo`` (gerada, anulável)."""
    assert valor_sk_ausente(tabela, coluna) == _esperado(catalogo.tabela(tabela), coluna)


def test_fatos_e_pontes_cobrem_as_13_fatos_e_5_pontes() -> None:
    assert len(MODELOS_FATO) == 13
    assert len(MODELOS_PONTE) == 5
    assert {t for t, _ in _PARES_FATO_E_PONTE} == set(_TABELAS_FATO_E_PONTE)


def test_valor_sk_ausente_usa_menos_um_nas_colunas_not_null() -> None:
    assert valor_sk_ausente("f_liquidacao", "sk_empenho") == -1
    assert valor_sk_ausente("f_liquidacao", "sk_empenho") == MEMBRO_DESCONHECIDO
    assert valor_sk_ausente("f_despesa_credor_sof_snapshot", "sk_credor") == -1
    assert valor_sk_ausente("f_empenho_snapshot_mensal", "sk_empenho") == -1


def test_valor_sk_ausente_nas_anulaveis_dos_snapshots_sof(catalogo: Catalogo) -> None:
    for nome, quantidade in (
        ("f_despesa_sof_snapshot", 12),
        ("f_despesa_credor_sof_snapshot", 14),
    ):
        anulaveis = [
            c.nome
            for c in catalogo.tabela(nome).colunas
            if c.nome.startswith("sk_") and not c.nao_nulo
        ]
        assert len(anulaveis) == quantidade, nome
        assert all(valor_sk_ausente(nome, c) is None for c in anulaveis), nome


def test_valor_sk_ausente_concorda_com_o_modelo_de_facts(catalogo: Catalogo) -> None:
    """Todo ``sk_*`` opcional (default ``None``) do modelo tem -1 ou ``None`` conforme o DDL."""
    verificados = 0
    for modelo in _MODELOS:
        tabela = catalogo.tabela(modelo.TABELA)
        for campo, info in modelo.model_fields.items():
            if campo.startswith("sk_") and not info.is_required() and info.default is None:
                esperado = None if not tabela.coluna(campo).nao_nulo else -1
                assert valor_sk_ausente(modelo.TABELA, campo) == esperado, (
                    f"{modelo.TABELA}.{campo}"
                )
                verificados += 1
    assert verificados > 50


def test_valor_sk_ausente_recusa_tabela_inexistente() -> None:
    with pytest.raises(ErroIntegridadeInterna, match="f_inexistente"):
        valor_sk_ausente("f_inexistente", "sk_empenho")
    with pytest.raises(ErroIntegridadeInterna):
        valor_sk_ausente("dw_smdhc.f_liquidacao", "sk_empenho")  # nome sem o schema
    with pytest.raises(ErroIntegridadeInterna):
        valor_sk_ausente("vw_qualidade_carga", "id_carga")  # view não é uma das 57 tabelas


def test_valor_sk_ausente_recusa_coluna_inexistente() -> None:
    with pytest.raises(ErroIntegridadeInterna, match="sk_inexistente"):
        valor_sk_ausente("f_liquidacao", "sk_inexistente")


def test_valor_sk_ausente_recusa_coluna_que_nao_e_sk() -> None:
    with pytest.raises(ErroIntegridadeInterna, match="cod_liquidacao"):
        valor_sk_ausente("f_liquidacao", "cod_liquidacao")


@pytest.mark.parametrize(
    ("tabela", "coluna"),
    [("f_inexistente", "sk_x"), ("f_liquidacao", "sk_x"), ("f_liquidacao", "cod_liquidacao")],
)
def test_mensagem_de_erro_so_cita_nomes(tabela: str, coluna: str) -> None:
    with pytest.raises(ErroIntegridadeInterna) as erro:
        valor_sk_ausente(tabela, coluna)
    mensagem = str(erro.value)
    assert tabela in mensagem or coluna in mensagem
    for vazamento in ("Column(", "Table(", "MetaData", "Identity", "Traceback", "password"):
        assert vazamento not in mensagem
