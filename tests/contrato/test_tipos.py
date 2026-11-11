"""Contrato de ``smdhc_etl.domain.tipos`` com os CHECKs, domínios e ``d_tempo`` do DDL."""

import json
import re
from datetime import date
from decimal import Decimal
from typing import Any, get_args

import pytest
from apoio.ddl_catalogo import CAMINHO_DDL, Catalogo, carregar_catalogo
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo
from pydantic.types import StringConstraints

from smdhc_etl.domain.tipos import (
    LARGURA_CODIGO,
    MEMBRO_DESCONHECIDO,
    PADRAO_FONTE_RECURSO,
    TEXTO_NAO_INFORMADO,
    CodigoContaDespesa,
    CodigoFonteRecurso,
    CodigoItemDespesa,
    Competencia,
    HashSha512,
    TipoCodigo,
    ValorJson,
    ValorMonetario,
)

# Tabela e coluna do DDL que cada TipoCodigo representa.
COLUNA_DO_CODIGO = {
    TipoCodigo.EMPRESA: ("d_empresa", "cod_empresa"),
    TipoCodigo.ORGAO: ("d_orgao", "cod_orgao"),
    TipoCodigo.UNIDADE: ("d_unidade", "cod_unidade"),
    TipoCodigo.FUNCAO: ("d_funcao", "cod_funcao"),
    TipoCodigo.SUBFUNCAO: ("d_subfuncao", "cod_subfuncao"),
    TipoCodigo.PROGRAMA: ("d_programa", "cod_programa"),
    TipoCodigo.PROJETO_ATIVIDADE: ("d_projeto_atividade", "cod_projeto_atividade"),
    TipoCodigo.CATEGORIA: ("d_categoria_despesa", "cod_categoria"),
    TipoCodigo.GRUPO: ("d_grupo_despesa", "cod_grupo"),
    TipoCodigo.MODALIDADE: ("d_modalidade", "cod_modalidade"),
    TipoCodigo.ELEMENTO: ("d_elemento", "cod_elemento"),
    TipoCodigo.SUBELEMENTO: ("d_subelemento", "cod_subelemento"),
}
# Colunas de código com padrão próprio no DDL: ficam fora de LARGURA_CODIGO.
COLUNAS_COM_OUTRO_PADRAO = (
    ("d_fonte_recurso", "cod_fonte_recurso"),
    ("d_natureza_despesa", "cod_cta_desp_sof"),
    ("d_item_despesa", "cod_item_despesa"),
)
PADRAO_NUMERICO = re.compile(r"^\^\[0-9\]\{1,(\d+)\}\$$")
MAXIMO_MONETARIO = Decimal("9999999999999999.99")  # NUMERIC(18,2)


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _metadados(anotado: Any, tipo: type) -> list[Any]:
    """Metadados do tipo ``Annotated`` que são instâncias de ``tipo``."""
    return [m for m in get_args(anotado)[1:] if isinstance(m, tipo)]


def _restricoes_de_texto(anotado: Any) -> StringConstraints:
    (restricao,) = _metadados(anotado, StringConstraints)
    assert isinstance(restricao, StringConstraints)
    return restricao


def _tamanho_varchar(catalogo: Catalogo, tabela: str, coluna: str) -> int:
    achado = re.fullmatch(r"VARCHAR\((\d+)\)", catalogo.tabela(tabela).coluna(coluna).tipo)
    assert achado is not None
    return int(achado.group(1))


# ---------------------------------------------------------------------------
# LARGURA_CODIGO
# ---------------------------------------------------------------------------


def test_largura_codigo_cobre_todos_os_tipos_de_codigo() -> None:
    assert set(LARGURA_CODIGO) == set(TipoCodigo) == set(COLUNA_DO_CODIGO)
    assert len(LARGURA_CODIGO) == 12


@pytest.mark.parametrize("tipo", list(TipoCodigo), ids=lambda t: t.value)
def test_largura_aponta_para_coluna_com_check_numerico_e_cabe_no_limite(
    catalogo: Catalogo, tipo: TipoCodigo
) -> None:
    tabela, coluna = COLUNA_DO_CODIGO[tipo]
    padrao = catalogo.tabela(tabela).padrao_regex(coluna)
    assert padrao is not None, f"{tabela}.{coluna} sem CHECK de padrão"
    achado = PADRAO_NUMERICO.match(padrao)
    assert achado is not None, f"{tabela}.{coluna}: padrão inesperado {padrao!r}"
    assert 1 <= LARGURA_CODIGO[tipo] <= int(achado.group(1))


