"""Ordinal por carga nas tabelas com UNIQUE por ``id_carga`` e merge SCD2 sem ping-pong."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final
from unittest.mock import MagicMock

import pytest
from psycopg import Connection

from smdhc_etl.db.repositorios.dimensoes import (
    RepositorioDimensoesPsycopg,
    _colunas_sk_referencia,
)
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import DIMENSOES, ChaveNatural, Dimensao, MembroDimensao
from smdhc_etl.domain.modelos import ContextoTransformacao
from smdhc_etl.domain.tipos import Competencia, ValorJson
from smdhc_etl.extractors.painel_csv import ler_csv_painel
from smdhc_etl.transformers.registro import TRANSFORMADORES
from smdhc_etl.utils.hashes import hash_registro

# --- offset_ordinal ----------------------------------------------------------------------------

_LIQUIDACOES: Final[list[dict[str, ValorJson]]] = [
    {"codLiquidacao": 1, "anoLiquidacao": 2026},
    {"codLiquidacao": 2, "anoLiquidacao": 2026},
]
_CONTRATOS: Final[list[dict[str, ValorJson]]] = [
    {"codContrato": 5, "anoContrato": 2026, "codEmpresa": "01"},
    {"codContrato": 5, "anoContrato": 2026, "codEmpresa": "01"},
]
_COMPROMISSOS: Final[list[dict[str, ValorJson]]] = [
    {"anoEmpenho": 2024, "numeroEmpenho": 9, "codigoEmpresa": 1, "numeroDocumento": 1},
    {"anoEmpenho": 2024, "numeroEmpenho": 9, "codigoEmpresa": 1, "numeroDocumento": 1},
]
_PARAMETROS_LIQUIDACAO: Final = {"anoEmpenho": "2024", "codEmpenho": "9", "codEmpresa": "1"}


def _ordinais(
    endpoint: Endpoint,
    registros: list[dict[str, ValorJson]],
    offset: int,
    parametros: dict[str, str] | None = None,
) -> list[int]:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=endpoint,
        competencia=Competencia(ano=2026, mes=3),
        offset_ordinal=offset,
        parametros=parametros or {},
    )
    resultado = TRANSFORMADORES[endpoint]().transformar(registros, contexto)
    assert resultado.rejeitados == []
    return [
        linha.ordinal_registro for linha in resultado.linhas if hasattr(linha, "ordinal_registro")
    ]


@pytest.mark.parametrize(
    ("endpoint", "registros", "parametros"),
    [
        (Endpoint.LIQUIDACOES, _LIQUIDACOES, _PARAMETROS_LIQUIDACAO),
        (Endpoint.CONTRATOS, _CONTRATOS, None),
        (Endpoint.COMPROMISSOS_PAGAR, _COMPROMISSOS, None),
    ],
    ids=lambda v: v.value if isinstance(v, Endpoint) else "",
)
def test_ordinal_comeca_depois_do_offset_e_nao_reinicia_entre_paginas(
    endpoint: Endpoint, registros: list[dict[str, ValorJson]], parametros: dict[str, str] | None
) -> None:
    pagina_1 = _ordinais(endpoint, registros, 0, parametros)
    pagina_2 = _ordinais(endpoint, registros, len(registros), parametros)
    assert pagina_1 == [1, 2]
    assert pagina_2 == [3, 4]
    assert not set(pagina_1) & set(pagina_2)


def test_ordinal_do_painel_de_liquidacoes_segue_o_offset() -> None:
    arquivo = Path(__file__).parents[1] / "fixtures" / "painel" / "liquidacoes.csv"
    registros: list[dict[str, ValorJson]] = ler_csv_painel(arquivo)[:2]
    assert _ordinais(Endpoint.PAINEL_LIQUIDACOES, registros, 10) == [11, 12]


def test_offset_nao_altera_tabelas_com_unique_por_requisicao() -> None:
    itens: list[dict[str, ValorJson]] = [{}, {}]
    parametros = {"anoDotacao": "2026", "mesDotacao": "3"}
    assert _ordinais(Endpoint.DESPESAS, itens, 50, parametros) == [1, 2]


# --- SCD2: merge com a versão ativa --------------------------------------------------------------

_CNPJ: Final = "50076064000144"
_K_CREDOR: Final = ChaveNatural(dimensao=Dimensao.CREDOR, valores=(_CNPJ,))
_COLUNAS_CREDOR: Final = DIMENSOES[Dimensao.CREDOR].colunas_atributo


def _hash(atributos: dict[str, Any]) -> str:
    return str(hash_registro({c: atributos.get(c) for c in _COLUNAS_CREDOR}))


def _repositorio(linhas_ativas: list[tuple[Any, ...]]) -> tuple[RepositorioDimensoesPsycopg, Any]:
    conn = MagicMock(spec=Connection)
    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    cur.fetchall.return_value = linhas_ativas
    cur.fetchone.return_value = (72,)
    return RepositorioDimensoesPsycopg(conn), cur


_GRAVADO: Final = {
    "cod_idt_credor_sof": None,
    "txt_razao_social": "ACME",
    "txt_nome_fantasia": "Acme SA",
    "txt_tipo_natureza": "J",
}


def _linha_ativa() -> tuple[Any, ...]:
    return (71, 1, _hash(_GRAVADO), _CNPJ, *(_GRAVADO[c] for c in _COLUNAS_CREDOR))


def test_credor_com_subconjunto_de_atributos_nao_abre_versao_nem_apaga_o_gravado() -> None:
    repositorio, cur = _repositorio([_linha_ativa()])
    membro = MembroDimensao(
        chave=_K_CREDOR,
        atributos={"txt_razao_social": "ACME", "txt_tipo_natureza": "J"},
        inferido=False,
    )
    assert repositorio.resolver([membro], id_carga=3) == {_K_CREDOR: 71}
    assert cur.execute.call_count == 1  # só o SELECT das versões ativas


def test_credor_com_mudanca_real_abre_versao_herdando_os_atributos_ausentes() -> None:
    repositorio, cur = _repositorio([_linha_ativa()])
    membro = MembroDimensao(
        chave=_K_CREDOR,
        atributos={"txt_razao_social": "ACME NOVA", "txt_tipo_natureza": "J"},
        inferido=False,
    )
    assert repositorio.resolver([membro], id_carga=3) == {_K_CREDOR: 72}
    assert cur.execute.call_count == 3  # SELECT, UPDATE que fecha, INSERT da versão 2
    valores_insert = list(cur.execute.call_args_list[2].args[1].values())
    assert "ACME NOVA" in valores_insert
    assert "Acme SA" in valores_insert  # fantasia herdada da versão ativa
    assert 2 in valores_insert  # versao


def test_alternar_dois_endpoints_com_atributos_diferentes_nao_gera_versoes() -> None:
    """``/credores`` (razão, fantasia, tipo) e ``/credoresDeContrato`` (razão, tipo)."""
    de_contrato = MembroDimensao(
        chave=_K_CREDOR,
        atributos={"txt_razao_social": "ACME", "txt_tipo_natureza": "J"},
        inferido=False,
    )
    de_credores = MembroDimensao(
        chave=_K_CREDOR,
        atributos={
            "txt_razao_social": "ACME",
            "txt_nome_fantasia": "Acme SA",
            "txt_tipo_natureza": "J",
        },
        inferido=False,
    )
    for membro in (de_contrato, de_credores, de_contrato, de_credores):
        repositorio, cur = _repositorio([_linha_ativa()])
        assert repositorio.resolver([membro], id_carga=3) == {_K_CREDOR: 71}
        assert cur.execute.call_count == 1


def test_dotacao_com_datas_gravadas_no_banco_nao_muda_o_hash() -> None:
    """``date``/``datetime`` do banco e o texto ISO da fonte têm o mesmo hash canônico."""
    espec = DIMENSOES[Dimensao.DOTACAO]
    chave = ChaveNatural(dimensao=Dimensao.DOTACAO, valores=(2026, "99.99"))
    repositorio, cur = _repositorio([])
    atributos: dict[str, Any] = {
        "dt_cria_dotacao": "2026-01-01",
        "criado_na_origem_em": "2026-01-01T10:00:00-03:00",
        "cod_idt_dota_sof": 7,
    }
    # 1ª carga: sem versão ativa -> insere a versão 1 e devolve o hash gravado.
    cur.fetchone.return_value = (900,)
    repositorio.resolver(
        [MembroDimensao(chave=chave, atributos=atributos, inferido=False)], id_carga=1
    )
    hash_gravado = next(
        v
        for v in cur.execute.call_args_list[-1].args[1].values()
        if isinstance(v, str) and len(v) == 128
    )
    # 2ª carga: o banco devolve date/datetime nas colunas; a mesma fonte não abre versão.
    gravados: dict[str, Any] = {c: None for c in espec.colunas_atributo}
    gravados |= {
        "dt_cria_dotacao": date(2026, 1, 1),
        "criado_na_origem_em": datetime(2026, 1, 1, 13, 0, tzinfo=UTC),
        "cod_idt_dota_sof": 7,
    }
    colunas_ref = _colunas_sk_referencia(espec)
    valores_ref = tuple(-1 for _ in colunas_ref)  # d_dotacao: sk_* de referência ausentes = -1
    repositorio2, cur2 = _repositorio(
        [(900, 1, hash_gravado, 2026, "99.99", *gravados.values(), *valores_ref)]
    )
    repositorio2.resolver(
        [MembroDimensao(chave=chave, atributos=atributos, inferido=False)], id_carga=2
    )
    assert cur2.execute.call_count == 1


def test_credores_de_contrato_grava_credor_e_contrato_so_como_inferidos() -> None:
    contexto = ContextoTransformacao(
        id_carga=1,
        endpoint=Endpoint.CREDORES_DE_CONTRATO,
        competencia=None,
        parametros={"anoExercicio": "2026", "codEmpresa": "1", "codContrato": "5"},
    )
    registro: dict[str, ValorJson] = {
        "numCpfCnpj": _CNPJ,
        "txtRazaoSocial": "ACME",
        "txtTipoNatureza": "J",
    }
    resultado = TRANSFORMADORES[Endpoint.CREDORES_DE_CONTRATO]().transformar([registro], contexto)
    assert resultado.rejeitados == []
    assert len(resultado.linhas) == 1
    assert {m.chave.dimensao for m in resultado.membros} == {Dimensao.CREDOR, Dimensao.CONTRATO}
    assert all(m.inferido and m.atributos == {} for m in resultado.membros)
