"""Contrato de ``transformers.facts`` e ``transformers.dimensions`` com o DDL.

Para cada uma das 13 tabelas de fato e das 5 pontes, ``set(model_fields) | COLUNAS_CONTEXTO |
COLUNAS_GERENCIADAS`` tem de ser o conjunto de colunas do DDL, sem sobreposição. A nulabilidade,
os tamanhos, os tipos e as chaves ``sk_*`` dos campos também saem do DDL (oráculo estático em
``apoio.ddl_catalogo``). No fim, a cobertura dos 30 construtores de chave natural.
"""

import inspect
import re
from collections.abc import Iterable, Iterator
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, get_args, get_origin, get_type_hints

import pytest
from apoio.ddl_catalogo import Catalogo, Coluna, Tabela, carregar_catalogo
from pydantic import AwareDatetime, ValidationError
from pydantic.fields import FieldInfo

from smdhc_etl.domain.dimensoes import DIMENSOES, ChaveNatural, Dimensao
from smdhc_etl.domain.enums import TipoEventoContrato
from smdhc_etl.domain.tipos import ValorJson
from smdhc_etl.errors import ErroNormalizacao
from smdhc_etl.transformers import dimensions
from smdhc_etl.transformers.dimensions import CONSTRUTORES_CHAVE, chave_empenho
from smdhc_etl.transformers.facts import (
    DIMENSAO_DA_SK,
    MODELOS_FATO,
    MODELOS_PONTE,
    BContratoCoordenacao,
    BContratoCredor,
    BContratoDotacao,
    BDotacaoCoordenacao,
    BDotacaoPolitica,
    FCompromissoPagarSnapshot,
    FContratoEvento,
    FContratoIndiceAnual,
    FContratoMensal,
    FContratoSnapshot,
    FDespesaCredorSofSnapshot,
    FDespesaSofSnapshot,
    FDotacaoSofSnapshot,
    FEmpenhoSnapshotMensal,
    FExecucaoPainelSnapshot,
    FLiquidacao,
    FMovimentoReceitaSnapshot,
    FReservaSnapshot,
    LinhaFato,
    LinhaPonte,
)

type _Modelo = type[LinhaFato] | type[LinhaPonte]

_TODOS: tuple[_Modelo, ...] = (*MODELOS_FATO, *MODELOS_PONTE)
_NOMES_CONTEXTO = frozenset(
    {"id_carga", "id_requisicao", "cod_origem_dado", "extraido_em", "hash_filtros"}
)
_VIGENCIA_DA_PONTE = frozenset({"valido_de", "valido_ate", "ativo", "id_carga_fim"})
_HASH = "a" * 128

# NOT NULL sem DEFAULT no DDL e mesmo assim opcional no modelo: None é gravado como -1, de forma
# explícita (Ajuste 2). É a única exceção à regra "NOT NULL sem DEFAULT é obrigatório".
_EXCECAO_OBRIGATORIEDADE = (FLiquidacao, "sk_empenho")

_LIMITES_INTEIROS = {
    "smallint": (-(2**15), 2**15 - 1),
    "int": (-(2**31), 2**31 - 1),
    "integer": (-(2**31), 2**31 - 1),
    "bigint": (-(2**63), 2**63 - 1),
}

_CHAVES_DO_GRAO: dict[_Modelo, frozenset[str]] = {
    FDotacaoSofSnapshot: frozenset({"sk_dotacao"}),
    FReservaSnapshot: frozenset({"sk_reserva"}),
    FEmpenhoSnapshotMensal: frozenset({"sk_empenho"}),
    FCompromissoPagarSnapshot: frozenset({"sk_compromisso"}),
    FContratoSnapshot: frozenset({"sk_contrato"}),
    FContratoMensal: frozenset({"sk_contrato"}),
    FContratoEvento: frozenset({"sk_contrato"}),
    FContratoIndiceAnual: frozenset({"sk_contrato"}),
    BDotacaoCoordenacao: frozenset({"sk_dotacao", "sk_coordenacao"}),
    BDotacaoPolitica: frozenset({"sk_dotacao", "sk_politica"}),
    BContratoCredor: frozenset({"sk_contrato", "sk_credor"}),
    BContratoDotacao: frozenset({"sk_contrato", "sk_dotacao"}),
    BContratoCoordenacao: frozenset({"sk_contrato", "sk_coordenacao"}),
}


def _chave(dimensao: Dimensao, *valores: str | int | ChaveNatural) -> ChaveNatural:
    return ChaveNatural(dimensao=dimensao, valores=valores)


_EMPRESA_2024 = _chave(Dimensao.EMPRESA, 2024, "01")
_DOTACAO = _chave(Dimensao.DOTACAO, 2026, "01.08.10.122.4001.2001.33903900.00")
_COORDENACAO = _chave(Dimensao.COORDENACAO, "1")
_POLITICA = _chave(Dimensao.POLITICA, "1")
_CREDOR = _chave(Dimensao.CREDOR, "12345678000195")
_RESERVA = _chave(Dimensao.RESERVA, 2026, 77)
_EMPENHO = _chave(Dimensao.EMPENHO, 2024, _EMPRESA_2024, 1234)
_COMPROMISSO = _chave(Dimensao.COMPROMISSO_PAGAR, "2024|01|1234|567||")
_CONTRATO = _chave(Dimensao.CONTRATO, "2026|01|9")
_JAN_2026 = date(2026, 1, 1)

