"""Testes de contrato da documentação (``docs/``, ``README.md``) e artefatos de bootstrap/CI."""

from __future__ import annotations

from pathlib import Path

from smdhc_etl.config import Configuracao
from smdhc_etl.db.schema_api import VIEWS_API
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.dimensoes import Dimensao

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
ARQUITETURA_MD = RAIZ_PROJETO / "docs" / "arquitetura.md"
CONTRATOS_MD = RAIZ_PROJETO / "docs" / "contratos.md"
README_MD = RAIZ_PROJETO / "README.md"
PAPEIS_SQL = RAIZ_PROJETO / "sql" / "bootstrap" / "001_papeis.sql"
GRANTS_SQL = RAIZ_PROJETO / "sql" / "bootstrap" / "002_grants.sql"
CI_YML = RAIZ_PROJETO / ".github" / "workflows" / "ci.yml"


def test_docs_arquitetura_existe_e_contem_diagramas_e_regras() -> None:
    """``docs/arquitetura.md`` traz os diagramas de camadas e carga e as 6 regras do banco."""
    assert ARQUITETURA_MD.is_file(), f"Arquivo ausente: {ARQUITETURA_MD}"
    conteudo = ARQUITETURA_MD.read_text(encoding="utf-8")

    assert "```mermaid" in conteudo
    assert "flowchart TB" in conteudo
    assert "sequenceDiagram" in conteudo
    assert "service_role" in conteudo
    assert "authenticated" in conteudo
    assert "smdhc_etl" in conteudo
    assert "smdhc_api_leitura" in conteudo
    assert "default_transaction_read_only" in conteudo


def test_todo_endpoint_em_escopo_aparece_em_docs_contratos() -> None:
    """Todo ``Endpoint`` com ``escopo_fase1=True`` aparece na tabela de ``docs/contratos.md``."""
    assert CONTRATOS_MD.is_file(), f"Arquivo ausente: {CONTRATOS_MD}"
    conteudo = CONTRATOS_MD.read_text(encoding="utf-8")

    endpoints_em_escopo = [ep for ep in Endpoint if ESPECIFICACOES[ep].escopo_fase1]
    assert len(endpoints_em_escopo) == 28

    ausentes = [ep.value for ep in endpoints_em_escopo if f"`{ep.value}`" not in conteudo]
    assert not ausentes, f"Endpoints em escopo ausentes de docs/contratos.md: {ausentes}"


def test_todas_as_dimensoes_e_chave_comum_sof_aparecem_em_docs_contratos() -> None:
    """As 30 dimensões de ``Dimensao`` e ``chave_comum_sof`` constam em ``contratos.md``."""
    conteudo = CONTRATOS_MD.read_text(encoding="utf-8")
    assert "OO.UU.FF.SSS.PPPP.AAAA.CGMMEE.FF" in conteudo

    ausentes = [dim.value for dim in Dimensao if f"`{dim.value}`" not in conteudo]
    assert not ausentes, f"Dimensões ausentes de docs/contratos.md: {ausentes}"


def test_toda_variavel_de_configuracao_aparece_no_readme() -> None:
    """Todo campo de ``Configuracao`` aparece como ``SMDHC_<CAMPO>`` no ``README.md``."""
    assert README_MD.is_file(), f"Arquivo ausente: {README_MD}"
    conteudo = README_MD.read_text(encoding="utf-8")

    # Guia SSH original continua preservado
    assert "Guia de Conexão SSH e Acesso ao Banco de Dados" in conteudo
    assert "## Pacote `smdhc_etl`" in conteudo

    variaveis_esperadas = [f"SMDHC_{nome.upper()}" for nome in Configuracao.model_fields]
    ausentes = [var for var in variaveis_esperadas if f"`{var}`" not in conteudo]
    assert not ausentes, f"Variáveis de Configuracao ausentes do README.md: {ausentes}"


def test_artefatos_sql_bootstrap_e_ci_existem_e_seguem_contrato() -> None:
    """``001_papeis.sql``, ``002_grants.sql`` e ``.github/workflows/ci.yml`` estão presentes."""
    assert PAPEIS_SQL.is_file()
    papeis = PAPEIS_SQL.read_text(encoding="utf-8")
    assert "\\gexec" in papeis
    for papel in ("service_role", "anon", "authenticated", "smdhc_etl", "smdhc_api_leitura"):
        assert papel in papeis
    assert "default_transaction_read_only = on" in papeis

    assert GRANTS_SQL.is_file()
    grants = GRANTS_SQL.read_text(encoding="utf-8")
    assert "REVOKE ALL ON SCHEMA dw_smdhc FROM authenticated;" in grants
    assert "GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES, TRIGGER" in grants
    for nome_view in VIEWS_API:
        assert f"api_smdhc.{nome_view}" in grants

    assert CI_YML.is_file()
    ci = CI_YML.read_text(encoding="utf-8")
    assert "qualidade:" in ci
    assert "integracao:" in ci
    assert "postgres:17" in ci
    assert "smdhc_teste" in ci
    assert "pytest -m integracao" in ci
