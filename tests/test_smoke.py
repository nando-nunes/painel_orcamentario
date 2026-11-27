"""Smoke test: o pacote importa, expõe ``__version__`` e vem do ``src`` deste repositório."""

import importlib
import importlib.metadata
import pkgutil
import tomllib
from pathlib import Path

import smdhc_etl

RAIZ = Path(__file__).resolve().parents[1]


def test_versao_igual_a_do_pyproject_e_a_instalada() -> None:
    pyproject = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert smdhc_etl.__version__ == pyproject["project"]["version"]
    assert smdhc_etl.__version__ == importlib.metadata.version("smdhc-etl")


def test_instalacao_editavel_aponta_para_este_repositorio() -> None:
    assert Path(smdhc_etl.__file__).resolve().parent == RAIZ / "src" / "smdhc_etl"


def test_todos_os_modulos_importam_e_tem_docstring() -> None:
    nomes = [m.name for m in pkgutil.walk_packages(smdhc_etl.__path__, "smdhc_etl.")]
    assert nomes
    for nome in nomes:
        modulo = importlib.import_module(nome)
        assert (modulo.__doc__ or "").strip(), nome