_MINIMOS: dict[_Modelo, dict[str, Any]] = {
    FDotacaoSofSnapshot: {
        "sk_dotacao": _DOTACAO,
        "ano_exercicio": 2026,
        "ano_execucao": 2026,
        "mes_referencia": 1,
        "data_competencia": _JAN_2026,
        "hash_registro": _HASH,
    },
    FReservaSnapshot: {
        "sk_reserva": _RESERVA,
        "ano_referencia": 2026,
        "mes_referencia": 1,
        "data_competencia": _JAN_2026,
        "hash_registro": _HASH,
    },
    FDespesaSofSnapshot: {
        "ano_dotacao": 2026,
        "mes_dotacao": 1,
        "data_competencia": _JAN_2026,
        "hash_registro": _HASH,
    },
    FDespesaCredorSofSnapshot: {
        "ano_exercicio": 2026,
        "mes_empenho": 1,
        "data_competencia": _JAN_2026,
        "hash_registro": _HASH,
    },
    FEmpenhoSnapshotMensal: {
        "sk_empenho": _EMPENHO,
        "ano_referencia": 2024,
        "mes_referencia": 1,
        "data_competencia": date(2024, 1, 1),
        "hash_registro": _HASH,
    },
    FLiquidacao: {"cod_liquidacao": 1, "ano_liquidacao": 2024, "hash_registro": _HASH},
    FCompromissoPagarSnapshot: {"sk_compromisso": _COMPROMISSO, "hash_registro": _HASH},
    FContratoSnapshot: {"sk_contrato": _CONTRATO, "hash_registro": _HASH},
    FContratoMensal: {
        "sk_contrato": _CONTRATO,
        "mes_referencia": _JAN_2026,
        "hash_registro": _HASH,
    },
    FContratoEvento: {
        "sk_contrato": _CONTRATO,
        "nk_evento": "ADITAMENTO|1",
        "tipo_evento": TipoEventoContrato.ADITAMENTO,
        "hash_registro": _HASH,
    },
    FContratoIndiceAnual: {
        "sk_contrato": _CONTRATO,
        "ano_referencia": 2026,
        "hash_registro": _HASH,
    },
    FMovimentoReceitaSnapshot: {
        "ano_exercicio": 2026,
        "cod_movimento_receita": "1",
        "hash_registro": _HASH,
    },
    FExecucaoPainelSnapshot: {
        "nk_linha": "linha-1",
        "ano_referencia": 2026,
        "data_referencia": date(2026, 1, 31),
        "hash_registro": _HASH,
    },
    BDotacaoCoordenacao: {"sk_dotacao": _DOTACAO, "sk_coordenacao": _COORDENACAO},
    BDotacaoPolitica: {"sk_dotacao": _DOTACAO, "sk_politica": _POLITICA},
    BContratoCredor: {"sk_contrato": _CONTRATO, "sk_credor": _CREDOR},
    BContratoDotacao: {"sk_contrato": _CONTRATO, "sk_dotacao": _DOTACAO},
    BContratoCoordenacao: {"sk_contrato": _CONTRATO, "sk_coordenacao": _COORDENACAO},
}


@pytest.fixture(scope="module")
def catalogo() -> Catalogo:
    return carregar_catalogo()


def _id(valor: object) -> str:
    """Identificador de caso do pytest: a tabela, para modelos, e o texto, para o resto."""
    return str(getattr(valor, "TABELA", valor))


def _tabela(catalogo: Catalogo, modelo: _Modelo) -> Tabela:
    return catalogo.tabela(modelo.TABELA)


# ---------------------------------------------------------------------------
# Leitura das anotações dos campos
# ---------------------------------------------------------------------------


def _coletar(metadados: Iterable[object], destino: dict[str, Any]) -> None:
    """Junta as restrições (``ge``, ``max_length``, ``pattern`` ...) de uma lista de metadados."""
    for item in metadados:
        if isinstance(item, FieldInfo):
            _coletar(item.metadata, destino)
        for nome in (
            "ge",
            "le",
            "gt",
            "lt",
            "min_length",
            "max_length",
            "max_digits",
            "decimal_places",
            "pattern",
        ):
            valor = getattr(item, nome, None)
            if valor is not None:
                destino[nome] = valor


def _analisar(campo: FieldInfo) -> tuple[Any, bool, dict[str, Any]]:
    """Devolve (tipo base, aceita ``None``, restrições) de um campo do modelo.

    Aceita ``T``, ``T | None`` e ``Annotated[T, ...]`` com ou sem ``| None``. Uniões com mais de
    um tipo além de ``None`` não existem nos modelos e falham aqui.
    """
    restricoes: dict[str, Any] = {}
    _coletar(campo.metadata, restricoes)
    anotacao: Any = campo.annotation
    argumentos = get_args(anotacao)
    aceita_none = type(None) in argumentos
    if aceita_none:
        restante = [a for a in argumentos if a is not type(None)]
        assert len(restante) == 1, f"união inesperada: {anotacao!r}"
        anotacao = restante[0]
    if get_origin(anotacao) is Annotated:
        _coletar(anotacao.__metadata__, restricoes)
        anotacao = get_args(anotacao)[0]
    return anotacao, aceita_none, restricoes


def _tipo_ddl(catalogo: Catalogo, coluna: Coluna) -> tuple[str, tuple[int, ...], str | None]:
    """Tipo da coluna em minúsculas, seus argumentos e o domínio (se houver).

    Um domínio do schema ``dw_smdhc`` é resolvido para o tipo base declarado no ``CREATE DOMAIN``.
    """
    dominio: str | None = None
    tipo = coluna.tipo
    if tipo.lower().startswith("dw_smdhc."):
        dominio = tipo.split(".", 1)[1]
        tipo = catalogo.dominio(dominio).tipo
    achado = re.fullmatch(r"(\w+)(?:\((\d+)(?:\s*,\s*(\d+))?\))?", tipo.strip())
    assert achado is not None, f"tipo DDL não reconhecido: {coluna.tipo!r}"
    argumentos = tuple(int(g) for g in achado.groups()[1:] if g is not None)
    return achado.group(1).lower(), argumentos, dominio


