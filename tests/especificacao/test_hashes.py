"""Especificação de ``utils.hashes``, com os valores esperados calculados por hashlib e hmac.

Os valores esperados saem de bytes literais (o JSON canônico escrito à mão) e de ``hashlib`` e
``hmac``, nunca da implementação. Os stubs levantam ``NotImplementedError``; por isso cada caso é
um ``xfail`` estrito que vira backlog da fase seguinte.
"""

import hashlib
import hmac
from decimal import Decimal
from typing import Any

import pytest

from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao
from smdhc_etl.errors import ErroConfiguracao, ErroNormalizacao
from smdhc_etl.utils.hashes import (
    hash_atributos,
    hash_parametros,
    hash_payload,
    hash_registro,
    hmac_documento,
    json_canonico,
    sha512_hex,
)

AINDA_NAO_IMPLEMENTADO = pytest.mark.xfail(
    raises=NotImplementedError, strict=True, reason="utils.hashes ainda é stub"
)


def _sha512(dados: bytes) -> str:
    return hashlib.sha512(dados).hexdigest()


# --- json_canonico -----------------------------------------------------------------------------

_CANONICO_OK: list[tuple[Any, bytes]] = [
    ({"b": 1, "a": "x"}, b'{"a":"x","b":1}'),
    ({"a": [1, None, True, False]}, b'{"a":[1,null,true,false]}'),
    ({"v": Decimal("61511.59")}, b'{"v":61511.59}'),
    ({"v": Decimal("1.50")}, b'{"v":1.50}'),
    ({"v": Decimal("1E+2")}, b'{"v":100}'),
    ({"n": "Ação"}, '{"n":"Ação"}'.encode()),
    ({"o": {"z": 1, "a": 2}}, b'{"o":{"a":2,"z":1}}'),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _CANONICO_OK, ids=repr)
def test_json_canonico_bytes(valor: Any, esperado: bytes) -> None:
    assert json_canonico(valor) == esperado


_CANONICO_ERRO: list[Any] = [
    {"v": Decimal("NaN")},
    {"v": Decimal("Infinity")},
    {"v": 1.5},
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _CANONICO_ERRO, ids=repr)
def test_json_canonico_rejeita_valor_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        json_canonico(valor)


# --- sha512_hex --------------------------------------------------------------------------------


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("dados", [b"", b"abc"], ids=repr)
def test_sha512_hex(dados: bytes) -> None:
    assert sha512_hex(dados) == hashlib.sha512(dados).hexdigest()


# --- hash_parametros ---------------------------------------------------------------------------

_PARAMETROS_OK: list[tuple[dict[str, str], bytes]] = [
    (
        {"anoExercicio": "2026", "mesInicial": "1"},
        b'{"anoExercicio":"2026","mesInicial":"1"}',
    ),
    (
        # Ordem de inserção diferente, mesmos bytes do exemplo anterior.
        {"mesInicial": "1", "anoExercicio": "2026"},
        b'{"anoExercicio":"2026","mesInicial":"1"}',
    ),
    ({}, b"{}"),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("parametros", "canonico"), _PARAMETROS_OK, ids=repr)
def test_hash_parametros(parametros: dict[str, str], canonico: bytes) -> None:
    assert hash_parametros(parametros) == _sha512(canonico)


@AINDA_NAO_IMPLEMENTADO
def test_hash_parametros_valor_diferente_muda_hash() -> None:
    assert hash_parametros({"anoExercicio": "2025"}) != hash_parametros({"anoExercicio": "2026"})


# --- hash_payload ------------------------------------------------------------------------------

_PAYLOAD_OK: list[tuple[Any, bytes]] = [
    (
        {"metadados": {"qtdPaginas": 1}, "lstEmpenhos": []},
        b'{"lstEmpenhos":[],"metadados":{"qtdPaginas":1}}',
    ),
    ([{"b": 1, "a": 2}], b'[{"a":2,"b":1}]'),
    (None, b"null"),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("payload", "canonico"), _PAYLOAD_OK, ids=repr)
def test_hash_payload(payload: Any, canonico: bytes) -> None:
    assert hash_payload(payload) == _sha512(canonico)


# --- hash_registro -----------------------------------------------------------------------------

_REGISTRO_OK: list[tuple[dict[str, Any], bytes]] = [
    (
        {"COD_EPH": 25867, "VAL_MVTO_EPH": "61511,59"},
        b'{"COD_EPH":25867,"VAL_MVTO_EPH":"61511,59"}',
    ),
    (
        # Ordem das chaves diferente, mesmos bytes do exemplo anterior.
        {"VAL_MVTO_EPH": "61511,59", "COD_EPH": 25867},
        b'{"COD_EPH":25867,"VAL_MVTO_EPH":"61511,59"}',
    ),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("registro", "canonico"), _REGISTRO_OK, ids=repr)
def test_hash_registro(registro: dict[str, Any], canonico: bytes) -> None:
    assert hash_registro(registro) == _sha512(canonico)


@AINDA_NAO_IMPLEMENTADO
def test_hash_registro_valor_diferente_muda_hash() -> None:
    assert hash_registro({"COD_EPH": 25867}) != hash_registro({"COD_EPH": 25868})


# --- hash_atributos ----------------------------------------------------------------------------

_ATRIBUTOS_OK: list[tuple[dict[str, Any], bytes]] = [
    (
        {"txt_razao_social": "ACME", "txt_tipo_natureza": "J"},
        b'{"txt_razao_social":"ACME","txt_tipo_natureza":"J"}',
    ),
    (
        # Ordem das chaves diferente, mesmos bytes do exemplo anterior.
        {"txt_tipo_natureza": "J", "txt_razao_social": "ACME"},
        b'{"txt_razao_social":"ACME","txt_tipo_natureza":"J"}',
    ),
    (
        {"sk_orgao": ChaveNatural(dimensao=Dimensao.ORGAO, valores=(2026, "08"))},
        b'{"sk_orgao":{"dimensao":"d_orgao","valores":[2026,"08"]}}',
    ),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("atributos", "canonico"), _ATRIBUTOS_OK, ids=repr)
def test_hash_atributos(atributos: dict[str, Any], canonico: bytes) -> None:
    assert hash_atributos(atributos) == _sha512(canonico)


@AINDA_NAO_IMPLEMENTADO
def test_hash_atributos_valor_diferente_muda_hash() -> None:
    assert hash_atributos({"txt_razao_social": "ACME"}) != hash_atributos(
        {"txt_razao_social": "ACME LTDA"}
    )


# --- hmac_documento ----------------------------------------------------------------------------

_DOC = "12345678909"


@AINDA_NAO_IMPLEMENTADO
def test_hmac_documento_segredo() -> None:
    esperado = hmac.new(b"segredo", b"12345678909", hashlib.sha512).hexdigest()
    assert hmac_documento(_DOC, "segredo") == esperado


@AINDA_NAO_IMPLEMENTADO
def test_hmac_documento_chave_diferente_muda_hash() -> None:
    esperado = hmac.new(b"outro", b"12345678909", hashlib.sha512).hexdigest()
    resultado = hmac_documento(_DOC, "outro")
    assert resultado == esperado
    assert resultado != hmac_documento(_DOC, "segredo")


@AINDA_NAO_IMPLEMENTADO
def test_hmac_documento_difere_do_sha512_puro() -> None:
    assert hmac_documento(_DOC, "segredo") != _sha512(b"12345678909")


@AINDA_NAO_IMPLEMENTADO
def test_hmac_documento_chave_vazia() -> None:
    with pytest.raises(ErroConfiguracao):
        hmac_documento(_DOC, "")
