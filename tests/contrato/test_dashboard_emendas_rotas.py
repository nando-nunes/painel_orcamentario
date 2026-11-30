"""Rota ``GET /v1/dashboard/emendas/empenhos`` (tela Emendas), sem banco.

Serviço real (``ServicoDashboardPadrao``) sobre os repositórios falsos de
``tests/apoio/dashboard_emendas.py``, atrás de ``TestClient`` (``cliente_de``):

- A rota só tem ``GET`` no OpenAPI, depende de ``obter_operador`` e documenta 422 e 503 como
  ``application/problem+json``. ``tests/contrato/test_api.py`` não é alterado.
- 200 com os oito campos da resposta e os padrões ``limite`` 200 e ``deslocamento`` 0. Todo valor
  monetário é string com 2 casas decimais, e o OpenAPI tipa os campos de dinheiro de
  ``ItemEmpenhoEmenda`` e ``TotaisEmpenhosEmendas`` como string com o mesmo padrão.
- 422 como Problema_HTTP para parâmetro desconhecido ou repetido, ``limite``, ``deslocamento``,
  ``ano_empenho`` e ``cod_projeto_atividade`` fora do domínio, sem acionar a carga do cache.
- 503 como Problema_HTTP quando a carga do cache falha (sem vazar a causa), quando o serviço não
  tem repositório de processos (sem acessar o cache) e quando a aplicação não tem credencial de
  leitura.

Os casos "sem processo" usam a Sentinela_Sem_Processo (``000000000000``): com ``cod_processo``
bruto nulo, ``construir_catalogo`` guarda ``""``, e esses testes não afirmam o ``cod_processo`` do
item nesse caso.
"""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any, Final

import pytest
from apoio.dashboard_emendas import (
    RepositorioProcessosFalso,
    catalogo_de,
    cliente_de,
    como_repositorio_processos,
    linha_empenho,
)
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg import Connection

from smdhc_etl.api.app import create_app
from smdhc_etl.api.dependencias import obter_operador
from smdhc_etl.api.esquemas import MEDIA_TYPE_PROBLEMA
from smdhc_etl.api.rotas import dashboard as rotas_dashboard
from smdhc_etl.config import Configuracao
from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO, CatalogoProcessos

ROTA: Final = "/v1/dashboard/emendas/empenhos"
PROCESSO: Final = "6074202600047317"
TTL_S: Final = 1800.0
SEGREDO: Final = "SELECT cnpj FROM api_smdhc.vw_empenho_atual WHERE senha = 'hunter2'"
"""Mensagem de exceção com SQL e credencial: não pode aparecer em nenhuma resposta."""

_DUAS_CASAS: Final = re.compile(r"-?\d+\.\d{2}")
_CAMPOS_MONETARIOS: Final = frozenset({"empenhado", "liquidado", "pago"})
_DTOS_COM_DINHEIRO: Final = ("ItemEmpenhoEmenda", "TotaisEmpenhosEmendas")
_CAMPOS_DA_RESPOSTA: Final = {
    "ano_empenho",
    "cod_projeto_atividade",
    "itens",
    "total",
    "limite",
    "deslocamento",
    "totais",
    "catalogo",
}
_CAMPOS_DO_ITEM: Final = {
    "ano_empenho",
    "cod_empenho",
    "data_emissao",
    "cod_processo",
    "cod_orgao",
    "desc_orgao",
    "cod_projeto_atividade",
    "desc_projeto_atividade",
    "cod_elemento",
    "desc_elemento",
    "credor_exibicao",
    "cnpj_credor",
    "objeto",
    "origem",
    "empenhado",
    "liquidado",
    "pago",
    "situacao",
}


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


# --- Dublês e dados ---------------------------------------------------------------------------


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que a rota de emendas não usa; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"a rota de emendas não deveria chamar {nome}")


class _CacheEspiao:
    """Substitui o cache do catálogo para provar que ele não foi acessado."""

    def __init__(self) -> None:
        self.chamadas = 0

    def obter(self) -> CatalogoProcessos:
        self.chamadas += 1
        raise AssertionError("o cache do catálogo não deveria ser acessado")