def _padrao_nulo(coluna: Coluna) -> bool:
    return coluna.padrao is None


# ---------------------------------------------------------------------------
# Colunas: modelo + contexto + gerenciadas = DDL
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_tabela_do_modelo_existe_no_ddl(catalogo: Catalogo, modelo: _Modelo) -> None:
    assert modelo.TABELA in {t.nome for t in catalogo.tabelas}


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_campos_contexto_e_gerenciadas_sao_as_colunas_do_ddl(
    catalogo: Catalogo, modelo: _Modelo
) -> None:
    campos = set(modelo.model_fields)
    colunas = set(_tabela(catalogo, modelo).nomes_colunas)
    uniao = campos | modelo.COLUNAS_CONTEXTO | modelo.COLUNAS_GERENCIADAS
    assert uniao == colunas, (
        f"faltam no modelo: {sorted(colunas - uniao)}; sobram no modelo: {sorted(uniao - colunas)}"
    )


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_campos_contexto_e_gerenciadas_sao_disjuntos(modelo: _Modelo) -> None:
    campos = frozenset(modelo.model_fields)
    assert campos.isdisjoint(modelo.COLUNAS_CONTEXTO)
    assert campos.isdisjoint(modelo.COLUNAS_GERENCIADAS)
    assert modelo.COLUNAS_CONTEXTO.isdisjoint(modelo.COLUNAS_GERENCIADAS)


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_contexto_e_exatamente_o_que_a_tabela_tem_de_contexto(
    catalogo: Catalogo, modelo: _Modelo
) -> None:
    colunas = set(_tabela(catalogo, modelo).nomes_colunas)
    contexto = modelo.COLUNAS_CONTEXTO
    assert contexto == colunas & _NOMES_CONTEXTO
    assert "id_carga" in contexto


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_identity_e_colunas_geradas_estao_entre_as_gerenciadas(
    catalogo: Catalogo, modelo: _Modelo
) -> None:
    tabela = _tabela(catalogo, modelo)
    geradas = {c.nome for c in tabela.colunas if c.identidade or c.geracao is not None}
    assert geradas, "toda tabela tem uma chave primária IDENTITY"
    assert geradas <= modelo.COLUNAS_GERENCIADAS
    permitidas = geradas | {"atualizado_em"}
    if issubclass(modelo, LinhaPonte):
        permitidas |= _VIGENCIA_DA_PONTE
    gerenciadas = modelo.COLUNAS_GERENCIADAS
    assert gerenciadas <= permitidas


def test_as_13_fatos_sao_as_tabelas_com_o_trigger_de_contexto(catalogo: Catalogo) -> None:
    assert len(MODELOS_FATO) == 13
    assert {m.TABELA for m in MODELOS_FATO} == {t.tabela for t in catalogo.triggers_fato}
    assert all(issubclass(m, LinhaFato) for m in MODELOS_FATO)


def test_as_5_pontes_sao_as_tabelas_b_do_ddl(catalogo: Catalogo) -> None:
    assert len(MODELOS_PONTE) == 5
    assert {m.TABELA for m in MODELOS_PONTE} == {
        t.nome for t in catalogo.tabelas if t.nome.startswith("b_")
    }
    assert all(issubclass(m, LinhaPonte) for m in MODELOS_PONTE)


def test_modelos_ficam_na_ordem_do_ddl_e_sem_repeticao(catalogo: Catalogo) -> None:
    posicao = {t.nome: i for i, t in enumerate(catalogo.tabelas)}
    for modelos in (MODELOS_FATO, MODELOS_PONTE):
        indices = [posicao[m.TABELA] for m in modelos]
        assert indices == sorted(set(indices))


def _subclasses(base: type[Any]) -> Iterator[type[Any]]:
    for sub in base.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def test_nao_ha_classe_concreta_fora_de_modelos_fato_e_modelos_ponte() -> None:
    concretas_fato = {c for c in _subclasses(LinhaFato) if "TABELA" in vars(c)}
    concretas_ponte = {c for c in _subclasses(LinhaPonte) if "TABELA" in vars(c)}
    assert concretas_fato == set(MODELOS_FATO)
    assert concretas_ponte == set(MODELOS_PONTE)
    assert not hasattr(LinhaFato, "TABELA")
    assert not hasattr(LinhaPonte, "TABELA")


# ---------------------------------------------------------------------------
# Nulabilidade, obrigatoriedade e valores padrão
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_nulabilidade_e_obrigatoriedade_dos_campos_seguem_o_ddl(
    catalogo: Catalogo, modelo: _Modelo
) -> None:
    tabela = _tabela(catalogo, modelo)
    erros: list[str] = []
    for nome, campo in modelo.model_fields.items():
        coluna = tabela.coluna(nome)
        _, aceita_none, _ = _analisar(campo)
        obrigatorio = campo.is_required()
        local = f"{modelo.TABELA}.{nome}"
        if not coluna.nao_nulo:
            if not (aceita_none and not obrigatorio and campo.default is None):
                erros.append(f"{local}: coluna anulável exige 'X | None' com default None")
        elif _padrao_nulo(coluna):
            if (modelo, nome) == _EXCECAO_OBRIGATORIEDADE:
                if not (aceita_none and not obrigatorio and campo.default is None):
                    erros.append(f"{local}: exceção documentada deve ser 'X | None' = None")
            elif not obrigatorio or aceita_none:
                erros.append(f"{local}: NOT NULL sem DEFAULT exige campo obrigatório sem None")
        elif obrigatorio:
            erros.append(f"{local}: NOT NULL com DEFAULT {coluna.padrao} não pode ser obrigatório")
        elif re.fullmatch(r"-?\d+", coluna.padrao or "") and nome.startswith("sk_"):
            if not (coluna.padrao == "-1" and aceita_none and campo.default is None):
                erros.append(f"{local}: sk_* com DEFAULT -1 exige 'ChaveNatural | None' = None")
        elif re.fullmatch(r"-?\d+", coluna.padrao or ""):
            if aceita_none or campo.default != int(coluna.padrao or ""):
                erros.append(f"{local}: DEFAULT {coluna.padrao} deve ser o default do campo")
        elif coluna.padrao == "CURRENT_DATE":
            if not (aceita_none and campo.default is None):
                erros.append(f"{local}: DEFAULT CURRENT_DATE exige 'date | None' = None")
        else:
            erros.append(f"{local}: DEFAULT {coluna.padrao!r} sem regra no teste")
    assert not erros, "\n".join(erros)