def test_largura_codigo_e_somente_leitura() -> None:
    with pytest.raises(TypeError):
        LARGURA_CODIGO[TipoCodigo.EMPRESA] = 9  # type: ignore[index]


@pytest.mark.parametrize(("tabela", "coluna"), COLUNAS_COM_OUTRO_PADRAO)
def test_codigo_com_outro_padrao_nao_esta_em_largura_codigo(
    catalogo: Catalogo, tabela: str, coluna: str
) -> None:
    padrao = catalogo.tabela(tabela).padrao_regex(coluna)
    assert padrao is not None
    assert PADRAO_NUMERICO.match(padrao) is None
    assert (tabela, coluna) not in COLUNA_DO_CODIGO.values()
    assert coluna.removeprefix("cod_") not in {tipo.value for tipo in LARGURA_CODIGO}


def test_toda_coluna_de_codigo_com_padrao_numerico_limitado_tem_tipo_de_codigo(
    catalogo: Catalogo,
) -> None:
    """Uma coluna ``cod_*`` de dimensão com ``^[0-9]{1,n}$`` sem tipo de código é uma lacuna."""
    sem_tipo = []
    for nome in catalogo.dimensoes_nao_informado:
        tabela = catalogo.tabela(nome)
        for coluna in tabela.nomes_colunas:
            padrao = tabela.padrao_regex(coluna)
            if (
                coluna.startswith("cod_")
                and padrao is not None
                and PADRAO_NUMERICO.match(padrao)
                and (nome, coluna) not in COLUNA_DO_CODIGO.values()
            ):
                sem_tipo.append((nome, coluna))
    assert sem_tipo == []


# ---------------------------------------------------------------------------
# Códigos como texto
# ---------------------------------------------------------------------------


def test_fonte_recurso_igual_ao_ddl(catalogo: Catalogo) -> None:
    restricao = _restricoes_de_texto(CodigoFonteRecurso)
    tabela = catalogo.tabela("d_fonte_recurso")
    assert restricao.pattern == PADRAO_FONTE_RECURSO == tabela.padrao_regex("cod_fonte_recurso")
    assert restricao.max_length == _tamanho_varchar(
        catalogo, "d_fonte_recurso", "cod_fonte_recurso"
    )
    assert restricao.strict is True


def test_item_despesa_igual_ao_ddl(catalogo: Catalogo) -> None:
    restricao = _restricoes_de_texto(CodigoItemDespesa)
    tabela = catalogo.tabela("d_item_despesa")
    assert restricao.pattern == tabela.padrao_regex("cod_item_despesa")
    assert restricao.max_length == _tamanho_varchar(catalogo, "d_item_despesa", "cod_item_despesa")
    assert restricao.strict is True


def test_conta_despesa_igual_ao_ddl(catalogo: Catalogo) -> None:
    """O limite de tamanho da conta está no padrão (``{6,8}``), igual ao ``VARCHAR(8)``."""
    restricao = _restricoes_de_texto(CodigoContaDespesa)
    tabela = catalogo.tabela("d_natureza_despesa")
    assert restricao.pattern == tabela.padrao_regex("cod_cta_desp_sof")
    assert restricao.strict is True
    limite = _tamanho_varchar(catalogo, "d_natureza_despesa", "cod_cta_desp_sof")
    assert isinstance(restricao.pattern, str)
    assert restricao.pattern.endswith(f",{limite}}}$")
    adaptador = TypeAdapter(CodigoContaDespesa)
    assert adaptador.validate_python("9" * limite) == "9" * limite
    with pytest.raises(ValidationError):
        adaptador.validate_python("9" * (limite + 1))


@pytest.mark.parametrize("valor", ["8", "08", "00.1.500.9001", "1.2", "9" * 30])
def test_fonte_recurso_aceita(valor: str) -> None:
    assert TypeAdapter(CodigoFonteRecurso).validate_python(valor) == valor