def _linhas() -> list[dict[str, Any]]:
    """Cinco empenhos, três deles de emenda (``cod_empenho`` 1, 2 e 3).

    Emendas, na ordem da resposta (``data_emissao`` decrescente): 1 (PA 9234, 2026, com processo,
    pago parcial), 3 (PA 2001, 2025, com processo, anulado, tudo zero) e 2 (PA 9234, 2025, na
    Sentinela_Sem_Processo, valor com 1 casa e colunas nulas). Os empenhos 4 e 5 não são de emenda
    e não entram em nenhum recorte.
    """
    return [
        linha_empenho(
            cod_empenho=1,
            ano_empenho=2026,
            data_emissao=date(2026, 3, 1),
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=True,
            val_total_empenhado=Decimal("1234.5"),
            val_anulado_empenho=Decimal("0"),
        ),
        linha_empenho(
            cod_empenho=2,
            ano_empenho=2025,
            data_emissao=date(2025, 5, 2),
            cod_processo=SEM_PROCESSO,
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=True,
            val_total_empenhado=Decimal("7"),
            val_anulado_empenho=None,
            val_liquidado=None,
            val_pago_exercicio=None,
        ),
        linha_empenho(
            cod_empenho=3,
            ano_empenho=2025,
            data_emissao=date(2025, 6, 1),
            cod_projeto_atividade="2001",
            is_emenda_parlamentar=True,
            val_total_empenhado=Decimal("100"),
            val_anulado_empenho=Decimal("100"),
            val_liquidado=Decimal("0"),
            val_pago_exercicio=Decimal("0"),
        ),
        linha_empenho(
            cod_empenho=4,
            data_emissao=date(2026, 4, 1),
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=False,
            val_total_empenhado=Decimal("999999"),
        ),
        linha_empenho(
            cod_empenho=5,
            ano_empenho=2025,
            data_emissao=date(2025, 7, 1),
            cod_processo=SEM_PROCESSO,
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=False,
            val_total_empenhado=Decimal("888888"),
        ),
    ]


def _servico(processos: RepositorioProcessosFalso | None) -> ServicoDashboardPadrao:
    """Serviço real; ``None`` deixa o serviço sem repositório de processos."""
    return ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        None if processos is None else como_repositorio_processos(processos),
        ttl_cache_s=TTL_S,
        relogio_data=lambda: date(2026, 11, 25),
    )


@pytest.fixture
def processos() -> RepositorioProcessosFalso:
    return RepositorioProcessosFalso(empenhos=_linhas())


@pytest.fixture
def cliente(processos: RepositorioProcessosFalso) -> Iterator[TestClient]:
    with cliente_de(_servico(processos)) as cliente:
        yield cliente


def _openapi() -> dict[str, Any]:
    documento: dict[str, Any] = create_app(cfg=Configuracao(_env_file=None)).openapi()
    return documento


def _conferir_problema(resp: Any, status: int) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo: dict[str, Any] = resp.json()
    assert corpo["status"] == status
    assert corpo["instance"] == ROTA
    return corpo


def _valores_monetarios(no: Any, caminho: str = "$") -> Iterator[tuple[str, Any]]:
    """Todo valor de um campo monetário do JSON, com o caminho até ele."""
    if isinstance(no, dict):
        for chave, valor in no.items():
            if chave in _CAMPOS_MONETARIOS:
                yield f"{caminho}.{chave}", valor
            else:
                yield from _valores_monetarios(valor, f"{caminho}.{chave}")
    elif isinstance(no, list):
        for posicao, valor in enumerate(no):
            yield from _valores_monetarios(valor, f"{caminho}[{posicao}]")


def _conferir_dinheiro_como_texto(corpo: Any, *, esperados: int) -> None:
    """Os ``esperados`` campos monetários do corpo são string com 2 casas, nunca número JSON."""
    encontrados = list(_valores_monetarios(corpo))
    assert len(encontrados) == esperados, [caminho for caminho, _ in encontrados]
    for caminho, valor in encontrados:
        assert isinstance(valor, str), f"{caminho}: {valor!r}"
        assert _DUAS_CASAS.fullmatch(valor), f"{caminho}: {valor!r}"


# --- Rota e OpenAPI ---------------------------------------------------------------------------


def test_rota_de_emendas_e_so_get_e_depende_de_obter_operador() -> None:
    paths = _openapi()["paths"]
    assert ROTA in paths
    assert set(paths[ROTA]) == {"get"}, f"{ROTA} expõe {set(paths[ROTA])}"

    rotas = [r for r in rotas_dashboard.router.routes if isinstance(r, APIRoute) and r.path == ROTA]
    assert len(rotas) == 1
    assert rotas[0].methods == {"GET"}
    chamadas = {dep.call for dep in rotas[0].dependant.dependencies}
    assert obter_operador in chamadas, f"Rota {ROTA} não depende de obter_operador"


@pytest.mark.parametrize("status", ["422", "503"])
def test_openapi_documenta_422_e_503_como_problem_json(status: str) -> None:
    respostas = _openapi()["paths"][ROTA]["get"]["responses"]
    assert status in respostas
    assert "application/problem+json" in respostas[status]["content"]


