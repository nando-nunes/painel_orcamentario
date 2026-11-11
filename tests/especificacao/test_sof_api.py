"""Especificação de ``extractors.sof_api``: paginação e URL sem credencial com respx."""

from __future__ import annotations

from typing import Final

import httpx
import pytest
import respx

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.extractors.sof_api import ClienteSofApi

_BASE_URL: Final = "https://sof.teste.local/v4"
_TOKEN_DE_TESTE: Final = "token-ficticio-sof-2d618e"  # noqa: S105


def _configuracao() -> Configuracao:
    return Configuracao(
        _env_file=None,
        sof_api_base_url=_BASE_URL,
        sof_api_token=_TOKEN_DE_TESTE,
    )


def _pedido_despesas() -> PedidoExtracao:
    return PedidoExtracao(
        endpoint=Endpoint.DESPESAS,
        parametros={"anoDotacao": "2026", "mesDotacao": "5"},
    )


def _resposta_sof(qtd_paginas: int, codigo: str) -> dict[str, object]:
    return {
        "metadados": {
            "txtStatus": "OK",
            "txtMensagemErro": None,
            "qtdPaginas": qtd_paginas,
        },
        "lstDespesas": [{"codDespesa": codigo}],
    }


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="extrair ainda é stub")
@respx.mock
def test_extrair_percorre_todas_as_paginas_sem_rede_real() -> None:
    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[
            httpx.Response(200, json=_resposta_sof(2, "primeira")),
            httpx.Response(200, json=_resposta_sof(2, "segunda")),
        ]
    )

    with httpx.Client() as http:
        paginas = list(ClienteSofApi(_configuracao(), http).extrair(_pedido_despesas()))

    assert [pagina.num_pagina for pagina in paginas] == [1, 2]
    assert [pagina.registros for pagina in paginas] == [
        [{"codDespesa": "primeira"}],
        [{"codDespesa": "segunda"}],
    ]
    assert rota.call_count == 2
    assert [chamada.request.url.params["numPagina"] for chamada in rota.calls] == ["1", "2"]


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="extrair ainda é stub")
@respx.mock
def test_url_sem_credencial_da_pagina_nao_contem_token_sof() -> None:
    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        return_value=httpx.Response(200, json=_resposta_sof(1, "unica"))
    )

    with httpx.Client() as http:
        pagina = next(ClienteSofApi(_configuracao(), http).extrair(_pedido_despesas()))

    assert pagina.url_sem_credencial is not None
    assert _TOKEN_DE_TESTE not in pagina.url_sem_credencial
    assert rota.call_count == 1
    assert _TOKEN_DE_TESTE not in str(rota.calls[0].request.url)
    assert rota.calls[0].request.headers["Authorization"] == f"Bearer {_TOKEN_DE_TESTE}"
