"""Contrato de ``smdhc_etl.domain.dimensoes`` com as tabelas de dimensão do DDL."""

from decimal import Decimal

import pytest
from apoio.ddl_catalogo import Catalogo, Tabela, carregar_catalogo
from pydantic import ValidationError

from smdhc_etl.domain.dimensoes import DIMENSOES, ChaveNatural, Dimensao, MembroDimensao

# Chaves naturais que não seguem a regra "UNIQUE igual", conferidas uma a uma.
SCD2_SEM_VERSAO = {
    Dimensao.CREDOR: ("uq_credor_versao", ("num_cpf_cnpj",)),
    Dimensao.DOTACAO: ("uq_dotacao_versao", ("ano_exercicio", "nk_dotacao")),
}
SO_NK = {
    Dimensao.NATUREZA_DESPESA: ("uq_natureza", ("ano_exercicio", "nk_natureza")),
    Dimensao.CONTRATO: ("d_contrato_nk_contrato_key", ("nk_contrato",)),
    Dimensao.COMPROMISSO_PAGAR: ("d_compromisso_pagar_nk_compromisso_key", ("nk_compromisso",)),
    Dimensao.CARTAO_DESPESA: ("d_cartao_despesa_nk_cartao_key", ("nk_cartao",)),
}
COLUNAS_DE_SISTEMA = ("criado_em", "atualizado_em", "hash_atributos")
PREFIXOS_DE_SISTEMA = ("sk_", "id_carga")


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _tabela(catalogo: Catalogo, dimensao: Dimensao) -> Tabela:
    return catalogo.tabela(DIMENSOES[dimensao].tabela)


def test_dimensao_igual_as_31_tabelas_com_membro_desconhecido(catalogo: Catalogo) -> None:
    assert len(catalogo.dimensoes_nao_informado) == 31
    assert tuple(membro.value for membro in Dimensao) == catalogo.dimensoes_nao_informado


def test_dimensoes_cobrem_todas_as_dimensoes_na_ordem_do_ddl() -> None:
    assert tuple(DIMENSOES) == tuple(Dimensao)
    assert all(dimensao.value == spec.tabela for dimensao, spec in DIMENSOES.items())


def test_dimensoes_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        DIMENSOES[Dimensao.EMPRESA] = DIMENSOES[Dimensao.ORGAO]  # type: ignore[index]


@pytest.mark.parametrize("dimensao", list(Dimensao), ids=lambda d: d.value)
def test_coluna_sk_e_a_chave_primaria(catalogo: Catalogo, dimensao: Dimensao) -> None:
    assert _tabela(catalogo, dimensao).chave_primaria == (DIMENSOES[dimensao].coluna_sk,)


@pytest.mark.parametrize("dimensao", list(Dimensao), ids=lambda d: d.value)
def test_chave_natural_corresponde_a_um_unique_do_ddl(
    catalogo: Catalogo, dimensao: Dimensao
) -> None:
    spec = DIMENSOES[dimensao]
    tabela = _tabela(catalogo, dimensao)
    uniques = {u.colunas for u in tabela.uniques}
    if spec.scd2:
        # A chave natural é o UNIQUE de versão sem a coluna "versao".
        assert (*spec.chave_natural, "versao") in uniques
    else:
        assert spec.chave_natural in uniques
    assert len(set(spec.chave_natural)) == len(spec.chave_natural)
    assert set(spec.chave_natural) <= set(tabela.nomes_colunas)


@pytest.mark.parametrize("dimensao", list(SCD2_SEM_VERSAO), ids=lambda d: d.value)
def test_dimensao_scd2_tem_chave_natural_sem_a_coluna_versao(
    catalogo: Catalogo, dimensao: Dimensao
) -> None:
    nome_unique, esperada = SCD2_SEM_VERSAO[dimensao]
    spec = DIMENSOES[dimensao]
    unique = next(u for u in _tabela(catalogo, dimensao).uniques if u.nome == nome_unique)
    assert unique.colunas == (*esperada, "versao")
    assert spec.chave_natural == esperada
    assert "versao" not in spec.chave_natural
    assert spec.scd2 is True


@pytest.mark.parametrize("dimensao", list(SO_NK), ids=lambda d: d.value)
def test_dimensao_so_com_nk_tem_a_coluna_nk_na_chave_natural(
    catalogo: Catalogo, dimensao: Dimensao
) -> None:
    nome_unique, esperada = SO_NK[dimensao]
    spec = DIMENSOES[dimensao]
    unique = next(u for u in _tabela(catalogo, dimensao).uniques if u.nome == nome_unique)
    assert unique.colunas == esperada
    assert spec.chave_natural == esperada
    assert any(coluna.startswith("nk_") for coluna in spec.chave_natural)
    assert spec.scd2 is False