@pytest.mark.parametrize("dto", _DTOS_COM_DINHEIRO)
def test_openapi_tipa_todo_valor_monetario_como_texto_de_duas_casas(dto: str) -> None:
    esquemas = _openapi()["components"]["schemas"]
    for campo in sorted(_CAMPOS_MONETARIOS):
        propriedade = esquemas[dto]["properties"][campo]
        opcoes = propriedade.get("anyOf", [propriedade])
        textos = [o for o in opcoes if o.get("type") == "string"]
        outras = [o for o in opcoes if o.get("type") not in {"string", "null"}]
        assert textos, f"{dto}.{campo} não é string no OpenAPI"
        assert not outras, f"{dto}.{campo} aceita {outras}"
        assert all(o["pattern"] == r"^-?\d+\.\d{2}$" for o in textos), f"{dto}.{campo}"


# --- 200 --------------------------------------------------------------------------------------


def test_resposta_200_traz_os_campos_e_os_padroes_de_limite_e_deslocamento(
    cliente: TestClient, processos: RepositorioProcessosFalso
) -> None:
    resp = cliente.get(ROTA)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/json")
    corpo = resp.json()
    assert set(corpo) == _CAMPOS_DA_RESPOSTA

    assert corpo["ano_empenho"] is None
    assert corpo["cod_projeto_atividade"] is None
    assert corpo["limite"] == 200
    assert corpo["deslocamento"] == 0
    assert corpo["total"] == 3
    assert [item["cod_empenho"] for item in corpo["itens"]] == [1, 3, 2]
    assert all(set(item) == _CAMPOS_DO_ITEM for item in corpo["itens"])
    assert corpo["totais"] == {
        "empenhado": "1241.50",
        "liquidado": "50.00",
        "pago": "20.00",
        "quantidade_empenhos": 3,
    }

    referencia = catalogo_de(_linhas())
    catalogo = corpo["catalogo"]
    assert set(catalogo) == {
        "total_processos",
        "total_empenhos",
        "empenhos_sem_processo",
        "carregado_em",
        "ttl_s",
    }
    assert catalogo["total_processos"] == referencia.total_processos
    assert catalogo["total_empenhos"] == referencia.total_empenhos
    assert catalogo["empenhos_sem_processo"] == referencia.empenhos_sem_processo
    # ``total_empenhos`` conta só os empenhos com processo (1, 3 e 4); 2 e 5 estão na Sentinela.
    assert (catalogo["total_empenhos"], catalogo["empenhos_sem_processo"]) == (3, 2)
    assert catalogo["ttl_s"] == TTL_S
    assert processos.chamadas_catalogo == 1


def test_itens_trazem_dinheiro_situacao_e_cod_processo_do_catalogo(cliente: TestClient) -> None:
    corpo = cliente.get(ROTA).json()
    por_empenho = {item["cod_empenho"]: item for item in corpo["itens"]}

    assert {k: por_empenho[1][k] for k in ("empenhado", "liquidado", "pago", "situacao")} == {
        "empenhado": "1234.50",
        "liquidado": "50.00",
        "pago": "20.00",
        "situacao": "pago_parcial",
    }
    assert por_empenho[1]["cod_processo"] == PROCESSO
    assert por_empenho[1]["data_emissao"] == "2026-03-01"
    assert por_empenho[1]["cod_projeto_atividade"] == "9234"

    # Valor com 1 casa e colunas nulas: texto de 2 casas, nulo vale zero.
    assert {k: por_empenho[2][k] for k in ("empenhado", "liquidado", "pago", "situacao")} == {
        "empenhado": "7.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "situacao": "empenhado",
    }
    assert por_empenho[2]["cod_processo"] is None  # Sentinela_Sem_Processo

    assert {k: por_empenho[3][k] for k in ("empenhado", "liquidado", "pago", "situacao")} == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "situacao": "anulado",
    }


def test_todo_valor_monetario_da_resposta_e_texto_de_duas_casas(cliente: TestClient) -> None:
    resp = cliente.get(ROTA)
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert len(corpo["itens"]) == 3
    _conferir_dinheiro_como_texto(corpo, esperados=3 + 3 * len(corpo["itens"]))
    assert "-0.00" not in resp.text


def test_recorte_vazio_devolve_200_com_totais_zerados_como_texto(cliente: TestClient) -> None:
    resp = cliente.get(ROTA, params={"ano_empenho": 2000})
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["ano_empenho"] == 2000
    assert corpo["itens"] == []
    assert corpo["total"] == 0
    assert corpo["totais"] == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "quantidade_empenhos": 0,
    }
    _conferir_dinheiro_como_texto(corpo, esperados=3)


# --- 422 --------------------------------------------------------------------------------------

