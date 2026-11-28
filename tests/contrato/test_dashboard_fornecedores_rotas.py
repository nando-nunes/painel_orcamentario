"""Rotas ``/v1/dashboard/fornecedores*`` (tela Fornecedores), sem banco.

Serviço real (``ServicoDashboardPadrao``) sobre os repositórios falsos de
``tests/apoio/dashboard_fornecedores.py``, atrás de ``TestClient``:

- As duas rotas só têm ``GET``, dependem de ``obter_operador`` e documentam 404 (detalhe), 422 e
  503 como ``application/problem+json``. ``tests/contrato/test_api.py`` não é alterado.
- Todo valor monetário das duas respostas é string com 2 casas decimais.
- 422 como Problema_HTTP para parâmetro desconhecido ou repetido (só ``cod_elemento`` repete),
  ``limite``, ``deslocamento`` e ``ano_empenho`` inválidos, ``apenas_pagos`` não booleano, ``q``
  curta e ``q`` longa, sem acionar a carga do Cache_Empenhos.
- CNPJ de 14 dígitos ausente do cache responde 404; documento com pontuação sem barra ou com
  letras responde 422; CNPJ pontuado com barra responde 404 como Problema_HTTP, sem eco de CPF no
  corpo; falha de carga responde 503 sem vazar a causa; sem credencial as duas rotas respondem 503.

A recusa de CPF contíguo e pontuado no caminho do detalhe fica em
``test_dashboard_fornecedores_lgpd.py``.
"""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any, Final

import pytest
from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    RepositorioFornecedoresFalso,
    RepositorioProcessosFalso,
    como_repositorio_fornecedores,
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
from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.config import Configuracao
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ServicoDashboardPadrao
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

ROTA_LISTA: Final = "/v1/dashboard/fornecedores"
ROTA_DETALHE: Final = "/v1/dashboard/fornecedores/{cnpj}"
_ROTAS_FORNECEDORES: Final = {ROTA_LISTA, ROTA_DETALHE}

CNPJ_B: Final = "98765432000110"
CNPJ_FOLHA: Final = "00000000999962"
CNPJ_AUSENTE: Final = "00000000000191"
DATA_REFERENCIA: Final = date(2026, 11, 25)
SEGREDO: Final = "SELECT cnpj FROM api_smdhc.vw_empenho_atual WHERE senha = 'hunter2'"
"""Mensagem de exceção com SQL e credencial: não pode aparecer em nenhuma resposta."""

_CPF_CONTIGUO: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_PONTUADO: Final = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
_DUAS_CASAS: Final = re.compile(r"-?\d+\.\d{2}")
_CAMPOS_MONETARIOS: Final = frozenset({"empenhado", "liquidado", "pago", "valor_atual"})
_DTOS_COM_DINHEIRO: Final = {
    "ItemFornecedor": ("empenhado", "liquidado", "pago"),
    "TotaisLista": ("empenhado", "liquidado", "pago"),
    "ResumoFornecedor": ("empenhado", "liquidado", "pago"),
    "OrgaoFornecedor": ("empenhado", "liquidado", "pago"),
    "EmpenhoFornecedor": ("empenhado", "liquidado", "pago"),
    "ContratoFornecedor": ("valor_atual",),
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
    """``RepositorioDashboard`` que as rotas de fornecedores não usam; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"as rotas de fornecedores não deveriam chamar {nome}")


class _ServicoLeituraNulo:
    """``ServicoLeitura`` vazio: estes testes só usam ``/v1/dashboard``."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        return PaginaView(
            recurso=recurso, limite=consulta.limite, deslocamento=consulta.deslocamento
        )

    def descrever(self) -> list[DescricaoView]:
        return []

    def verificar_conexao(self) -> None:
        return None


