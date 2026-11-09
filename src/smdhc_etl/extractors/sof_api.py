"""Cliente da SOF API e extrator de dados."""

from collections.abc import Iterator
from typing import Any


class ClienteSofApi:
    """Cliente da SOF API v4 com gerenciamento de token e retry."""

    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        raise NotImplementedError

    def extrair(self, endpoint: str, parametros: dict[str, str]) -> Iterator[dict[str, Any]]:
        raise NotImplementedError