# (consulta, parâmetro que o erro aponta)
_ROTA_422: Final = [
    pytest.param("foo=1", "foo", id="desconhecido"),
    pytest.param("ano=2026", "ano", id="desconhecido-ano"),
    pytest.param("limit=5", "limit", id="desconhecido-limit"),
    pytest.param("q=abc", "q", id="desconhecido-q"),
    pytest.param(f"cod_processo={PROCESSO}", "cod_processo", id="desconhecido-cod-processo"),
    pytest.param("ano_empenho=2026&foo=1", "foo", id="desconhecido-com-parametro-valido"),
    pytest.param("ano_empenho=2026&ano_empenho=2025", "ano_empenho", id="repetido-ano"),
    pytest.param(
        "cod_projeto_atividade=9234&cod_projeto_atividade=2001",
        "cod_projeto_atividade",
        id="repetido-pa",
    ),
    pytest.param("limite=1&limite=2", "limite", id="repetido-limite"),
    pytest.param("deslocamento=0&deslocamento=1", "deslocamento", id="repetido-deslocamento"),
    pytest.param("limite=0", "limite", id="limite-zero"),
    pytest.param("limite=501", "limite", id="limite-acima-do-teto"),
    pytest.param("limite=x", "limite", id="limite-texto"),
    pytest.param("deslocamento=-1", "deslocamento", id="deslocamento-negativo"),
    pytest.param("deslocamento=x", "deslocamento", id="deslocamento-texto"),
    pytest.param("ano_empenho=1999", "ano_empenho", id="ano-abaixo"),
    pytest.param("ano_empenho=2101", "ano_empenho", id="ano-acima"),
    pytest.param("ano_empenho=x", "ano_empenho", id="ano-texto"),
    pytest.param("cod_projeto_atividade=", "cod_projeto_atividade", id="pa-vazio"),
    pytest.param("cod_projeto_atividade=92-34", "cod_projeto_atividade", id="pa-com-hifen"),
    pytest.param("cod_projeto_atividade=92%2034", "cod_projeto_atividade", id="pa-com-espaco"),
    pytest.param(f"cod_projeto_atividade={'a' * 21}", "cod_projeto_atividade", id="pa-21-chars"),
]


@pytest.mark.parametrize(("consulta", "parametro"), _ROTA_422)
def test_parametro_invalido_responde_422_problem_json_sem_carregar_o_cache(
    cliente: TestClient,
    processos: RepositorioProcessosFalso,
    consulta: str,
    parametro: str,
) -> None:
    resp = cliente.get(f"{ROTA}?{consulta}")
    corpo = _conferir_problema(resp, 422)
    assert any(erro["loc"][-1] == parametro for erro in corpo["erros"]), corpo
    assert processos.chamadas_catalogo == 0


# --- 503 --------------------------------------------------------------------------------------


def test_falha_de_carga_responde_503_problem_json_sem_vazar_a_causa() -> None:
    processos = RepositorioProcessosFalso(
        empenhos=_linhas(), falhas={"empenhos_para_catalogo": RuntimeError(SEGREDO)}
    )
    with cliente_de(_servico(processos)) as cliente:
        resp = cliente.get(ROTA)
    corpo = _conferir_problema(resp, 503)
    assert corpo["title"] == "Catálogo de processos indisponível"
    assert processos.chamadas_catalogo == 1
    for campo in ("title", "detail", "instance"):
        assert SEGREDO not in corpo[campo]
    for trecho in ("SELECT", "api_smdhc", "vw_empenho_atual", "hunter2", "RuntimeError"):
        assert trecho not in resp.text, trecho


def test_servico_sem_repositorio_de_processos_responde_503_sem_acessar_o_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    servico = _servico(None)
    espiao = _CacheEspiao()
    # Sem repositório não existe ``empenhos_para_catalogo`` a chamar; o que se confere é que a
    # configuração é checada antes de qualquer acesso ao cache, que é quem o chamaria.
    monkeypatch.setattr(servico, "_cache_catalogo", espiao)
    with cliente_de(servico) as cliente:
        resp = cliente.get(ROTA, params={"ano_empenho": 2026, "cod_projeto_atividade": "9234"})
    corpo = _conferir_problema(resp, 503)
    assert "SMDHC_DB_LEITURA" in corpo["detail"]
    assert espiao.chamadas == 0


def test_sem_credencial_de_leitura_a_rota_responde_503_problem_json() -> None:
    with TestClient(create_app(cfg=Configuracao(_env_file=None))) as cliente:
        resp = cliente.get(ROTA)
    corpo = _conferir_problema(resp, 503)
    assert "SMDHC_DB_LEITURA_SENHA" in corpo["detail"]