def _linhas() -> list[dict[str, Any]]:
    """Cinco empenhos: o credor A (2026 e 2025, com escalas de ``Decimal`` variadas), o credor B,
    um empenho sem CNPJ (grupo de pessoa física) e a folha de pagamento, estes dois no processo
    sentinela."""
    return [
        linha_empenho(
            cod_empenho=1, val_total_empenhado=Decimal("1234.5"), val_anulado_empenho=Decimal("0")
        ),
        linha_empenho(
            cod_empenho=2,
            ano_empenho=2025,
            data_emissao=date(2025, 5, 2),
            cod_orgao=None,
            desc_orgao=None,
            val_total_empenhado=Decimal("7"),
            val_anulado_empenho=None,
            val_liquidado=None,
            val_pago_exercicio=None,
        ),
        linha_empenho(
            cod_empenho=3,
            cnpj_credor=CNPJ_B,
            credor_exibicao="GRANTERRA LTDA",
            cod_orgao="20",
            desc_orgao="Secretaria B",
            cod_elemento="33903000",
        ),
        linha_empenho(
            cod_empenho=4, cnpj_credor=None, credor_exibicao=None, cod_processo=SEM_PROCESSO
        ),
        linha_empenho(
            cod_empenho=5,
            cnpj_credor=CNPJ_FOLHA,
            credor_exibicao="FOLHA DE PAGAMENTO _ EXECUTIVO",
            cod_processo=SEM_PROCESSO,
        ),
    ]