@pytest.mark.parametrize("dimensao", list(Dimensao), ids=lambda d: d.value)
def test_colunas_de_atributo_existem_e_nao_sao_colunas_de_sistema(
    catalogo: Catalogo, dimensao: Dimensao
) -> None:
    spec = DIMENSOES[dimensao]
    tabela = _tabela(catalogo, dimensao)
    atributos = spec.colunas_atributo
    assert len(set(atributos)) == len(atributos)
    assert set(atributos) <= set(tabela.nomes_colunas)
    assert spec.coluna_sk not in atributos
    assert not set(atributos) & set(tabela.chave_primaria)
    for coluna in atributos:
        assert not coluna.startswith(PREFIXOS_DE_SISTEMA), coluna
        assert coluna not in COLUNAS_DE_SISTEMA
        assert not coluna.startswith("nk_"), coluna


@pytest.mark.parametrize("dimensao", list(Dimensao), ids=lambda d: d.value)
def test_scd2_e_verdadeiro_so_nas_tabelas_com_versao_e_vigencia(
    catalogo: Catalogo, dimensao: Dimensao
) -> None:
    colunas = set(_tabela(catalogo, dimensao).nomes_colunas)
    tem_vigencia = {"versao", "valido_de", "valido_ate"} <= colunas
    assert DIMENSOES[dimensao].scd2 is tem_vigencia


def test_scd2_so_em_credor_e_dotacao() -> None:
    assert {d for d, spec in DIMENSOES.items() if spec.scd2} == {Dimensao.CREDOR, Dimensao.DOTACAO}


# ---------------------------------------------------------------------------
# ChaveNatural e MembroDimensao
# ---------------------------------------------------------------------------


def _orgao(ano: int, empresa: str, orgao: str) -> ChaveNatural:
    pai = ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(ano, empresa))
    return ChaveNatural(dimensao=Dimensao.ORGAO, valores=(ano, pai, orgao))


def test_chave_natural_aninhada_e_comparavel() -> None:
    assert _orgao(2026, "01", "08") == _orgao(2026, "01", "08")
    assert _orgao(2026, "01", "08") != _orgao(2026, "01", "09")
    assert _orgao(2026, "01", "08") != _orgao(2026, "02", "08")


def test_chave_natural_aninhada_serve_de_chave_de_dicionario() -> None:
    indice = {_orgao(2026, "01", "08"): "SMDHC", _orgao(2026, "01", "09"): "outro"}
    assert indice[_orgao(2026, "01", "08")] == "SMDHC"
    assert len(indice) == 2
    assert len({_orgao(2026, "01", "08"), _orgao(2026, "01", "08")}) == 1
    assert hash(_orgao(2026, "01", "08")) == hash(_orgao(2026, "01", "08"))


def test_chave_natural_e_imutavel_e_nao_aceita_coercao() -> None:
    chave = _orgao(2026, "01", "08")
    with pytest.raises(ValidationError):
        chave.dimensao = Dimensao.EMPRESA  # type: ignore[misc]  # modelo congelado
    with pytest.raises(ValidationError):
        ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2026, 1.5))  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ChaveNatural(dimensao="d_inexistente", valores=("01",))  # type: ignore[arg-type]


def test_membro_dimensao_inferido_e_distinto_do_membro_real() -> None:
    chave = _orgao(2026, "01", "08")
    inferido = MembroDimensao(chave=chave, atributos={}, inferido=True)
    real = MembroDimensao(chave=chave, atributos={"sigla_orgao": "SMDHC"}, inferido=False)
    assert inferido.inferido is True
    assert real.inferido is False
    assert inferido.chave == real.chave
    assert inferido != real


def test_membro_dimensao_exige_inferido_e_aceita_chave_natural_nos_atributos() -> None:
    chave = _orgao(2026, "01", "08")
    with pytest.raises(ValidationError):
        MembroDimensao(chave=chave, atributos={})  # type: ignore[call-arg]
    pai = ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2026, "01"))
    membro = MembroDimensao(chave=chave, atributos={"sk_empresa": pai}, inferido=False)
    assert membro.atributos["sk_empresa"] == pai


def test_membro_dimensao_atributos_aceitam_valor_json_com_decimal_e_recusam_float() -> None:
    chave = _orgao(2026, "01", "08")
    atributos = {
        "valor": Decimal("1.50"),
        "n": 2,
        "ativo": True,
        "sigla": "SMDHC",
        "vazio": None,
        "lista": [Decimal("0.10"), {"a": [None]}],
    }
    membro = MembroDimensao(chave=chave, atributos=atributos, inferido=False)
    assert membro.atributos == atributos
    for invalido in (1.5, 2.0, [1.5], {"a": {"b": 0.1}}):
        with pytest.raises(ValidationError):
            MembroDimensao(chave=chave, atributos={"x": invalido}, inferido=False)