def test_excecao_documentada_e_a_unica_not_null_sem_default_opcional(catalogo: Catalogo) -> None:
    modelo, nome = _EXCECAO_OBRIGATORIEDADE
    coluna = _tabela(catalogo, modelo).coluna(nome)
    assert coluna.nao_nulo
    assert coluna.padrao is None
    assert not modelo.model_fields[nome].is_required()


def test_ordinal_registro_existe_so_onde_o_ddl_tem_e_com_o_mesmo_default(
    catalogo: Catalogo,
) -> None:
    com_ordinal = 0
    for modelo in _TODOS:
        tabela = _tabela(catalogo, modelo)
        assert ("ordinal_registro" in modelo.model_fields) is (
            "ordinal_registro" in tabela.nomes_colunas
        ), modelo.TABELA
        if "ordinal_registro" in modelo.model_fields:
            com_ordinal += 1
            assert tabela.coluna("ordinal_registro").padrao == "1"
            assert modelo.model_fields["ordinal_registro"].default == 1
    assert com_ordinal > 0


# ---------------------------------------------------------------------------
# Tamanhos e tipos
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_max_length_de_varchar_e_char_igual_ao_ddl(catalogo: Catalogo, modelo: _Modelo) -> None:
    tabela = _tabela(catalogo, modelo)
    erros: list[str] = []
    for nome, campo in modelo.model_fields.items():
        tipo, argumentos, dominio = _tipo_ddl(catalogo, tabela.coluna(nome))
        if tipo not in {"varchar", "char"} or dominio is not None:
            continue
        tamanho = argumentos[0]
        base, _, restricoes = _analisar(campo)
        local = f"{modelo.TABELA}.{nome} ({tipo.upper()}({tamanho}))"
        if isinstance(base, type) and issubclass(base, Enum):
            maiores = max(len(str(m.value)) for m in base)
            if maiores > tamanho:
                erros.append(f"{local}: valor do enum com {maiores} caracteres")
            continue
        if restricoes.get("max_length") != tamanho:
            erros.append(f"{local}: max_length={restricoes.get('max_length')}")
        if tipo == "char" and restricoes.get("min_length") != tamanho:
            erros.append(f"{local}: CHAR exige min_length={tamanho}")
    assert not erros, "\n".join(erros)


def test_ha_varchar_e_char_nos_modelos() -> None:
    """Protege o teste acima de passar vazio: cobre ao menos um CHAR(1) e vários VARCHAR."""
    assert FLiquidacao.model_fields["ind_b3"].metadata
    assert any("max_length" in _analisar(c)[2] for m in _TODOS for c in m.model_fields.values())


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_tipo_base_e_limites_dos_campos_seguem_o_ddl(catalogo: Catalogo, modelo: _Modelo) -> None:
    tabela = _tabela(catalogo, modelo)
    erros: list[str] = []
    for nome, campo in modelo.model_fields.items():
        coluna = tabela.coluna(nome)
        base, _, restricoes = _analisar(campo)
        if base is ChaveNatural:
            continue  # coberto por test_sk_*
        tipo, argumentos, dominio = _tipo_ddl(catalogo, coluna)
        local = f"{modelo.TABELA}.{nome} ({coluna.tipo})"
        if tipo in _LIMITES_INTEIROS:
            minimo, maximo = _LIMITES_INTEIROS[tipo]
            if base is not int:
                erros.append(f"{local}: tipo {base!r}, esperado int")
            elif not (restricoes.get("ge", minimo - 1) >= minimo and "ge" in restricoes):
                erros.append(f"{local}: falta ge >= {minimo}")
            elif not ("le" in restricoes and restricoes["le"] <= maximo):
                erros.append(f"{local}: falta le <= {maximo}")
        elif tipo == "numeric":
            if base is not Decimal:
                erros.append(f"{local}: tipo {base!r}, esperado Decimal")
            if (restricoes.get("max_digits"), restricoes.get("decimal_places")) != argumentos:
                erros.append(f"{local}: precisão {restricoes} diferente de NUMERIC{argumentos}")
        elif tipo in {"varchar", "char"} and dominio is not None:
            esperado = catalogo.dominio(dominio).padroes_regex[0].padrao
            if base is not str or restricoes.get("pattern") != esperado:
                erros.append(f"{local}: padrão {restricoes.get('pattern')!r} != {esperado!r}")
        elif tipo in {"varchar", "char"}:
            if not (base is str or (isinstance(base, type) and issubclass(base, Enum))):
                erros.append(f"{local}: tipo {base!r}, esperado str")
        elif tipo == "text":
            if base is not str:
                erros.append(f"{local}: tipo {base!r}, esperado str")
        elif tipo == "date":
            if base is not date:
                erros.append(f"{local}: tipo {base!r}, esperado date")
        elif tipo == "timestamptz":
            if base is not AwareDatetime:
                erros.append(f"{local}: tipo {base!r}, esperado AwareDatetime")
        elif tipo == "boolean":
            if base is not bool:
                erros.append(f"{local}: tipo {base!r}, esperado bool")
        elif tipo == "jsonb":
            if base is not ValorJson:
                erros.append(f"{local}: tipo {base!r}, esperado ValorJson")
        else:
            erros.append(f"{local}: tipo DDL sem regra no teste")
    assert not erros, "\n".join(erros)


