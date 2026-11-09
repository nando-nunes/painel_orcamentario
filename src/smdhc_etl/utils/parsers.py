"""Parsers para transformar os dados dos JSONs nos formatos do DW."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol


class ParserMonetario(Protocol):
    """Protocolo para parser de valores monetários."""

    def valor_monetario(self, valor: Any) -> Decimal | None: ...


class ParserCodigo(Protocol):
    """Protocolo para parser de códigos."""

    def codigo(self, valor: Any, largura: int) -> str | None: ...

    def orgao_unidade(self, valor: Any) -> str | None: ...

    def fonte_recurso(self, valor: Any) -> str | None: ...

    def data(self, valor: Any) -> date | None: ...

    def data_hora(self, valor: Any) -> datetime | None: ...

    def documento(self, valor: Any) -> str | None: ...

    def processo_digitos(self, valor: Any) -> str | None: ...

    def indicador(self, valor: Any) -> bool | None: ...