def _contrato(nk_contrato: str, **sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``consulta_contratos_por_cnpj``: as 15 colunas que o SQL seleciona."""
    base: dict[str, Any] = {
        "nk_contrato": nk_contrato,
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
        "cod_processo": "6074202600047317",
        "desc_orgao": "Secretaria A",
        "objeto": "Serviço de teste",
        "data_assinatura": date(2026, 1, 10),
        "data_inicio_vigencia": date(2026, 1, 15),
        "data_fim_vigencia": date(2027, 1, 14),
        "valor_principal": Decimal("500"),
        "valor_aditamentos": Decimal("0.5"),
        "valor_reajustes": None,
        "valor_anulacao": None,
        "total": 2,
        "qtd_suspeitos": 0,
    }
    base.update(sobrescritas)
    return base


def _contratos() -> list[dict[str, Any]]:
    """Um contrato vigente e outro sem data de fim e sem nenhuma parcela de valor."""
    return [
        _contrato("C-1"),
        _contrato(
            "C-2",
            data_fim_vigencia=None,
            valor_principal=None,
            valor_aditamentos=None,
        ),
    ]


@contextmanager
def _cliente(
    processos: RepositorioProcessosFalso, fornecedores: RepositorioFornecedoresFalso
) -> Iterator[TestClient]:
    """Cliente sobre o serviço real e os repositórios falsos; encerra o executor ao sair."""
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        como_repositorio_processos(processos),
        como_repositorio_fornecedores(fornecedores),
        ttl_cache_s=1800.0,
        relogio_data=lambda: DATA_REFERENCIA,
    )
    contexto = ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
        servico_dashboard=servico,
    )
    try:
        with TestClient(create_app(contexto=contexto)) as cliente:
            yield cliente
    finally:
        servico._executor.shutdown(wait=True)


@pytest.fixture
def processos() -> RepositorioProcessosFalso:
    return RepositorioProcessosFalso(empenhos=_linhas())


@pytest.fixture
def fornecedores() -> RepositorioFornecedoresFalso:
    return RepositorioFornecedoresFalso(contratos=_contratos())


@pytest.fixture
def cliente(
    processos: RepositorioProcessosFalso, fornecedores: RepositorioFornecedoresFalso
) -> Iterator[TestClient]:
    with _cliente(processos, fornecedores) as cliente:
        yield cliente


def _contexto_sem_dashboard() -> ContextoApi:
    return ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
    )


def _conferir_problema(resp: Any, status: int) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"].startswith(MEDIA_TYPE_PROBLEMA)
    corpo: dict[str, Any] = resp.json()
    assert corpo["status"] == status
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


# --- Rotas e OpenAPI --------------------------------------------------------------------------


def test_rotas_de_fornecedores_sao_so_get_e_dependem_de_obter_operador() -> None:
    paths = create_app(contexto=_contexto_sem_dashboard()).openapi()["paths"]
    assert set(paths) >= _ROTAS_FORNECEDORES
    for caminho in _ROTAS_FORNECEDORES:
        assert set(paths[caminho]) == {"get"}, f"{caminho} expõe {set(paths[caminho])}"

    rotas = [
        r
        for r in rotas_dashboard.router.routes
        if isinstance(r, APIRoute) and r.path in _ROTAS_FORNECEDORES
    ]
    assert {r.path for r in rotas} == _ROTAS_FORNECEDORES
    for rota in rotas:
        assert rota.methods == {"GET"}
        chamadas = {dep.call for dep in rota.dependant.dependencies}
        assert obter_operador in chamadas, f"Rota {rota.path} não depende de obter_operador"


@pytest.mark.parametrize(
    ("caminho", "status_documentados"),
    [
        (ROTA_LISTA, {"422", "503"}),
        (ROTA_DETALHE, {"404", "422", "503"}),
    ],
    ids=["lista", "detalhe"],
)
def test_openapi_documenta_404_422_e_503_como_problem_json(
    caminho: str, status_documentados: set[str]
) -> None:
    respostas = create_app(contexto=_contexto_sem_dashboard()).openapi()["paths"][caminho]["get"][
        "responses"
    ]
    assert status_documentados <= set(respostas)
    for status in status_documentados:
        assert "application/problem+json" in respostas[status]["content"], f"{caminho} {status}"


def test_openapi_tipa_todo_valor_monetario_como_texto_de_duas_casas() -> None:
    esquemas = create_app(contexto=_contexto_sem_dashboard()).openapi()["components"]["schemas"]
    for dto, campos in _DTOS_COM_DINHEIRO.items():
        for campo in campos:
            propriedade = esquemas[dto]["properties"][campo]
            opcoes = propriedade.get("anyOf", [propriedade])
            textos = [o for o in opcoes if o.get("type") == "string"]
            outras = [o for o in opcoes if o.get("type") not in {"string", "null"}]
            assert textos, f"{dto}.{campo} não é string no OpenAPI"
            assert not outras, f"{dto}.{campo} aceita {outras}"
            assert all(o["pattern"] == r"^-?\d+\.\d{2}$" for o in textos), f"{dto}.{campo}"


# --- Dinheiro como texto de 2 casas -----------------------------------------------------------


def test_lista_devolve_todo_valor_monetario_como_texto_de_duas_casas(
    cliente: TestClient,
) -> None:
    resp = cliente.get(ROTA_LISTA)
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert set(corpo) == {
        "itens",
        "total",
        "limite",
        "deslocamento",
        "tags",
        "totais",
        "anos_disponiveis",
        "catalogo",
    }
    # Credor A, credor B, grupo de pessoa física e folha de pagamento.
    assert len(corpo["itens"]) == 4
    _conferir_dinheiro_como_texto(corpo, esperados=3 + 3 * len(corpo["itens"]))

    por_cnpj = {item["cnpj"]: item for item in corpo["itens"]}
    # 1234.5 + 7 (Decimal sem 2 casas e coluna nula) saem como texto de 2 casas.
    assert {k: por_cnpj[CNPJ_PADRAO][k] for k in ("empenhado", "liquidado", "pago")} == {
        "empenhado": "1241.50",
        "liquidado": "50.00",
        "pago": "20.00",
    }


def test_lista_sem_resultado_devolve_totais_zerados_como_texto(cliente: TestClient) -> None:
    resp = cliente.get(ROTA_LISTA, params={"ano_empenho": 2000})
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["itens"] == []
    assert corpo["total"] == 0
    assert corpo["totais"] == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "quantidade_empenhos": 0,
        "quantidade_credores": 0,
    }
    _conferir_dinheiro_como_texto(corpo, esperados=3)


def test_detalhe_devolve_todo_valor_monetario_como_texto_de_duas_casas(
    cliente: TestClient,
) -> None:
    resp = cliente.get(f"{ROTA_LISTA}/{CNPJ_PADRAO}")
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert set(corpo) == {"cabecalho", "resumo", "por_orgao", "contratos", "empenhos", "catalogo"}
    assert len(corpo["por_orgao"]) == 2  # órgão 10 e "Órgão não informado"
    assert len(corpo["empenhos"]["itens"]) == 2
    assert len(corpo["contratos"]["itens"]) == 2
    _conferir_dinheiro_como_texto(
        corpo,
        esperados=3
        + 3 * len(corpo["por_orgao"])
        + 3 * len(corpo["empenhos"]["itens"])
        + len(corpo["contratos"]["itens"]),
    )

    assert {k: corpo["resumo"][k] for k in ("empenhado", "liquidado", "pago")} == {
        "empenhado": "1241.50",
        "liquidado": "50.00",
        "pago": "20.00",
    }
    # 500 + 0.5 com as demais parcelas nulas (contadas como zero); sem nenhuma parcela, zero.
    valores = {c["nk_contrato"]: c["valor_atual"] for c in corpo["contratos"]["itens"]}
    assert valores == {"C-1": "500.50", "C-2": "0.00"}


def test_detalhe_de_ano_sem_empenho_do_fornecedor_devolve_resumo_zerado_como_texto(
    cliente: TestClient,
) -> None:
    resp = cliente.get(f"{ROTA_LISTA}/{CNPJ_PADRAO}", params={"ano_empenho": 2000})
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["resumo"] == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "quantidade_empenhos": 0,
    }
    assert corpo["por_orgao"] == []
    assert corpo["empenhos"]["itens"] == []
    # Os contratos não dependem do ano: só os dois valores de contrato restam.
    _conferir_dinheiro_como_texto(corpo, esperados=3 + len(corpo["contratos"]["itens"]))


# --- 422 --------------------------------------------------------------------------------------

_Q_LONGA: Final = "a" * 101

# (consulta, parâmetro que o erro aponta)
_LISTA_422: Final = [
    pytest.param("foo=1", "foo", id="desconhecido"),
    pytest.param("ano=2026", "ano", id="desconhecido-ano"),
    pytest.param("limit=5", "limit", id="desconhecido-limit"),
    pytest.param(f"cnpj={CNPJ_PADRAO}", "cnpj", id="desconhecido-cnpj"),
    pytest.param("limite=1&limite=2", "limite", id="repetido-limite"),
    pytest.param("deslocamento=0&deslocamento=1", "deslocamento", id="repetido-deslocamento"),
    pytest.param("q=abc&q=def", "q", id="repetido-q"),
    pytest.param("ano_empenho=2026&ano_empenho=2025", "ano_empenho", id="repetido-ano"),
    pytest.param("apenas_pagos=true&apenas_pagos=false", "apenas_pagos", id="repetido-pagos"),
    pytest.param("limite=0", "limite", id="limite-zero"),
    pytest.param("limite=101", "limite", id="limite-acima-do-teto"),
    pytest.param("limite=-1", "limite", id="limite-negativo"),
    pytest.param("limite=x", "limite", id="limite-texto"),
    pytest.param("deslocamento=-1", "deslocamento", id="deslocamento-negativo"),
    pytest.param("deslocamento=x", "deslocamento", id="deslocamento-texto"),
    pytest.param("ano_empenho=1999", "ano_empenho", id="ano-abaixo"),
    pytest.param("ano_empenho=2101", "ano_empenho", id="ano-acima"),
    pytest.param("ano_empenho=x", "ano_empenho", id="ano-texto"),
    pytest.param("apenas_pagos=talvez", "apenas_pagos", id="pagos-texto"),
    pytest.param("apenas_pagos=2", "apenas_pagos", id="pagos-numero"),
    pytest.param("q=ab", "q", id="q-curta-nome"),
    pytest.param("q=%20a%20", "q", id="q-curta-nome-com-espacos"),
    pytest.param("q=1", "q", id="q-curta-cnpj-1-digito"),
    pytest.param("q=12", "q", id="q-curta-cnpj-2-digitos"),
    pytest.param("q=1.2", "q", id="q-curta-cnpj-pontuada"),
    pytest.param("q=-/-", "q", id="q-curta-so-pontuacao"),
    pytest.param(f"q={_Q_LONGA}", "q", id="q-longa-texto"),
    pytest.param(f"q={'1' * 101}", "q", id="q-longa-digitos"),
]

_DETALHE_422: Final = [
    pytest.param("foo=1", "foo", id="desconhecido"),
    pytest.param("q=abc", "q", id="desconhecido-q"),
    pytest.param("limite=5", "limite", id="desconhecido-limite"),
    pytest.param("apenas_pagos=true", "apenas_pagos", id="desconhecido-pagos"),
    pytest.param("cod_elemento=33903900", "cod_elemento", id="desconhecido-cod-elemento"),
    pytest.param("ano_empenho=2026&ano_empenho=2025", "ano_empenho", id="repetido-ano"),
    pytest.param("limite_empenhos=1&limite_empenhos=2", "limite_empenhos", id="repetido-limite"),
    pytest.param(
        "deslocamento_empenhos=0&deslocamento_empenhos=1",
        "deslocamento_empenhos",
        id="repetido-deslocamento",
    ),
    pytest.param("limite_empenhos=0", "limite_empenhos", id="limite-zero"),
    pytest.param("limite_empenhos=501", "limite_empenhos", id="limite-acima-do-teto"),
    pytest.param("limite_empenhos=x", "limite_empenhos", id="limite-texto"),
    pytest.param("deslocamento_empenhos=-1", "deslocamento_empenhos", id="deslocamento-negativo"),
    pytest.param("deslocamento_empenhos=x", "deslocamento_empenhos", id="deslocamento-texto"),
    pytest.param("ano_empenho=1999", "ano_empenho", id="ano-abaixo"),
    pytest.param("ano_empenho=2101", "ano_empenho", id="ano-acima"),
    pytest.param("ano_empenho=x", "ano_empenho", id="ano-texto"),
]


@pytest.mark.parametrize(("consulta", "parametro"), _LISTA_422)
def test_lista_com_parametro_invalido_responde_422_problem_json_sem_carregar_o_cache(
    cliente: TestClient,
    processos: RepositorioProcessosFalso,
    consulta: str,
    parametro: str,
) -> None:
    resp = cliente.get(f"{ROTA_LISTA}?{consulta}")
    corpo = _conferir_problema(resp, 422)
    assert any(erro["loc"][-1] == parametro for erro in corpo["erros"]), corpo
    assert processos.chamadas_catalogo == 0


@pytest.mark.parametrize(("consulta", "parametro"), _DETALHE_422)
def test_detalhe_com_parametro_invalido_responde_422_problem_json_sem_carregar_o_cache(
    cliente: TestClient,
    processos: RepositorioProcessosFalso,
    consulta: str,
    parametro: str,
) -> None:
    resp = cliente.get(f"{ROTA_LISTA}/{CNPJ_PADRAO}?{consulta}")
    corpo = _conferir_problema(resp, 422)
    assert any(erro["loc"][-1] == parametro for erro in corpo["erros"]), corpo
    assert processos.chamadas_catalogo == 0


def test_so_cod_elemento_pode_ser_repetido_na_lista(cliente: TestClient) -> None:
    um = cliente.get(ROTA_LISTA, params={"cod_elemento": ["33903000"]})
    dois = cliente.get(ROTA_LISTA, params={"cod_elemento": ["33903000", "33903900"]})
    assert um.status_code == 200, um.text
    assert dois.status_code == 200, dois.text
    assert um.json()["total"] == 1  # só o credor B tem o elemento 33903000
    assert dois.json()["total"] == 4  # os dois elementos juntos cobrem os quatro itens


def test_q_com_o_limite_de_100_caracteres_ainda_e_aceita(cliente: TestClient) -> None:
    resp = cliente.get(ROTA_LISTA, params={"q": "a" * 100})
    assert resp.status_code == 200, resp.text
    assert resp.json()["itens"] == []


# --- 404 e 422 do caminho ---------------------------------------------------------------------


def test_cnpj_de_14_digitos_ausente_do_cache_responde_404_problem_json(
    cliente: TestClient, processos: RepositorioProcessosFalso
) -> None:
    caminho = f"{ROTA_LISTA}/{CNPJ_AUSENTE}"
    resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 404)
    assert corpo["title"] == "Fornecedor não encontrado"
    assert corpo["instance"] == caminho
    assert processos.chamadas_catalogo == 1  # o CNPJ passou na validação e o cache foi consultado


@pytest.mark.parametrize(
    "documento",
    ["12.345.678-0001-95", "1234567800019A", "1234567800019", "123456780001955"],
    ids=["pontuado-sem-barra", "com-letra", "13-digitos", "15-digitos"],
)
def test_documento_fora_de_14_digitos_num_unico_segmento_responde_422_sem_carregar_o_cache(
    cliente: TestClient, processos: RepositorioProcessosFalso, documento: str
) -> None:
    resp = cliente.get(f"{ROTA_LISTA}/{documento}")
    corpo = _conferir_problema(resp, 422)
    assert any("cnpj" in erro["loc"] for erro in corpo["erros"]), corpo
    assert processos.chamadas_catalogo == 0


@pytest.mark.parametrize(
    ("caminho", "instance"),
    [
        pytest.param(
            f"{ROTA_LISTA}/12.345.678/0001-95", f"{ROTA_LISTA}/12.345.678/0001-95", id="cnpj"
        ),
        pytest.param(
            f"{ROTA_LISTA}/12345678901/0001-95",
            f"{ROTA_LISTA}/[documento-protegido]/0001-95",
            id="cpf-contiguo-no-primeiro-segmento",
        ),
    ],
)
def test_documento_com_barra_responde_404_problem_json_sem_eco_de_cpf(
    cliente: TestClient, processos: RepositorioProcessosFalso, caminho: str, instance: str
) -> None:
    resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 404)
    assert corpo["instance"] == instance
    assert not _CPF_CONTIGUO.search(resp.text), resp.text
    assert not _CPF_PONTUADO.search(resp.text), resp.text
    assert processos.chamadas_catalogo == 0  # não casa com a rota: o corpo dela nem roda


# --- 503 --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "caminho", [ROTA_LISTA, f"{ROTA_LISTA}/{CNPJ_PADRAO}"], ids=["lista", "detalhe"]
)
def test_falha_de_carga_responde_503_problem_json_sem_vazar_a_causa(caminho: str) -> None:
    processos = RepositorioProcessosFalso(
        empenhos=_linhas(), falhas={"empenhos_para_catalogo": RuntimeError(SEGREDO)}
    )
    fornecedores = RepositorioFornecedoresFalso(contratos=_contratos())
    with _cliente(processos, fornecedores) as cliente:
        resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 503)
    assert corpo["title"] == "Catálogo de processos indisponível"
    assert processos.chamadas_catalogo == 1
    for trecho in ("SELECT", "vw_empenho_atual", "hunter2", "RuntimeError"):
        assert trecho not in resp.text, trecho


@pytest.mark.parametrize(
    "caminho", [ROTA_LISTA, f"{ROTA_LISTA}/{CNPJ_PADRAO}"], ids=["lista", "detalhe"]
)
def test_sem_credencial_de_leitura_as_duas_rotas_respondem_503_problem_json(caminho: str) -> None:
    with TestClient(create_app(cfg=Configuracao(_env_file=None))) as cliente:
        resp = cliente.get(caminho)
    corpo = _conferir_problema(resp, 503)
    assert "SMDHC_DB_LEITURA_SENHA" in corpo["detail"]