# ---------------------------------------------------------------------------
# Chaves sk_*
# ---------------------------------------------------------------------------


def _dimensao_referenciada(catalogo: Catalogo, tabela: Tabela, coluna: str) -> str | None:
    """Tabela de dimensão (com membro -1) para a qual ``coluna`` tem uma FK de uma só coluna."""
    for fk in tabela.chaves_estrangeiras:
        if (
            fk.colunas != (coluna,)
            or fk.tabela_referenciada not in catalogo.dimensoes_nao_informado
        ):
            continue
        assert fk.colunas_referenciadas == catalogo.tabela(fk.tabela_referenciada).chave_primaria
        return fk.tabela_referenciada
    return None


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_sk_de_dimensao_usa_chave_natural_e_tem_fk_para_dimensao_com_membro_menos_um(
    catalogo: Catalogo, modelo: _Modelo
) -> None:
    tabela = _tabela(catalogo, modelo)
    sk = {nome for nome in modelo.model_fields if nome.startswith("sk_")}
    com_chave_natural = {
        n for n, c in modelo.model_fields.items() if _analisar(c)[0] is ChaveNatural
    }
    com_fk_para_dimensao = {
        n for n in modelo.model_fields if _dimensao_referenciada(catalogo, tabela, n) is not None
    }
    assert sk, "toda tabela de fato ou ponte referencia ao menos uma dimensão"
    assert sk == com_chave_natural == com_fk_para_dimensao
    dimensoes = {espec.tabela for espec in DIMENSOES.values()}
    for nome in sk:
        assert _dimensao_referenciada(catalogo, tabela, nome) in dimensoes
        base, _, _ = _analisar(modelo.model_fields[nome])
        assert base is ChaveNatural


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_chaves_do_grao_sao_obrigatorias_e_as_demais_sk_aceitam_none(modelo: _Modelo) -> None:
    obrigatorias = _CHAVES_DO_GRAO.get(modelo, frozenset())
    for nome, campo in modelo.model_fields.items():
        if not nome.startswith("sk_"):
            continue
        _, aceita_none, _ = _analisar(campo)
        if nome in obrigatorias:
            assert campo.is_required(), f"{modelo.TABELA}.{nome} deve ser obrigatória"
            assert not aceita_none, f"{modelo.TABELA}.{nome} não aceita None"
        else:
            assert aceita_none, f"{modelo.TABELA}.{nome} deve aceitar None"
            assert not campo.is_required()
            assert campo.default is None


def test_chaves_do_grao_listadas_existem_nos_modelos() -> None:
    for modelo, chaves in _CHAVES_DO_GRAO.items():
        assert chaves <= set(modelo.model_fields)
    assert set(_CHAVES_DO_GRAO) <= set(_TODOS)


@pytest.mark.parametrize(
    ("modelo", "campo"),
    [(m, c) for m, chaves in _CHAVES_DO_GRAO.items() for c in sorted(chaves)],
    ids=_id,
)
def test_chave_do_grao_rejeita_none_ausencia_e_int(modelo: _Modelo, campo: str) -> None:
    minimo = _MINIMOS[modelo]
    modelo(**minimo)
    for invalido in (None, 5):
        with pytest.raises(ValidationError):
            modelo(**{**minimo, campo: invalido})
    sem_campo = {n: v for n, v in minimo.items() if n != campo}
    with pytest.raises(ValidationError):
        modelo(**sem_campo)


def test_sk_empenho_de_f_liquidacao_aceita_none_e_preserva_a_origem() -> None:
    minimo = _MINIMOS[FLiquidacao]
    sem_empenho = FLiquidacao(
        **minimo, sk_empenho=None, ano_empenho=2024, cod_empenho_origem=900001
    )
    assert sem_empenho.sk_empenho is None
    assert (sem_empenho.ano_empenho, sem_empenho.cod_empenho_origem) == (2024, 900001)
    assert FLiquidacao(**minimo).sk_empenho is None
    com_empenho = FLiquidacao(**minimo, sk_empenho=_EMPENHO, ano_empenho=2024)
    assert com_empenho.sk_empenho == _EMPENHO
    with pytest.raises(ValidationError):
        FLiquidacao(**minimo, sk_empenho=1234)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Dimensão de cada sk_*
# ---------------------------------------------------------------------------


def _campos_sk(modelo: _Modelo) -> list[str]:
    return [nome for nome in modelo.model_fields if nome.startswith("sk_")]


def _chave_de(dimensao: Dimensao) -> ChaveNatural:
    """Chave qualquer da dimensão: o validador só olha ``dimensao``, não ``valores``."""
    return ChaveNatural(dimensao=dimensao, valores=("x",))


def _dimensao_da_fk(catalogo: Catalogo, tabela: Tabela, coluna: str) -> Dimensao:
    """Dimensão referenciada pelas FKs (simples ou compostas) que incluem ``coluna``."""
    por_tabela = {espec.tabela: dimensao for dimensao, espec in DIMENSOES.items()}
    referenciadas = {
        fk.tabela_referenciada for fk in tabela.chaves_estrangeiras if coluna in fk.colunas
    }
    assert len(referenciadas) == 1, f"{tabela.nome}.{coluna}: FKs para {sorted(referenciadas)}"
    return por_tabela[referenciadas.pop()]


