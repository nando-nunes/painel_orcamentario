"""Regras de camadas do pacote, verificadas pelo import-linter.

Os contratos ficam em ``[tool.importlinter]`` no ``pyproject.toml``. Os testes rodam o
``lint-imports`` sobre o pacote instalado e conferem que os contratos são os do plano.
"""

import pkgutil
import subprocess
import sysconfig
import tomllib
from pathlib import Path
from typing import Any

import smdhc_etl

RAIZ = Path(__file__).resolve().parents[2]
PYPROJECT = RAIZ / "pyproject.toml"

CAMADAS = [
    "smdhc_etl.api | smdhc_etl.cli",
    "smdhc_etl.bootstrap",
    "smdhc_etl.pipelines | smdhc_etl.services",
    "smdhc_etl.audit",
    "smdhc_etl.extractors | smdhc_etl.transformers | smdhc_etl.db",
    "smdhc_etl.utils",
    "smdhc_etl.domain | smdhc_etl.config",
    "smdhc_etl.errors",
]

# Módulos de origem -> (módulos proibidos, se só o import direto é proibido).
PROIBICOES = {
    frozenset({"smdhc_etl.transformers"}): (
        frozenset({"httpx", "psycopg", "psycopg_pool", "sqlalchemy", "fastapi"}),
        False,
    ),
    frozenset({"smdhc_etl.domain"}): (
        frozenset({"pandas", "httpx", "psycopg", "sqlalchemy", "fastapi"}),
        False,
    ),
    frozenset({"smdhc_etl.extractors"}): (
        frozenset({"psycopg", "psycopg_pool", "sqlalchemy"}),
        False,
    ),
    frozenset({"smdhc_etl.api.rotas"}): (
        frozenset({"smdhc_etl.db", "psycopg", "sqlalchemy"}),
        True,
    ),
    frozenset(
        {
            "smdhc_etl.services.leitura",
            "smdhc_etl.db.repositorios.leitura",
            "smdhc_etl.services.dashboard",
            "smdhc_etl.services.dashboard_processos",
            "smdhc_etl.services.dashboard_fornecedores",
            "smdhc_etl.services.dashboard_emendas",
            "smdhc_etl.db.repositorios.dashboard",
        }
    ): (
        frozenset({"smdhc_etl.db.schema_dw"}),
        True,
    ),
}


def _importlinter() -> dict[str, Any]:
    pyproject = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    secao: dict[str, Any] = pyproject["tool"]["importlinter"]
    return secao


def _contratos(tipo: str) -> list[dict[str, Any]]:
    return [c for c in _importlinter()["contracts"] if c["type"] == tipo]


def test_lint_imports_mantem_todos_os_contratos() -> None:
    executavel = Path(sysconfig.get_path("scripts")) / "lint-imports"
    # Executável e argumentos fixos, sem entrada externa.
    resultado = subprocess.run(  # noqa: S603
        [str(executavel), "--config", str(PYPROJECT), "--no-cache", "--no-logo"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    saida = resultado.stdout + resultado.stderr
    assert resultado.returncode == 0, saida
    total = len(_importlinter()["contracts"])
    assert f"Contracts: {total} kept, 0 broken." in resultado.stdout, saida


def test_configuracao_do_import_linter() -> None:
    config = _importlinter()
    assert config["root_package"] == "smdhc_etl"
    assert config["include_external_packages"] is True


def test_camadas_seguem_o_plano() -> None:
    camadas = _contratos("layers")
    assert [c["name"] for c in camadas] == ["Camadas"]
    assert camadas[0]["layers"] == CAMADAS


def test_proibicoes_seguem_o_plano() -> None:
    obtidas = {
        frozenset(c["source_modules"]): (
            frozenset(c["forbidden_modules"]),
            c.get("allow_indirect_imports", False),
        )
        for c in _contratos("forbidden")
    }
    assert obtidas == PROIBICOES


def test_todo_modulo_de_primeiro_nivel_esta_numa_camada() -> None:
    nas_camadas = {nome.strip() for camada in CAMADAS for nome in camada.split("|")}
    modulos = {f"smdhc_etl.{m.name}" for m in pkgutil.iter_modules(smdhc_etl.__path__)}
    assert modulos == nas_camadas
