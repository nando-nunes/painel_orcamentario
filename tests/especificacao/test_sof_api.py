"""Especificação de ``extractors.sof_api``: paginação, retry, rate limit e URL sem credencial."""

from __future__ import annotations

from decimal import Decimal
from typing import Final

import httpx
import pytest
import respx

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import StatusSof
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.errors import ErroRequisicao
from smdhc_etl.extractors.sof_api import ClienteSofApi

_BASE_URL: Final = "https://sof.teste.local/v4"
_TOKEN_DE_TESTE: Final = "token-ficticio-sof-2d618e"  # noqa: S105


def _configuracao(**extras: object) -> Configuracao:
    return Configuracao(
        _env_file=None,
        sof_api_base_url=_BASE_URL,
        sof_api_token=_TOKEN_DE_TESTE,
        **extras,  # type: ignore[arg-type]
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


@respx.mock
def test_extrair_percorre_todas_as_paginas_sem_rede_real() -> None:
    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[
            httpx.Response(200, json=_resposta_sof(2, "primeira")),
            httpx.Response(200, json=_resposta_sof(2, "segunda")),
        ]
    )

    with httpx.Client() as http:
        paginas = list(
            ClienteSofApi(_configuracao(), http, dormir=lambda _: None).extrair(_pedido_despesas())
        )

    assert [pagina.num_pagina for pagina in paginas] == [1, 2]
    assert [pagina.registros for pagina in paginas] == [
        [{"codDespesa": "primeira"}],
        [{"codDespesa": "segunda"}],
    ]
    assert rota.call_count == 2
    assert [chamada.request.url.params["numPagina"] for chamada in rota.calls] == ["1", "2"]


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


@respx.mock
def test_parse_float_converte_numeros_decimais_para_decimal_sem_float() -> None:
    corpo = (
        '{"metadados":{"txtStatus":"OK","txtMensagemErro":null,"qtdPaginas":1},'
        '"lstDespesas":[{"valOrcadoInicial":1234.56}]}'
    )
    respx.get(f"{_BASE_URL}/despesas").mock(
        return_value=httpx.Response(
            200,
            content=corpo.encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
    )

    with httpx.Client() as http:
        (pagina,) = list(ClienteSofApi(_configuracao(), http).extrair(_pedido_despesas()))

    assert pagina.registros == [{"valOrcadoInicial": Decimal("1234.56")}]
    assert type(pagina.registros[0]["valOrcadoInicial"]) is Decimal


@respx.mock
def test_resolucao_lista_retorno_alternativa_unica_e_ambiguidade() -> None:
    pedido_funcoes = PedidoExtracao(
        endpoint=Endpoint.FUNCOES,
        parametros={"anoExercicio": "2026"},
    )
    respx.get(f"{_BASE_URL}/funcoes").mock(
        side_effect=[
            # 1) lista_alternativa ("lstFuncoes") quando lista_retorno ("lstFuncao") não veio
            httpx.Response(
                200,
                json={
                    "metadados": {"txtStatus": "OK", "txtMensagemErro": None, "qtdPaginas": 1},
                    "lstFuncoes": [{"codFuncao": "08"}],
                },
            ),
            # 2) única chave lista fora de metadados
            httpx.Response(
                200,
                json={
                    "metadados": {"txtStatus": "OK", "txtMensagemErro": None, "qtdPaginas": 1},
                    "listaCustomizada": [{"codFuncao": "14"}],
                },
            ),
            # 3) duas listas desconhecidas -> ambiguidade (ErroRequisicao)
            httpx.Response(
                200,
                json={
                    "metadados": {"txtStatus": "OK", "txtMensagemErro": None, "qtdPaginas": 1},
                    "listaA": [{"codFuncao": "08"}],
                    "listaB": [{"codFuncao": "14"}],
                },
            ),
        ]
    )

    with httpx.Client() as http:
        cliente = ClienteSofApi(_configuracao(), http, dormir=lambda _: None)
        p1 = next(cliente.extrair(pedido_funcoes))
        p2 = next(cliente.extrair(pedido_funcoes))
        assert p1.registros == [{"codFuncao": "08"}]
        assert p2.registros == [{"codFuncao": "14"}]
        with pytest.raises(ErroRequisicao, match="múltiplas listas"):
            list(cliente.extrair(pedido_funcoes))


@respx.mock
def test_retry_com_backoff_em_erro_de_rede_429_e_5xx_sem_vazar_token() -> None:
    esperas: list[float] = []
    relogio_atual = 100.0

    def _dormir(segundos: float) -> None:
        nonlocal relogio_atual
        esperas.append(segundos)
        relogio_atual += segundos

    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[
            httpx.ConnectError(f"falha com {_TOKEN_DE_TESTE}"),
            httpx.Response(429),
            httpx.Response(200, json=_resposta_sof(1, "recuperada")),
            httpx.Response(503),
            httpx.Response(502),
            httpx.Response(500),
        ]
    )

    with httpx.Client() as http:
        cliente = ClienteSofApi(
            _configuracao(sof_api_requisicoes_por_segundo=5.0),
            http,
            relogio=lambda: relogio_atual,
            dormir=_dormir,
            backoff_base_s=0.5,
        )
        (pagina,) = list(cliente.extrair(_pedido_despesas()))
        assert pagina.registros == [{"codDespesa": "recuperada"}]
        assert esperas == [0.5, 1.0]

        relogio_atual += 1.0
        with pytest.raises(ErroRequisicao) as exc_info:
            list(cliente.extrair(_pedido_despesas()))
        assert _TOKEN_DE_TESTE not in str(exc_info.value)

    assert rota.call_count == 6