_SK_POR_MODELO = [(m, campo) for m in _TODOS for campo in _campos_sk(m)]


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_mapa_de_dimensao_cobre_exatamente_os_campos_sk_do_modelo(modelo: _Modelo) -> None:
    assert set(modelo.DIMENSAO_DE_SK) == set(_campos_sk(modelo))
    assert all(
        modelo.DIMENSAO_DE_SK[nome] is DIMENSAO_DA_SK[nome] for nome in modelo.DIMENSAO_DE_SK
    )


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_mapa_de_dimensao_e_o_derivado_das_fks_do_ddl(catalogo: Catalogo, modelo: _Modelo) -> None:
    tabela = _tabela(catalogo, modelo)
    derivado = {nome: _dimensao_da_fk(catalogo, tabela, nome) for nome in _campos_sk(modelo)}
    assert dict(modelo.DIMENSAO_DE_SK) == derivado


def test_mapa_central_nao_tem_entrada_sem_uso_nem_nome_de_campo_repetido() -> None:
    usados = {nome for modelo in _TODOS for nome in _campos_sk(modelo)}
    assert set(DIMENSAO_DA_SK) == usados
    assert len(_TODOS) == 18


def test_nomes_divergentes_seguem_a_dimensao_da_fk() -> None:
    assert DIMENSAO_DA_SK["sk_orgao_executor"] is Dimensao.ORGAO
    assert DIMENSAO_DA_SK["sk_orgao"] is Dimensao.ORGAO
    assert DIMENSAO_DA_SK["sk_unidade_executora"] is Dimensao.UNIDADE
    assert DIMENSAO_DA_SK["sk_fonte_recurso_exec"] is Dimensao.FONTE_RECURSO
    assert DIMENSAO_DA_SK["sk_natureza_despesa"] is Dimensao.NATUREZA_DESPESA
    assert DIMENSAO_DA_SK["sk_compromisso"] is Dimensao.COMPROMISSO_PAGAR


@pytest.mark.parametrize(("modelo", "campo"), _SK_POR_MODELO, ids=lambda v: _id(v))
def test_sk_rejeita_chave_de_qualquer_outra_dimensao(modelo: _Modelo, campo: str) -> None:
    esperada = modelo.DIMENSAO_DE_SK[campo]
    minimo = _MINIMOS[modelo]
    for dimensao in Dimensao:
        if dimensao is esperada:
            continue
        with pytest.raises(ValidationError, match=campo):
            modelo(**{**minimo, campo: _chave_de(dimensao)})


@pytest.mark.parametrize(
    ("modelo", "campo", "errada"),
    [
        (FReservaSnapshot, "sk_unidade", Dimensao.ORGAO),
        (FReservaSnapshot, "sk_orgao_executor", Dimensao.UNIDADE),
        (FEmpenhoSnapshotMensal, "sk_fonte_recurso_exec", Dimensao.NATUREZA_DESPESA),
        (FEmpenhoSnapshotMensal, "sk_dotacao", Dimensao.EMPENHO),
        (FLiquidacao, "sk_empenho", Dimensao.COMPROMISSO_PAGAR),
        (FContratoSnapshot, "sk_contrato", Dimensao.DOTACAO),
        (BDotacaoCoordenacao, "sk_dotacao", Dimensao.EMPENHO),
        (BDotacaoPolitica, "sk_politica", Dimensao.COORDENACAO),
        (BContratoCredor, "sk_credor", Dimensao.CONTRATO),
    ],
    ids=lambda v: _id(v),
)
def test_sk_com_dimensao_errada_e_rejeitada_em_fatos_e_pontes(
    modelo: _Modelo, campo: str, errada: Dimensao
) -> None:
    with pytest.raises(ValidationError, match=f"{campo} exige"):
        modelo(**{**_MINIMOS[modelo], campo: _chave_de(errada)})


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_sk_com_a_dimensao_certa_e_aceita_em_todos_os_campos_ao_mesmo_tempo(
    modelo: _Modelo,
) -> None:
    chaves = {nome: _chave_de(dimensao) for nome, dimensao in modelo.DIMENSAO_DE_SK.items()}
    linha = modelo(**{**_MINIMOS[modelo], **chaves})
    assert {nome: getattr(linha, nome) for nome in chaves} == chaves


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_sk_opcional_continua_aceitando_none_explicito(modelo: _Modelo) -> None:
    opcionais = [n for n in _campos_sk(modelo) if n not in _CHAVES_DO_GRAO.get(modelo, frozenset())]
    linha = modelo(**{**_MINIMOS[modelo], **dict.fromkeys(opcionais)})
    assert all(getattr(linha, nome) is None for nome in opcionais)


def test_campo_sk_sem_dimensao_no_mapa_impede_a_definicao_do_modelo() -> None:
    with pytest.raises(TypeError, match="sk_inexistente"):

        class _Invalido(LinhaFato):
            sk_inexistente: ChaveNatural | None = None


# ---------------------------------------------------------------------------
# Comportamento dos modelos
# ---------------------------------------------------------------------------


def test_todo_modelo_tem_um_minimo_valido_com_so_os_campos_obrigatorios() -> None:
    assert set(_MINIMOS) == set(_TODOS)
    for modelo in _TODOS:
        minimo = _MINIMOS[modelo]
        obrigatorios = {n for n, c in modelo.model_fields.items() if c.is_required()}
        assert set(minimo) == obrigatorios, modelo.TABELA
        linha = modelo(**minimo)
        for nome, campo in modelo.model_fields.items():
            if nome not in minimo:
                assert getattr(linha, nome) == campo.default, f"{modelo.TABELA}.{nome}"


@pytest.mark.parametrize("modelo", _TODOS, ids=lambda m: m.TABELA)
def test_extra_forbid_rejeita_campo_extra_de_contexto_e_gerenciado(modelo: _Modelo) -> None:
    minimo = _MINIMOS[modelo]
    for extra in (
        "campo_inexistente",
        *sorted(modelo.COLUNAS_CONTEXTO | modelo.COLUNAS_GERENCIADAS),
    ):
        with pytest.raises(ValidationError):
            modelo(**minimo, **{extra: 1})


