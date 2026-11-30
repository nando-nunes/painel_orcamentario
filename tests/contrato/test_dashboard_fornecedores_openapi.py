"""Contrato OpenAPI do front: ``front-end-next/schema.openapi.json`` coincide com a API.

- O schema versionado do front contém ``GET /v1/dashboard/fornecedores`` e
  ``GET /v1/dashboard/fornecedores/{cnpj}``.
- O schema versionado do front contém ``GET /v1/dashboard/emendas/empenhos`` (só ``get``) e os
  schemas ``RespostaEmpenhosEmendas``, ``ItemEmpenhoEmenda`` e ``TotaisEmpenhosEmendas``.
- ``front-end-next/lib/api-types.ts``, gerado por ``npm run gerar:tipos`` a partir do schema,
  cita a rota de emendas e os três schemas. Os tipos são lidos como texto UTF-8: esquecer o
  ``gerar:tipos`` depois de regenerar o schema falha a suíte.
- O arquivo coincide com ``create_app(contexto=...).openapi()``. Os dois lados passam pela mesma
  serialização do comando de ``front-end-next/README.md``
  (``json.dumps(..., sort_keys=True, ensure_ascii=False, indent=2)``) antes de comparar as
  strings. O arquivo é lido em UTF-8 e passa por ``json.loads``, o que descarta o ``\\n`` final que
  o ``print`` do comando acrescenta e a ordem de iteração do dicionário.

Sem banco: o OpenAPI não depende de nenhum serviço, só do código das rotas e dos DTOs.
"""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path
from typing import Any, Final

import pytest
from psycopg import Connection

from smdhc_etl.api.app import create_app
from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.config import Configuracao
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.leitura import ConsultaView, DescricaoView, PaginaView

RAIZ: Final = Path(__file__).resolve().parents[2]
SCHEMA_DO_FRONT: Final = RAIZ / "front-end-next" / "schema.openapi.json"
API_TYPES_DO_FRONT: Final = RAIZ / "front-end-next" / "lib" / "api-types.ts"
ROTAS_FORNECEDORES: Final = ("/v1/dashboard/fornecedores", "/v1/dashboard/fornecedores/{cnpj}")
ROTAS_EMENDAS: Final = ("/v1/dashboard/emendas/empenhos",)
SCHEMAS_EMENDAS: Final = ("RespostaEmpenhosEmendas", "ItemEmpenhoEmenda", "TotaisEmpenhosEmendas")
COMANDO_DE_REGENERACAO: Final = (
    '.venv/bin/python -c "import json; from smdhc_etl.api.app import create_app; '
    'print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))" '
    "> front-end-next/schema.openapi.json"
)


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola ``SMDHC_*`` do ambiente e proíbe qualquer tentativa de conexão."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)

    def _proibido(*_: object, **__: object) -> None:
        raise AssertionError("nenhum teste pode abrir conexão")

    monkeypatch.setattr(socket.socket, "connect", _proibido)
    monkeypatch.setattr(Connection, "connect", _proibido)


# --- Dublês e apoio ---------------------------------------------------------------------------


class _ServicoLeituraNulo:
    """``ServicoLeitura`` vazio: estes testes só leem o OpenAPI."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        return PaginaView(
            recurso=recurso, limite=consulta.limite, deslocamento=consulta.deslocamento
        )

    def descrever(self) -> list[DescricaoView]:
        return []

    def verificar_conexao(self) -> None:
        return None


def _contexto_sem_dashboard() -> ContextoApi:
    return ContextoApi(
        cfg=Configuracao(_env_file=None),
        servico_leitura=_ServicoLeituraNulo(),
        operador_local=Operador(identificador="teste@prefeitura.sp.gov.br"),
    )


def _openapi_da_aplicacao() -> dict[str, Any]:
    openapi: dict[str, Any] = create_app(contexto=_contexto_sem_dashboard()).openapi()
    return openapi


def _openapi_do_front() -> dict[str, Any]:
    documento: dict[str, Any] = json.loads(SCHEMA_DO_FRONT.read_text(encoding="utf-8"))
    return documento


def _serializar(documento: dict[str, Any]) -> str:
    """Mesma convenção do comando de ``front-end-next/README.md``, sem o ``\\n`` do ``print``."""
    return json.dumps(documento, sort_keys=True, ensure_ascii=False, indent=2)


def _divergencias(front: dict[str, Any], aplicacao: dict[str, Any]) -> str:
    """Nomes de rotas e de schemas que diferem, para a mensagem de falha ser acionável."""
    linhas: list[str] = []
    for secao, no_front, na_aplicacao in (
        ("paths", front.get("paths", {}), aplicacao.get("paths", {})),
        (
            "components.schemas",
            front.get("components", {}).get("schemas", {}),
            aplicacao.get("components", {}).get("schemas", {}),
        ),
    ):
        nomes = sorted(
            nome
            for nome in set(no_front) | set(na_aplicacao)
            if no_front.get(nome) != na_aplicacao.get(nome)
        )
        if nomes:
            linhas.append(f"{secao}: {', '.join(nomes)}")
    return "; ".join(linhas) or "somente fora de paths e components.schemas"


# --- Testes -----------------------------------------------------------------------------------


@pytest.mark.parametrize("caminho", ROTAS_FORNECEDORES)
def test_schema_do_front_contem_as_rotas_de_fornecedores(caminho: str) -> None:
    paths = _openapi_do_front()["paths"]
    assert caminho in paths
    assert "get" in paths[caminho]


@pytest.mark.parametrize("caminho", ROTAS_EMENDAS)
def test_schema_do_front_contem_a_rota_de_emendas(caminho: str) -> None:
    documento = _openapi_do_front()
    paths = documento["paths"]
    assert caminho in paths, f"{caminho} ausente de paths; regenere com `{COMANDO_DE_REGENERACAO}`"
    assert set(paths[caminho]) == {"get"}

    schemas = documento["components"]["schemas"]
    ausentes = [nome for nome in SCHEMAS_EMENDAS if nome not in schemas]
    assert not ausentes, (
        f"components.schemas sem {', '.join(ausentes)}; regenere com `{COMANDO_DE_REGENERACAO}`"
    )


def test_api_types_do_front_contem_a_rota_e_os_schemas_de_emendas() -> None:
    texto = API_TYPES_DO_FRONT.read_text(encoding="utf-8")
    ausentes = [item for item in (*ROTAS_EMENDAS, *SCHEMAS_EMENDAS) if item not in texto]
    assert not ausentes, (
        f"front-end-next/lib/api-types.ts sem {', '.join(ausentes)}; rode `npm run gerar:tipos` "
        "em front-end-next/ depois de regenerar o schema."
    )


def test_schema_do_front_coincide_com_o_openapi_da_aplicacao() -> None:
    front = _openapi_do_front()
    aplicacao = _openapi_da_aplicacao()

    if _serializar(front) != _serializar(aplicacao):
        pytest.fail(
            "front-end-next/schema.openapi.json está desatualizado em relação a "
            f"create_app().openapi() ({_divergencias(front, aplicacao)}). "
            f"Regenere com `{COMANDO_DE_REGENERACAO}` e depois `npm run gerar:tipos` em "
            "front-end-next/."
        )
