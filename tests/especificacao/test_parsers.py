"""Especificação de ``utils.parsers``, com casos esperados em ``xfail`` estrito.

Cada caso vem de um exemplo da docstring da função. Os stubs levantam ``NotImplementedError`` antes
de qualquer comparação, então o ``xfail`` estrito continua válido nos casos de erro (o
``pytest.raises`` não captura ``NotImplementedError``).

Os parâmetros são ``Any`` porque ``ValorJson`` exclui ``float`` e alguns casos de erro usam
``float`` de propósito.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from smdhc_etl.errors import ErroNormalizacao
from smdhc_etl.utils.parsers import (
    codigo,
    conta_despesa,
    data,
    data_hora,
    documento,
    fonte_recurso,
    indicador,
    item_despesa,
    orgao_unidade,
    processo_digitos,
    valor_monetario,
)

AINDA_NAO_IMPLEMENTADO = pytest.mark.xfail(
    raises=NotImplementedError, strict=True, reason="utils.parsers ainda é stub"
)

# --- valor_monetario ---------------------------------------------------------------------------

_VALOR_MONETARIO_OK: list[tuple[Any, Decimal | None]] = [
    ("61511,59", Decimal("61511.59")),
    ("442,79", Decimal("442.79")),
    ("0,5", Decimal("0.50")),
    ("-198,12", Decimal("-198.12")),
    (90000, Decimal("90000.00")),
    (0, Decimal("0.00")),
    (Decimal("16580488"), Decimal("16580488.00")),
    (Decimal("30000.5"), Decimal("30000.50")),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _VALOR_MONETARIO_OK, ids=repr)
def test_valor_monetario(valor: Any, esperado: Decimal | None) -> None:
    resultado = valor_monetario(valor)
    assert resultado == esperado
    if esperado is not None:
        assert resultado is not None
        assert resultado.as_tuple().exponent == -2


_VALOR_MONETARIO_ERRO: list[Any] = [1.5, "1,234", Decimal("1.234"), "61511.59", "abc", True]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _VALOR_MONETARIO_ERRO, ids=repr)
def test_valor_monetario_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        valor_monetario(valor)


# --- codigo ------------------------------------------------------------------------------------

_CODIGO_OK: list[tuple[Any, int, str | None]] = [
    (8, 2, "08"),
    ("8", 2, "08"),
    ("08", 2, "08"),
    (0, 2, "00"),
    (241, 3, "241"),
    (4023, 4, "4023"),
    (14, 2, "14"),
    (123, 2, "123"),
    ("", 2, None),
    (None, 2, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "largura", "esperado"), _CODIGO_OK, ids=repr)
def test_codigo(valor: Any, largura: int, esperado: str | None) -> None:
    assert codigo(valor, largura) == esperado


_CODIGO_ERRO: list[tuple[Any, int]] = [(Decimal("8.1"), 2), ("A1", 2), (-1, 2)]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "largura"), _CODIGO_ERRO, ids=repr)
def test_codigo_invalido(valor: Any, largura: int) -> None:
    with pytest.raises(ErroNormalizacao):
        codigo(valor, largura)


@AINDA_NAO_IMPLEMENTADO
def test_codigo_largura_menor_que_um() -> None:
    with pytest.raises(ValueError, match="largura"):
        codigo(8, 0)


# --- fonte_recurso -----------------------------------------------------------------------------

_FONTE_RECURSO_OK: list[tuple[Any, str | None]] = [
    (None, None),
    ("", None),
    ("00.1.500.9001", "00.1.500.9001"),
    ("8", "08"),
    (8, "08"),
    ("08", "08"),
    (0, "00"),
    (123, "123"),
    ("8.1", "8.1"),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _FONTE_RECURSO_OK, ids=repr)
def test_fonte_recurso(valor: Any, esperado: str | None) -> None:
    assert fonte_recurso(valor) == esperado


_FONTE_RECURSO_ERRO: list[Any] = [8.1, Decimal("8.1"), "00.1.a", "8.", ".8", "0" * 31, -1]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _FONTE_RECURSO_ERRO, ids=repr)
def test_fonte_recurso_invalida(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        fonte_recurso(valor)


# --- conta_despesa -----------------------------------------------------------------------------

_CONTA_DESPESA_OK: list[tuple[Any, str | None]] = [
    (33503900, "33503900"),
    (33903900, "33903900"),
    ("339039", "339039"),
    (339039, "339039"),
    ("33503900", "33503900"),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _CONTA_DESPESA_OK, ids=repr)
def test_conta_despesa(valor: Any, esperado: str | None) -> None:
    assert conta_despesa(valor) == esperado


_CONTA_DESPESA_ERRO: list[Any] = [33503, 335039001, "33.50.39", Decimal("33503900.5")]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _CONTA_DESPESA_ERRO, ids=repr)
def test_conta_despesa_invalida(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        conta_despesa(valor)


# --- item_despesa ------------------------------------------------------------------------------


@pytest.mark.skip(reason="forma canônica/regra a definir")
def test_item_despesa_comum_as_duas_formas() -> None:
    """Só o comportamento comum às duas formas candidatas, até a decisão sobre a forma canônica."""
    assert item_despesa(None) is None
    assert item_despesa("") is None
    for invalido in (1.5, Decimal("7.5"), True, "A7"):
        with pytest.raises(ErroNormalizacao):
            item_despesa(invalido)  # type: ignore[arg-type]


# --- orgao_unidade -----------------------------------------------------------------------------

_ORGAO_UNIDADE_OK: list[tuple[Any, tuple[str, str] | None]] = [
    (Decimal("78.1"), ("78", "10")),
    (Decimal("34.1"), ("34", "10")),
    (Decimal("78.10"), ("78", "10")),
    (Decimal("8.01"), ("08", "01")),
    (Decimal("34.0"), ("34", "00")),
    ("78.1", ("78", "10")),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _ORGAO_UNIDADE_OK, ids=repr)
def test_orgao_unidade(valor: Any, esperado: tuple[str, str] | None) -> None:
    assert orgao_unidade(valor) == esperado


_ORGAO_UNIDADE_ERRO: list[Any] = [78.1, 78, Decimal("78.123"), "78,1"]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _ORGAO_UNIDADE_ERRO, ids=repr)
def test_orgao_unidade_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        orgao_unidade(valor)


# --- data --------------------------------------------------------------------------------------

_DATA_OK: list[tuple[Any, date | None]] = [
    ("2026-11-04", date(2026, 11, 4)),
    ("2026-10-28T00:00:00", date(2026, 10, 28)),
    ("04/11/2026", date(2026, 11, 4)),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _DATA_OK, ids=repr)
def test_data(valor: Any, esperado: date | None) -> None:
    assert data(valor) == esperado


_DATA_ERRO: list[Any] = ["2026-02-30", "31/04/2026", "11/04/26", 20261104]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _DATA_ERRO, ids=repr)
def test_data_invalida(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        data(valor)


# --- data_hora ---------------------------------------------------------------------------------

_FUSO = ZoneInfo("America/Sao_Paulo")

_DATA_HORA_OK: list[tuple[Any, datetime | None]] = [
    (
        "2026-10-29T12:12:51.232562",
        datetime(2026, 10, 29, 12, 12, 51, 232562, tzinfo=_FUSO),
    ),
    (
        "2026-10-29T12:12:56.77549",
        datetime(2026, 10, 29, 12, 12, 56, 775490, tzinfo=_FUSO),
    ),
    ("2026-10-28T00:00:00", datetime(2026, 10, 28, 0, 0, tzinfo=_FUSO)),
    ("2026-10-29T15:12:51Z", datetime(2026, 10, 29, 12, 12, 51, tzinfo=_FUSO)),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _DATA_HORA_OK, ids=repr)
def test_data_hora(valor: Any, esperado: datetime | None) -> None:
    resultado = data_hora(valor, _FUSO)
    assert resultado == esperado
    if esperado is not None:
        assert resultado is not None
        assert resultado.tzinfo is _FUSO


_DATA_HORA_ERRO: list[Any] = ["2026-10-28", "2026-10-29T25:00:00", "29/10/2026 12:12"]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _DATA_HORA_ERRO, ids=repr)
def test_data_hora_invalida(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        data_hora(valor, _FUSO)


# --- documento ---------------------------------------------------------------------------------

_DOCUMENTO_OK: list[tuple[Any, str | None]] = [
    ("50.076.064/0001-44", "50076064000144"),
    ("39.277.486/0001-45", "39277486000145"),
    ("123.456.789-09", "12345678909"),
    ("12345678909", "12345678909"),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _DOCUMENTO_OK, ids=repr)
def test_documento(valor: Any, esperado: str | None) -> None:
    assert documento(valor) == esperado


_DOCUMENTO_ERRO: list[Any] = ["123.456.789", "12345678A09", 12345678909]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _DOCUMENTO_ERRO, ids=repr)
def test_documento_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        documento(valor)


# --- processo_digitos --------------------------------------------------------------------------

_PROCESSO_DIGITOS_OK: list[tuple[Any, int | None]] = [
    ("6074.2025/0008665-5", 6074202500086655),
    (6074202300091884, 6074202300091884),
    ("6074202300091884", 6074202300091884),
    ("0000-0.000.000-0", None),
    ("000000000000", None),
    (0, None),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _PROCESSO_DIGITOS_OK, ids=repr)
def test_processo_digitos(valor: Any, esperado: int | None) -> None:
    assert processo_digitos(valor) == esperado


_PROCESSO_DIGITOS_ERRO: list[Any] = ["6074.2025/ABC", "1234567890123456789", -1, Decimal("6074.5")]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _PROCESSO_DIGITOS_ERRO, ids=repr)
def test_processo_digitos_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        processo_digitos(valor)


# --- indicador ---------------------------------------------------------------------------------

_INDICADOR_OK: list[tuple[Any, str | None]] = [
    ("S", "S"),
    ("N", "N"),
    ("s", "S"),
    (" n ", "N"),
    (True, "S"),
    (False, "N"),
    ("", None),
    (None, None),
]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize(("valor", "esperado"), _INDICADOR_OK, ids=repr)
def test_indicador(valor: Any, esperado: str | None) -> None:
    assert indicador(valor) == esperado


_INDICADOR_ERRO: list[Any] = ["X", "SIM", 1]


@AINDA_NAO_IMPLEMENTADO
@pytest.mark.parametrize("valor", _INDICADOR_ERRO, ids=repr)
def test_indicador_invalido(valor: Any) -> None:
    with pytest.raises(ErroNormalizacao):
        indicador(valor)