def test_strict_rejeita_float_em_todo_campo_numerico(catalogo: Catalogo) -> None:
    verificados = 0
    for modelo in _TODOS:
        tabela = _tabela(catalogo, modelo)
        minimo = _MINIMOS[modelo]
        for nome in modelo.model_fields:
            if _tipo_ddl(catalogo, tabela.coluna(nome))[0] != "numeric":
                continue
            verificados += 1
            assert modelo(**{**minimo, nome: Decimal("0.5")})
            with pytest.raises(ValidationError):
                modelo(**{**minimo, nome: 0.5})
    assert verificados > 0


def test_f_contrato_mensal_exige_o_primeiro_dia_do_mes() -> None:
    minimo = _MINIMOS[FContratoMensal]
    assert FContratoMensal(**{**minimo, "mes_referencia": date(2026, 3, 1)})
    for dia in (date(2026, 3, 2), date(2026, 2, 28)):
        with pytest.raises(ValidationError):
            FContratoMensal(**{**minimo, "mes_referencia": dia})


@pytest.mark.parametrize(
    ("modelo", "campo", "invalido"),
    [
        (FDotacaoSofSnapshot, "mes_referencia", 0),
        (FDotacaoSofSnapshot, "mes_referencia", 13),
        (FDespesaSofSnapshot, "ordinal_registro", 0),
        (FContratoSnapshot, "prazo_meses", -1),
        (FContratoIndiceAnual, "ano_referencia", 1999),
        (FContratoIndiceAnual, "ano_referencia", 2101),
        (FContratoEvento, "tipo_evento", "INVALIDO"),
        (BDotacaoCoordenacao, "percentual_alocacao", Decimal("1.000001")),
        (BDotacaoPolitica, "percentual_alocacao", Decimal("-0.1")),
    ],
    ids=_id,
)
def test_checks_de_uma_coluna_estao_espelhados_nos_campos(
    modelo: _Modelo, campo: str, invalido: object
) -> None:
    minimo = _MINIMOS[modelo]
    with pytest.raises(ValidationError):
        modelo(**{**minimo, campo: invalido})


# ---------------------------------------------------------------------------
# Construtores de chave natural (stubs)
# ---------------------------------------------------------------------------

_ARGUMENTOS_VALIDOS: dict[Dimensao, tuple[tuple[Any, ...], dict[str, Any]]] = {
    Dimensao.EMPRESA: ((2024, "01"), {}),
    Dimensao.ORGAO: ((2024, "01", "08"), {}),
    Dimensao.UNIDADE: ((2024, "01", "08", "10"), {}),
    Dimensao.FUNCAO: ((2024, "10"), {}),
    Dimensao.SUBFUNCAO: ((2024, "301"), {}),
    Dimensao.PROGRAMA: ((2024, "3001"), {}),
    Dimensao.PROJETO_ATIVIDADE: ((2024, "2001"), {}),
    Dimensao.CATEGORIA_DESPESA: ((2024, "3"), {}),
    Dimensao.GRUPO_DESPESA: ((2024, "3", "3"), {}),
    Dimensao.MODALIDADE: ((2024, "3", "3", "90"), {}),
    Dimensao.ELEMENTO: ((2024, "3", "3", "90", "39"), {}),
    Dimensao.SUBELEMENTO: ((2024, "3", "3", "90", "39", "05"), {}),
    Dimensao.ITEM_DESPESA: ((2024, "3", "3", "90", "39", "05", "1"), {}),
    Dimensao.NATUREZA_DESPESA: ((2024, "33903900"), {}),
    Dimensao.FONTE_RECURSO: ((2024, "00.1.500.9001"), {}),
    Dimensao.TIPO_CREDITO_ORCAMENTARIO: ((2024, "1"), {}),
    Dimensao.EMENDA: ((2024, "1234"), {}),
    Dimensao.ADMINISTRACAO: (("1",), {}),
    Dimensao.CONTA_RECEITA: ((2024, "1112"), {}),
    Dimensao.CREDOR: (("12345678000195",), {}),
    Dimensao.COORDENACAO: (("1",), {}),
    Dimensao.POLITICA: (("1",), {}),
    Dimensao.TIPO_CONTRATO: (("1",), {}),
    Dimensao.CATEGORIA_CONTRATO: (("1",), {}),
    Dimensao.ORIGEM_CONTRATO: (("1",), {}),
    Dimensao.DOTACAO: ((2024, "01.08.10.122.4001.2001.33903900.00"), {}),
    Dimensao.RESERVA: ((2024, 77), {}),
    Dimensao.EMPENHO: ((2024, "01", 1234), {}),
    Dimensao.CONTRATO: ((2024, "01", 9), {}),
    Dimensao.COMPROMISSO_PAGAR: ((2024, "01", 1234), {"numero_documento": 567}),
}


def test_construtores_de_chave_cobrem_exatamente_as_30_dimensoes(catalogo: Catalogo) -> None:
    assert len(CONSTRUTORES_CHAVE) == 30
    assert tuple(CONSTRUTORES_CHAVE) == tuple(Dimensao)
    assert {DIMENSOES[d].tabela for d in CONSTRUTORES_CHAVE} == set(
        catalogo.dimensoes_nao_informado
    )
    publicos = {
        funcao
        for nome, funcao in vars(dimensions).items()
        if nome.startswith("chave_") and inspect.isfunction(funcao)
    }
    assert publicos == set(CONSTRUTORES_CHAVE.values())
    for dimensao, construtor in CONSTRUTORES_CHAVE.items():
        assert construtor.__name__ == f"chave_{dimensao.name.lower()}", dimensao
        assert get_type_hints(construtor)["return"] is ChaveNatural, dimensao


