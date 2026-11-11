"""Contratos dos registros brutos dos quatro arquivos JSON do painel."""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from smdhc_etl.transformers.registros_painel import (
    RegistroDotacaoPainel,
    RegistroEmpenhoPainel,
    RegistroLiquidacaoPainel,
    RegistroReservaPainel,
)

_RAIZ_PROJETO = Path(__file__).parents[2]
_DIRETORIO_FIXTURES = _RAIZ_PROJETO / "tests" / "fixtures" / "painel"

_CASOS_PAINEL: tuple[tuple[str, type[BaseModel]], ...] = (
    ("dotacoes", RegistroDotacaoPainel),
    ("reservas", RegistroReservaPainel),
    ("empenhos", RegistroEmpenhoPainel),
    ("liquidacoes", RegistroLiquidacaoPainel),
)


def _carregar_json(caminho: Path) -> list[dict[str, Any]]:
    """Carrega JSON sem converter números decimais para ``float`` binário."""
    conteudo = json.loads(caminho.read_text(encoding="utf-8"), parse_float=Decimal)
    assert isinstance(conteudo, list), "a raiz do arquivo deve ser uma lista"
    assert all(isinstance(registro, dict) for registro in conteudo), (
        "todos os itens do arquivo devem ser objetos"
    )
    return conteudo


def _carregar_amostra_autorizada(caminho: Path, nome: str) -> list[dict[str, Any]]:
    """Carrega uma amostra sem expor valores em erros de teste.

    A amostra observada de liquidações não contém apenas o ``]`` final. Para essa amostra,
    acrescentamos exclusivamente esse delimitador em memória e aceitamos o resultado somente
    quando o documento inteiro passa a ser um JSON válido. Qualquer outro erro estrutural é
    rejeitado, e o arquivo autorizado nunca é modificado.
    """
    texto = caminho.read_text(encoding="utf-8")
    try:
        conteudo = json.loads(texto, parse_float=Decimal)
    except json.JSONDecodeError:
        texto_sem_espacos = texto.rstrip()
        if nome != "liquidacoes" or not texto_sem_espacos.endswith("}"):
            raise AssertionError(f"{nome}: estrutura JSON inválida") from None
        try:
            conteudo = json.loads(f"{texto_sem_espacos}]", parse_float=Decimal)
        except json.JSONDecodeError:
            raise AssertionError(
                f"{nome}: truncamento não se limita ao delimitador final da lista"
            ) from None

    if not isinstance(conteudo, list):
        raise AssertionError(f"{nome}: a raiz JSON não é uma lista")
    if not all(isinstance(registro, dict) for registro in conteudo):
        raise AssertionError(f"{nome}: existe item que não é objeto JSON")
    return conteudo


def _aliases(modelo: type[BaseModel]) -> set[str]:
    aliases = {campo.alias for campo in modelo.model_fields.values()}
    assert None not in aliases
    return {alias for alias in aliases if alias is not None}


def _validar_registros_sem_expor_valores(
    nome: str,
    modelo: type[BaseModel],
    registros: list[dict[str, Any]],
) -> None:
    aliases = _aliases(modelo)
    for indice, registro in enumerate(registros):
        chaves = set(registro)
        assert chaves == aliases, (
            f"{nome}: conjunto de chaves divergente no registro de índice {indice}"
        )
        try:
            modelo.model_validate(registro)
        except ValidationError:
            raise AssertionError(
                f"{nome}: tipos inválidos no registro de índice {indice}"
            ) from None


@pytest.mark.parametrize(("nome", "modelo"), _CASOS_PAINEL, ids=[caso[0] for caso in _CASOS_PAINEL])
def test_fixture_sintetica_valida_e_tem_exatamente_os_aliases_do_modelo(
    nome: str,
    modelo: type[BaseModel],
) -> None:
    registros = _carregar_json(_DIRETORIO_FIXTURES / f"{nome}.json")

    _validar_registros_sem_expor_valores(nome, modelo, registros)


