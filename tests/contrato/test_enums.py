"""Contrato de ``smdhc_etl.domain.enums`` com as listas ``CHECK ... IN`` do DDL.

Cada enum deve ter os mesmos valores, na mesma ordem, da lista da constraint indicada na sua
docstring. As exceções são ``OrigemDado`` (linhas de ``d_origem_dado``) e ``CategoriaErro`` (sem
``CHECK``: os membros são uma decisão do projeto).
"""

from enum import StrEnum

import pytest
from apoio.ddl_catalogo import Catalogo, carregar_catalogo

from smdhc_etl.domain.enums import (
    CategoriaErro,
    FinalidadeRequisicao,
    MetodoRequisicao,
    OrigemDado,
    StatusCarga,
    StatusCorrecao,
    StatusSof,
    TipoCarga,
    TipoEventoContrato,
    TipoNaturezaCredor,
)


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _valores_do_check(
    catalogo: Catalogo, tabela: str, constraint: str, coluna: str
) -> tuple[object, ...]:
    """Valores da única lista ``IN`` (não negada) da constraint, sobre a coluna indicada."""
    checks = [c for c in catalogo.tabela(tabela).checks if c.nome == constraint]
    assert len(checks) == 1, f"{tabela}.{constraint} não encontrada"
    listas = checks[0].listas_in
    assert len(listas) == 1
    assert listas[0].expressao == coluna
    assert not listas[0].negada
    return listas[0].valores


@pytest.mark.parametrize(
    ("enum", "tabela", "constraint", "coluna"),
    [
        (StatusCarga, "controle_carga", "chk_carga_status", "status"),
        (TipoCarga, "controle_carga", "chk_carga_tipo", "tipo_carga"),
        (MetodoRequisicao, "etl_requisicao", "chk_requisicao_metodo", "metodo"),
        (FinalidadeRequisicao, "etl_requisicao", "chk_requisicao_finalidade", "finalidade"),
        (StatusSof, "etl_requisicao", "chk_requisicao_status", "status_sof"),
        (StatusCorrecao, "erro_registro_carga", "chk_erro_status", "status_correcao"),
        (TipoEventoContrato, "f_contrato_evento", "chk_fce_tipo", "tipo_evento"),
        (TipoNaturezaCredor, "d_credor", "chk_credor_tipo", "txt_tipo_natureza"),
    ],
    ids=lambda valor: valor.__name__ if isinstance(valor, type) else str(valor),
)
def test_enum_igual_a_lista_check_do_ddl(
    catalogo: Catalogo,
    enum: type[StrEnum],
    tabela: str,
    constraint: str,
    coluna: str,
) -> None:
    esperado = _valores_do_check(catalogo, tabela, constraint, coluna)
    assert tuple(membro.value for membro in enum) == esperado


@pytest.mark.parametrize(
    ("enum", "tabela", "constraint"),
    [
        (StatusCarga, "controle_carga", "chk_carga_status"),
        (TipoNaturezaCredor, "d_credor", "chk_credor_tipo"),
    ],
)
def test_docstring_indica_tabela_e_constraint_de_origem(
    enum: type[StrEnum], tabela: str, constraint: str
) -> None:
    assert enum.__doc__ is not None
    assert f"``{tabela}``" in enum.__doc__
    assert f"``{constraint}``" in enum.__doc__


def test_origem_dado_igual_as_linhas_de_d_origem_dado(catalogo: Catalogo) -> None:
    codigos = tuple(linha["cod_origem_dado"] for linha in catalogo.origens)
    assert tuple(membro.value for membro in OrigemDado) == codigos


def test_origem_dado_coluna_de_carga_nao_tem_check_in(catalogo: Catalogo) -> None:
    """``controle_carga.cod_origem_dado`` é uma FK, não uma lista ``IN``."""
    carga = catalogo.tabela("controle_carga")
    assert all(
        lista.expressao != "cod_origem_dado" for check in carga.checks for lista in check.listas_in
    )


def test_categoria_erro_tem_os_sete_membros_do_projeto() -> None:
    """A lista é decisão do projeto (seis do plano e o aviso); o nome repete o valor."""
    esperado = (
        "VALIDACAO_SCHEMA",
        "NORMALIZACAO_VALOR",
        "CHAVE_NATURAL_INVALIDA",
        "INTEGRIDADE_REFERENCIAL",
        "REQUISICAO_SOF",
        "REGRA_NEGOCIO",
        "AVISO_QUALIDADE",
    )
    assert tuple(membro.value for membro in CategoriaErro) == esperado
    assert tuple(membro.name for membro in CategoriaErro) == esperado


def test_categoria_erro_cabe_em_varchar_40(catalogo: Catalogo) -> None:
    limite = int(catalogo.tabela("erro_registro_carga").coluna("categoria_erro").tipo[8:-1])
    assert all(len(membro.value) <= limite for membro in CategoriaErro)


def test_categoria_erro_continua_sem_check_no_ddl(catalogo: Catalogo) -> None:
    tabela = catalogo.tabela("erro_registro_carga")
    assert tabela.coluna("categoria_erro").tipo == "VARCHAR(40)"
    for check in tabela.checks:
        assert all(lista.expressao != "categoria_erro" for lista in check.listas_in)
        assert all(padrao.expressao != "categoria_erro" for padrao in check.padroes_regex)
        assert "categoria_erro" not in check.expressao
    assert tabela.padrao_regex("categoria_erro") is None


@pytest.mark.parametrize(
    "enum",
    [
        OrigemDado,
        StatusCarga,
        TipoCarga,
        MetodoRequisicao,
        FinalidadeRequisicao,
        StatusSof,
        StatusCorrecao,
        TipoEventoContrato,
        TipoNaturezaCredor,
    ],
)
def test_nome_do_membro_repete_o_valor(enum: type[StrEnum]) -> None:
    assert all(membro.name == membro.value for membro in enum)