def test_construtores_de_chave_sao_somente_leitura() -> None:
    with pytest.raises(TypeError):
        CONSTRUTORES_CHAVE[Dimensao.EMPRESA] = CONSTRUTORES_CHAVE[Dimensao.ORGAO]  # type: ignore[index]


def test_argumentos_de_teste_cobrem_as_30_dimensoes() -> None:
    assert set(_ARGUMENTOS_VALIDOS) == set(Dimensao)


@pytest.mark.parametrize("dimensao", list(Dimensao), ids=lambda d: d.value)
def test_construtor_de_chave_monta_a_chave_da_dimensao_na_ordem_da_chave_natural(
    dimensao: Dimensao,
) -> None:
    """Um valor por coluna de ``chave_natural``; nas colunas ``sk_*``, a chave do pai."""
    construtor = CONSTRUTORES_CHAVE[dimensao]
    argumentos, nomeados = _ARGUMENTOS_VALIDOS[dimensao]
    inspect.signature(construtor).bind(*argumentos, **nomeados)
    chave = construtor(*argumentos, **nomeados)
    assert chave.dimensao is dimensao
    colunas = DIMENSOES[dimensao].chave_natural
    assert len(chave.valores) == len(colunas)
    for coluna, valor in zip(colunas, chave.valores, strict=True):
        if coluna.startswith("sk_"):
            assert isinstance(valor, ChaveNatural), coluna
            assert DIMENSOES[valor.dimensao].coluna_sk == coluna
            assert valor.valores[0] == chave.valores[0], "o pai é do mesmo ano"
        else:
            assert isinstance(valor, (int, str)) and not isinstance(valor, bool), coluna


@pytest.mark.parametrize(
    "dimensao",
    [d for d in Dimensao if isinstance(_ARGUMENTOS_VALIDOS[d][0][0], int)],
    ids=lambda d: d.value,
)
def test_construtor_de_chave_recusa_ano_fora_de_2000_a_2100(dimensao: Dimensao) -> None:
    construtor = CONSTRUTORES_CHAVE[dimensao]
    argumentos, nomeados = _ARGUMENTOS_VALIDOS[dimensao]
    for ano in (1999, 2101, True):
        with pytest.raises(ErroNormalizacao):
            construtor(ano, *argumentos[1:], **nomeados)


@pytest.mark.parametrize(
    ("construtor", "argumentos"),
    [
        (chave_empenho, (2024, "01", 0)),
        (chave_empenho, (2024, "1", 10)),
        (chave_empenho, (2024, "01", "10")),
        (CONSTRUTORES_CHAVE[Dimensao.ORGAO], (2024, "01", "008")),
        (CONSTRUTORES_CHAVE[Dimensao.NATUREZA_DESPESA], (2024, "33.90")),
        (CONSTRUTORES_CHAVE[Dimensao.CREDOR], ("123",)),
        (CONSTRUTORES_CHAVE[Dimensao.DOTACAO], (2024, " 01.08 ")),
        (CONSTRUTORES_CHAVE[Dimensao.COMPROMISSO_PAGAR], (2024, "01", 1234)),
    ],
    ids=[
        "empenho-codigo-zero",
        "empresa-sem-zero",
        "empenho-codigo-texto",
        "orgao-longo",
        "conta-fora-do-padrao",
        "documento-curto",
        "dotacao-com-espacos",
        "compromisso-sem-documento-nem-nlp",
    ],
)
def test_construtor_de_chave_recusa_valores_fora_das_validacoes_comuns(
    construtor: Any, argumentos: tuple[Any, ...]
) -> None:
    with pytest.raises(ErroNormalizacao):
        construtor(*argumentos)


def test_chave_empenho_aninha_a_empresa_do_ano_do_empenho() -> None:
    chave = chave_empenho(2024, "01", 1234)
    assert chave == ChaveNatural(
        dimensao=Dimensao.EMPENHO,
        valores=(2024, ChaveNatural(dimensao=Dimensao.EMPRESA, valores=(2024, "01")), 1234),
    )


def test_chave_fonte_recurso_completa_os_componentes_opcionais_com_texto_vazio() -> None:
    construtor = CONSTRUTORES_CHAVE[Dimensao.FONTE_RECURSO]
    assert construtor(2026, "08").valores == (2026, "08", "", "", "", "", "", "")
    assert construtor(2026, "08", cod_exercicio_fonte="0", cod_destinacao_recurso="1").valores == (
        2026,
        "08",
        "0",
        "",
        "1",
        "",
        "",
        "",
    )


def test_chaves_de_contrato_e_compromisso_seguem_o_formato_proposto() -> None:
    assert CONSTRUTORES_CHAVE[Dimensao.CONTRATO](2024, "01", 123).valores == ("2024|01|123",)
    compromisso = CONSTRUTORES_CHAVE[Dimensao.COMPROMISSO_PAGAR]
    assert compromisso(2024, "01", 1234, numero_documento=567).valores == ("2024|01|1234|567||",)
    assert compromisso(2024, "01", 1234, ano_nlp=2024, nr_nlp=89).valores == (
        "2024|01|1234||2024|89",
    )


def test_assinatura_de_chave_empenho() -> None:
    assinatura = inspect.signature(chave_empenho)
    assert list(assinatura.parameters) == ["ano", "cod_empresa", "cod_empenho"]
    assert all(p.kind is p.POSITIONAL_OR_KEYWORD for p in assinatura.parameters.values())
    assert get_type_hints(chave_empenho) == {
        "ano": int,
        "cod_empresa": str,
        "cod_empenho": int,
        "return": ChaveNatural,
    }