def test_fixtures_sinteticas_cobrem_explicitamente_os_casos_de_borda() -> None:
    dotacoes = _carregar_json(_DIRETORIO_FIXTURES / "dotacoes.json")
    empenhos = _carregar_json(_DIRETORIO_FIXTURES / "empenhos.json")
    liquidacoes = _carregar_json(_DIRETORIO_FIXTURES / "liquidacoes.json")

    assert dotacoes[0]["ORCADO_ATUAL"] == "61511,59"
    assert dotacoes[0]["ORCADO_DISPONIVEL"] == 90000
    assert dotacoes[0]["SALDO_DOTACAO"] == ""
    assert dotacoes[0]["SALDO_EMPENHADO"] == 0
    assert liquidacoes[0]["ORGAOUNIDADE"] == Decimal("78.1")
    assert type(liquidacoes[0]["ORGAOUNIDADE"]) is Decimal
    assert {registro["COD_TIP_DOC"] for registro in empenhos} >= {"CPF", "CNPJ"}
    assert any(registro["COD_NAT_CRDR"] == "E" for registro in empenhos)


@pytest.mark.parametrize(("nome", "modelo"), _CASOS_PAINEL, ids=[caso[0] for caso in _CASOS_PAINEL])
def test_amostra_autorizada_valida_e_tem_exatamente_os_aliases_do_modelo(
    nome: str,
    modelo: type[BaseModel],
) -> None:
    diretorio_configurado = os.environ.get("SMDHC_AMOSTRAS_DIR")
    if diretorio_configurado is None:
        pytest.skip("SMDHC_AMOSTRAS_DIR não definida")

    diretorio = Path(diretorio_configurado)
    encontrados = sorted(diretorio.glob(f"gestao_orcamentaria_{nome}*.json"))
    assert len(encontrados) == 1, (
        f"{nome}: esperado um arquivo autorizado; encontrados {len(encontrados)}"
    )
    registros = _carregar_amostra_autorizada(encontrados[0], nome)

    _validar_registros_sem_expor_valores(nome, modelo, registros)


_CAMPOS_DO_EMPENHO = ("ANO_EPH", "COD_EPH")


def _liquidacao_com(**alteracoes: Any) -> RegistroLiquidacaoPainel:
    base = _carregar_json(_DIRETORIO_FIXTURES / "liquidacoes.json")[0]
    return RegistroLiquidacaoPainel.model_validate({**base, **alteracoes})


@pytest.mark.parametrize("campo", _CAMPOS_DO_EMPENHO)
@pytest.mark.parametrize("valor", [None, "", "2024", "x", 2024, 0, -1])
def test_liquidacao_aceita_none_texto_e_inteiro_em_ano_e_codigo_do_empenho(
    campo: str, valor: int | str | None
) -> None:
    registro = _liquidacao_com(**{campo: valor})
    atributo = "ano_eph" if campo == "ANO_EPH" else "cod_eph"
    assert getattr(registro, atributo) == valor


@pytest.mark.parametrize("campo", _CAMPOS_DO_EMPENHO)
def test_liquidacao_aceita_chave_ausente_em_ano_e_codigo_do_empenho(campo: str) -> None:
    base = _carregar_json(_DIRETORIO_FIXTURES / "liquidacoes.json")[0]
    del base[campo]
    registro = RegistroLiquidacaoPainel.model_validate(base)
    assert getattr(registro, campo.lower()) is None


@pytest.mark.parametrize("campo", _CAMPOS_DO_EMPENHO)
@pytest.mark.parametrize("valor", [2024.0, Decimal("2024"), True, False, [2024]])
def test_liquidacao_continua_recusando_float_decimal_e_bool_em_ano_e_codigo_do_empenho(
    campo: str, valor: object
) -> None:
    with pytest.raises(ValidationError):
        _liquidacao_com(**{campo: valor})


def test_liquidacao_continua_exigindo_os_demais_campos() -> None:
    base = _carregar_json(_DIRETORIO_FIXTURES / "liquidacoes.json")[0]
    del base["COD_IDT_EMP_SOF"]
    with pytest.raises(ValidationError):
        RegistroLiquidacaoPainel.model_validate(base)