@respx.mock
def test_rate_limiting_respeita_requisicoes_por_segundo() -> None:
    respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[
            httpx.Response(200, json=_resposta_sof(2, "p1")),
            httpx.Response(200, json=_resposta_sof(2, "p2")),
        ]
    )
    instantes = iter([10.0, 10.05, 10.25])
    pausas: list[float] = []

    with httpx.Client() as http:
        cliente = ClienteSofApi(
            _configuracao(sof_api_requisicoes_por_segundo=5.0),
            http,
            relogio=lambda: next(instantes),
            dormir=pausas.append,
        )
        paginas = list(cliente.extrair(_pedido_despesas()))

    assert len(paginas) == 2
    assert len(pausas) == 1
    assert pausas[0] == pytest.approx(0.15)


@respx.mock
def test_sem_registros_produz_pagina_vazia_e_encerra() -> None:
    respx.get(f"{_BASE_URL}/despesas").mock(
        return_value=httpx.Response(
            200,
            json={
                "metadados": {
                    "txtStatus": "SEM_REGISTROS",
                    "txtMensagemErro": None,
                    "qtdPaginas": 0,
                }
            },
        )
    )

    with httpx.Client() as http:
        (pagina,) = list(ClienteSofApi(_configuracao(), http).extrair(_pedido_despesas()))

    assert pagina.status_sof is StatusSof.SEM_REGISTROS
    assert pagina.registros == []


@respx.mock
def test_erro_requisicao_leva_url_sem_token_status_e_instantes() -> None:
    respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[httpx.Response(404), httpx.Response(503), httpx.Response(503)]
    )
    with httpx.Client() as http:
        cliente = ClienteSofApi(
            _configuracao(sof_api_max_tentativas=2), http, dormir=lambda _: None
        )
        with pytest.raises(ErroRequisicao) as nao_recuperavel:
            list(cliente.extrair(_pedido_despesas()))
        with pytest.raises(ErroRequisicao) as persistente:
            list(cliente.extrair(_pedido_despesas()))

    for erro, status, recuperavel in (
        (nao_recuperavel.value, 404, False),
        (persistente.value, 503, True),
    ):
        assert erro.http_status == status
        assert erro.recuperavel is recuperavel
        assert erro.url_sem_credencial is not None
        assert erro.url_sem_credencial.startswith(f"{_BASE_URL}/despesas?")
        assert "numPagina=1" in erro.url_sem_credencial
        assert _TOKEN_DE_TESTE not in erro.url_sem_credencial
        assert erro.iniciado_em is not None
        assert erro.finalizado_em is not None
        assert erro.finalizado_em >= erro.iniciado_em


@respx.mock
def test_falha_de_rede_e_recuperavel_e_sem_http_status() -> None:
    respx.get(f"{_BASE_URL}/despesas").mock(side_effect=httpx.ReadTimeout("lento"))
    with httpx.Client() as http:
        cliente = ClienteSofApi(
            _configuracao(sof_api_max_tentativas=1), http, dormir=lambda _: None
        )
        with pytest.raises(ErroRequisicao) as exc_info:
            list(cliente.extrair(_pedido_despesas()))
    assert exc_info.value.http_status is None
    assert exc_info.value.recuperavel is True
    assert exc_info.value.url_sem_credencial is not None


@respx.mock
def test_http_408_e_repetido_como_falha_transitoria() -> None:
    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[httpx.Response(408), httpx.Response(200, json=_resposta_sof(1, "ok"))]
    )
    with httpx.Client() as http:
        (pagina,) = list(
            ClienteSofApi(_configuracao(), http, dormir=lambda _: None).extrair(_pedido_despesas())
        )
    assert pagina.registros == [{"codDespesa": "ok"}]
    assert rota.call_count == 2


@respx.mock
def test_pagina_inicial_retoma_a_paginacao_na_pagina_pedida() -> None:
    rota = respx.get(f"{_BASE_URL}/despesas").mock(
        side_effect=[
            httpx.Response(200, json=_resposta_sof(3, "segunda")),
            httpx.Response(200, json=_resposta_sof(3, "terceira")),
        ]
    )
    pedido = _pedido_despesas().model_copy(update={"pagina_inicial": 2})
    with httpx.Client() as http:
        paginas = list(ClienteSofApi(_configuracao(), http, dormir=lambda _: None).extrair(pedido))
    assert [pagina.num_pagina for pagina in paginas] == [2, 3]
    assert [chamada.request.url.params["numPagina"] for chamada in rota.calls] == ["2", "3"]


def test_compromissos_pagar_usa_a_rota_com_c_maiusculo_do_gateway() -> None:
    espec = ESPECIFICACOES[Endpoint.COMPROMISSOS_PAGAR]
    assert espec.caminho == "CompromissosPagar"
    assert Endpoint.COMPROMISSOS_PAGAR.value == "compromissosPagar"