@pytest.mark.parametrize(
    "valor", ["00.1.a", "8.", ".8", "", "1..2", "8\n", " 8", "9" * 31, "1." + "9" * 29]
)
def test_fonte_recurso_rejeita(valor: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(CodigoFonteRecurso).validate_python(valor)


def test_fonte_recurso_rejeita_numero() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(CodigoFonteRecurso).validate_python(8)


def test_item_despesa_respeita_limite_e_padrao() -> None:
    adaptador = TypeAdapter(CodigoItemDespesa)
    assert adaptador.validate_python("9" * 20) == "9" * 20
    for invalido in ("9" * 21, "", "12a", "1.2", "1\n"):
        with pytest.raises(ValidationError):
            adaptador.validate_python(invalido)


@pytest.mark.parametrize("valor", ["123456", "1234567", "12345678"])
def test_conta_despesa_aceita_6_a_8_digitos(valor: str) -> None:
    assert TypeAdapter(CodigoContaDespesa).validate_python(valor) == valor


@pytest.mark.parametrize("valor", ["12345", "123456789", "12345a", "", "123456\n"])
def test_conta_despesa_rejeita(valor: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(CodigoContaDespesa).validate_python(valor)


def test_constantes_do_membro_desconhecido() -> None:
    assert MEMBRO_DESCONHECIDO == -1
    assert TEXTO_NAO_INFORMADO == "Nao Informado"


# ---------------------------------------------------------------------------
# ValorMonetario
# ---------------------------------------------------------------------------

_valor_monetario = TypeAdapter(ValorMonetario)


def test_valor_monetario_e_compativel_com_o_dominio_do_ddl(catalogo: Catalogo) -> None:
    dominio = catalogo.dominio("valor_monetario")
    achado = re.fullmatch(r"NUMERIC\((\d+),(\d+)\)", dominio.tipo)
    assert achado is not None
    precisao, escala = int(achado.group(1)), int(achado.group(2))
    (info,) = _metadados(ValorMonetario, FieldInfo)
    regras: dict[str, Any] = {}
    for metadado in info.metadata:
        regras.update(vars(metadado))
    assert regras["max_digits"] == precisao
    assert regras["decimal_places"] == escala
    assert regras["strict"] is True
    assert regras["allow_inf_nan"] is False
    # O CHECK do domínio recusa NaN e Infinity.
    (lista,) = dominio.listas_in
    assert lista.negada
    assert set(lista.valores) == {"NaN", "Infinity", "-Infinity"}
    for invalido in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
        with pytest.raises(ValidationError):
            _valor_monetario.validate_python(invalido)
    # Maior e menor valor de NUMERIC(18,2).
    limite = Decimal(10) ** (precisao - escala) - Decimal(1).scaleb(-escala)
    assert limite == MAXIMO_MONETARIO
    assert _valor_monetario.validate_python(limite) == limite
    assert _valor_monetario.validate_python(-limite) == -limite
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(limite + Decimal("0.01"))


@given(
    st.decimals(min_value=-MAXIMO_MONETARIO, max_value=MAXIMO_MONETARIO, places=2, allow_nan=False)
)
def test_valor_monetario_aceita_decimais_validos(valor: Decimal) -> None:
    """Inclui zero e negativos: até 18 dígitos e 2 casas."""
    assert _valor_monetario.validate_python(valor) == valor


@pytest.mark.parametrize("valor", [Decimal(0), Decimal("0.00"), Decimal("-0.01"), Decimal("-5")])
def test_valor_monetario_aceita_zero_e_negativos(valor: Decimal) -> None:
    assert _valor_monetario.validate_python(valor) == valor


@pytest.mark.parametrize("valor", [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity")])
def test_valor_monetario_rejeita_nao_finitos(valor: Decimal) -> None:
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(valor)


@given(
    st.one_of(
        st.floats(allow_nan=True, allow_infinity=True),
        st.text(),
        st.decimals(places=2, allow_nan=False, allow_infinity=False).map(str),
        st.integers(),
    )
)
def test_valor_monetario_rejeita_outros_tipos(valor: float | str | int) -> None:
    """Modo estrito: só ``Decimal`` é aceito (nem ``float``, ``str``, ``int`` nem ``bool``)."""
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(valor)


def test_valor_monetario_rejeita_bool() -> None:
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(True)


@given(
    st.integers(min_value=1, max_value=10**17 - 1)
    .filter(lambda n: n % 10 != 0)
    .flatmap(lambda n: st.sampled_from([1, -1]).map(lambda sinal: Decimal(sinal * n).scaleb(-3)))
)
def test_valor_monetario_rejeita_tres_casas(valor: Decimal) -> None:
    """Terceira casa diferente de zero (até 17 dígitos, para só a escala ser a causa)."""
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(valor)


@given(
    st.integers(min_value=10**18, max_value=10**24).flatmap(
        lambda n: st.sampled_from([1, -1]).map(lambda sinal: Decimal(sinal * n).scaleb(-2))
    )
)
def test_valor_monetario_rejeita_mais_de_18_digitos(valor: Decimal) -> None:
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(valor)


def test_valor_monetario_normaliza_antes_de_contar_casas() -> None:
    """Comportamento documentado do pydantic, não um defeito.

    O pydantic remove zeros finais antes de contar as casas: ``Decimal("1.500")`` tem 3 casas na
    escrita, mas vale ``1.5``, e ``Decimal("1E+2")`` vale ``100``. Ambos cabem em NUMERIC(18,2),
    então são aceitos, com o valor preservado.
    """
    assert _valor_monetario.validate_python(Decimal("1.500")) == Decimal("1.5")
    assert _valor_monetario.validate_python(Decimal("1E+2")) == Decimal(100)
    with pytest.raises(ValidationError):
        _valor_monetario.validate_python(Decimal("1.501"))


# ---------------------------------------------------------------------------
# HashSha512
# ---------------------------------------------------------------------------

_hash = TypeAdapter(HashSha512)
_HEX = "0123456789abcdef"


def test_hash_sha512_usa_o_padrao_do_dominio_do_ddl(catalogo: Catalogo) -> None:
    dominio = catalogo.dominio("hash_sha512")
    (padrao,) = dominio.padroes_regex
    assert not padrao.negada
    assert _restricoes_de_texto(HashSha512).pattern == padrao.padrao
    assert dominio.tipo == "VARCHAR(128)"
    assert _restricoes_de_texto(HashSha512).strict is True


@given(st.text(alphabet=_HEX, min_size=128, max_size=128))
def test_hash_sha512_aceita_hex_minusculo_de_128_caracteres(valor: str) -> None:
    assert _hash.validate_python(valor) == valor


@given(
    st.one_of(
        st.text(alphabet=_HEX, min_size=0, max_size=127),
        st.text(alphabet=_HEX, min_size=129, max_size=200),
    )
)
def test_hash_sha512_rejeita_tamanho_diferente_de_128(valor: str) -> None:
    with pytest.raises(ValidationError):
        _hash.validate_python(valor)


@given(
    base=st.text(alphabet=_HEX, min_size=128, max_size=128),
    posicao=st.integers(min_value=0, max_value=127),
    letra=st.sampled_from("ABCDEF"),
)
def test_hash_sha512_rejeita_maiuscula(base: str, posicao: int, letra: str) -> None:
    valor = base[:posicao] + letra + base[posicao + 1 :]
    with pytest.raises(ValidationError):
        _hash.validate_python(valor)


@given(
    base=st.text(alphabet=_HEX, min_size=128, max_size=128),
    posicao=st.integers(min_value=0, max_value=127),
    intruso=st.sampled_from("ghijklmnopqrstuvwxyz GHIJ-_.+/\t"),
)
def test_hash_sha512_rejeita_caractere_nao_hexadecimal(
    base: str, posicao: int, intruso: str
) -> None:
    valor = base[:posicao] + intruso + base[posicao + 1 :]
    with pytest.raises(ValidationError):
        _hash.validate_python(valor)


def test_hash_sha512_rejeita_quebra_de_linha_no_fim_e_bytes() -> None:
    with pytest.raises(ValidationError):
        _hash.validate_python("a" * 127 + "\n")
    with pytest.raises(ValidationError):
        _hash.validate_python(b"a" * 128)


# ---------------------------------------------------------------------------
# Competencia
# ---------------------------------------------------------------------------


def _intervalo_de_d_tempo() -> tuple[date, date]:
    """Primeiro e último dia carregados em ``d_tempo``, lidos da chamada de ``popular_d_tempo``."""
    ddl = CAMINHO_DDL.read_text(encoding="utf-8")
    carga = re.search(
        r"SELECT dw_smdhc\.popular_d_tempo\(DATE '(\d{4}-\d\d-\d\d)', DATE '(\d{4}-\d\d-\d\d)'\)",
        ddl,
    )
    assert carga is not None
    return date.fromisoformat(carga.group(1)), date.fromisoformat(carga.group(2))


def test_competencia_cobre_o_intervalo_de_d_tempo() -> None:
    inicio, fim = _intervalo_de_d_tempo()
    assert (inicio, fim) == (date(2003, 1, 1), date(2100, 12, 31))
    assert Competencia(ano=inicio.year, mes=inicio.month).inicio == inicio
    ultima = Competencia(ano=fim.year, mes=fim.month)
    assert ultima.inicio <= fim
    with pytest.raises(ValidationError):
        Competencia(ano=inicio.year - 1, mes=12)
    with pytest.raises(ValidationError):
        Competencia(ano=fim.year + 1, mes=1)


def test_competencia_aceita_os_limites() -> None:
    assert Competencia(ano=2003, mes=1).inicio == date(2003, 1, 1)
    assert Competencia(ano=2100, mes=12).inicio == date(2100, 12, 1)
    assert Competencia(ano=2026, mes=7).inicio == date(2026, 7, 1)


@pytest.mark.parametrize(
    ("ano", "mes"),
    [(2002, 12), (2101, 1), (2101, 12), (2026, 0), (2026, 13), (2026, -1), (0, 1)],
)
def test_competencia_rejeita_fora_dos_limites(ano: int, mes: int) -> None:
    with pytest.raises(ValidationError):
        Competencia(ano=ano, mes=mes)


@given(ano=st.integers(2003, 2100), mes=st.integers(1, 12))
def test_competencia_inicio_e_o_primeiro_dia_do_mes(ano: int, mes: int) -> None:
    assert Competencia(ano=ano, mes=mes).inicio == date(ano, mes, 1)


def test_competencia_e_imutavel_comparavel_e_hashable() -> None:
    competencia = Competencia(ano=2026, mes=7)
    with pytest.raises(ValidationError):
        competencia.mes = 8  # type: ignore[misc]  # modelo congelado
    assert competencia == Competencia(ano=2026, mes=7)
    assert competencia != Competencia(ano=2026, mes=8)
    assert {competencia: 1}[Competencia(ano=2026, mes=7)] == 1
    assert isinstance(competencia, BaseModel)


# --- ValorJson -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "valor",
    [
        "texto",
        "",
        0,
        -7,
        True,
        False,
        None,
        Decimal("1.50"),
        Decimal("0"),
        [],
        {},
        [1, "a", None, Decimal("2.5"), [True, [None]]],
        {"a": {"b": [Decimal("0.10"), {"c": None}]}, "d": 1},
    ],
)
def test_valor_json_aceita_o_que_json_loads_produz_com_parse_float_decimal(valor: object) -> None:
    resultado = TypeAdapter(ValorJson).validate_python(valor)
    assert resultado == valor
    assert type(resultado) is type(valor)


def test_valor_json_equivale_a_json_loads_com_parse_float_decimal() -> None:
    texto = '{"v": 61511.59, "n": 90000, "l": [0.1, "x", null, true], "o": {"k": -2.50}}'
    lido = json.loads(texto, parse_float=Decimal)
    assert TypeAdapter(ValorJson).validate_python(lido) == lido


@pytest.mark.parametrize(
    "valor",
    [1.5, 2.0, 0.0, float("nan"), float("inf"), [1.5], {"a": 1.5}, {"a": [{"b": 0.1}]}],
)
def test_valor_json_rejeita_float_nativo(valor: object) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(ValorJson).validate_python(valor)


@pytest.mark.parametrize("valor", [Decimal("NaN"), Decimal("Infinity"), {1: "a"}, object()])
def test_valor_json_rejeita_nao_json(valor: object) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(ValorJson).validate_python(valor)


def test_valor_json_dentro_de_modelo_pydantic_recusa_float() -> None:
    class Carga(BaseModel):
        dados: dict[str, ValorJson]

    assert Carga(dados={"v": Decimal("1.5")}).dados == {"v": Decimal("1.5")}
    with pytest.raises(ValidationError):
        Carga(dados={"v": 1.5})
