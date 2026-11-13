"""Oraculo estatico do DDL ``referencias/ddl/dw_smdhc_v5.1.0.sql``.

O modulo le o arquivo SQL como texto e extrai o catalogo esperado (dominios, tabelas, colunas,
constraints com listas ``IN`` e padroes regex, linhas de seed, views publicas, triggers de fatos e
mapeamentos da funcao ``validar_origem_requisicao``). Nao ha conexao com PostgreSQL: o parsing e
puramente textual e respeita comentarios, strings com aspas simples (inclusive ``''``) e blocos
de dolar (``$$ ... $$``), de modo que ``;`` dentro de strings ou de corpos de funcoes nao divide
instrucoes.

Execute ``python -m tests.apoio.ddl_catalogo`` para imprimir as contagens extraidas e
conferi-las com a secao 14 do DDL.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

import pytest

CAMINHO_DDL = Path(__file__).resolve().parents[2] / "referencias" / "ddl" / "dw_smdhc_v5.1.0.sql"
SCHEMA_DW = "dw_smdhc"
SCHEMA_API = "api_smdhc"
FUNCAO_CONTEXTO_FATO = "dw_smdhc.validar_contexto_fato"
FUNCAO_ORIGEM_REQUISICAO = "dw_smdhc.validar_origem_requisicao"

Valor = str | int | bool | Decimal | None

CONTAGENS_ESPERADAS: dict[str, int] = {
    "tabelas": 55,
    "views_api": 22,
    "origens": 3,
    "endpoints": 31,
    "dimensoes_nao_informado": 30,
    "triggers_fato": 13,
}


# ---------------------------------------------------------------------------
# Texto com mascara: strings, comentarios e blocos $$ nao interferem na estrutura
# ---------------------------------------------------------------------------


def _compacto(texto: str) -> str:
    return " ".join(texto.split())


@dataclass(frozen=True, slots=True)
class _Txt:
    """Par (texto sem comentarios, mascara de mesmo tamanho).

    Na mascara, o conteudo de strings e de blocos ``$$`` vira ``x`` e comentarios viram
    espacos. Toda busca estrutural usa a mascara; os valores sao lidos do texto.
    """

    t: str
    m: str

    def __len__(self) -> int:
        return len(self.t)

    def __getitem__(self, fatia: slice) -> Self:
        return type(self)(self.t[fatia], self.m[fatia])

    def strip(self) -> Self:
        esquerda = len(self.m) - len(self.m.lstrip())
        direita = max(len(self.m.rstrip()), esquerda)
        return self[esquerda:direita]


_RE_TAG_DOLAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$")


def _normalizar(sql: str) -> _Txt:
    """Remove comentarios e mascara strings e blocos de dolar, preservando posicoes."""
    limpo = list(sql)
    mascara = list(sql)
    n = len(sql)

    def preencher(destino: list[str], ini: int, fim: int, car: str) -> None:
        for k in range(ini, fim):
            if sql[k] != "\n" or car == "x":
                destino[k] = car

    i = 0
    while i < n:
        c = sql[i]
        if c == "-" and sql.startswith("--", i):
            fim = sql.find("\n", i)
            fim = n if fim < 0 else fim
            preencher(limpo, i, fim, " ")
            preencher(mascara, i, fim, " ")
            i = fim
        elif c == "/" and sql.startswith("/*", i):
            fim = sql.find("*/", i + 2)
            if fim < 0:
                raise ValueError(f"comentario de bloco nao terminado na posicao {i}")
            fim += 2
            preencher(limpo, i, fim, " ")
            preencher(mascara, i, fim, " ")
            i = fim
        elif c == "'":
            j = i + 1
            while True:
                k = sql.find("'", j)
                if k < 0:
                    raise ValueError(f"string nao terminada na posicao {i}")
                if sql.startswith("''", k):
                    j = k + 2
                    continue
                break
            preencher(mascara, i + 1, k, "x")
            i = k + 1
        elif c == "$" and (i == 0 or not (sql[i - 1].isalnum() or sql[i - 1] == "_")):
            tag = _RE_TAG_DOLAR.match(sql, i)
            if tag is None:
                i += 1
                continue
            fim = sql.find(tag.group(0), tag.end())
            if fim < 0:
                raise ValueError(f"bloco de dolar nao terminado na posicao {i}")
            preencher(mascara, tag.end(), fim, "x")
            i = fim + len(tag.group(0))
        else:
            i += 1
    return _Txt("".join(limpo), "".join(mascara))


def _instrucoes(x: _Txt) -> list[_Txt]:
    """Divide o script em instrucoes pelo ``;`` fora de strings e blocos de dolar."""
    saida: list[_Txt] = []
    ini = 0
    for k, car in enumerate(x.m):
        if car == ";":
            saida.append(x[ini:k].strip())
            ini = k + 1
    saida.append(x[ini:].strip())
    return [s for s in saida if len(s) > 0]


def _profundidades(mascara: str) -> list[int]:
    saida: list[int] = []
    prof = 0
    for car in mascara:
        if car == ")":
            prof -= 1
        saida.append(prof)
        if car == "(":
            prof += 1
    return saida


def _topo(x: _Txt, padrao: str, pos: int = 0) -> Iterator[re.Match[str]]:
    """Ocorrencias do padrao (na mascara) em profundidade zero de parenteses."""
    prof = _profundidades(x.m)
    for achado in re.finditer(padrao, x.m, re.IGNORECASE):
        if achado.start() >= pos and prof[achado.start()] == 0:
            yield achado


def _fecha(x: _Txt, abre: int) -> int:
    """Indice do ``)`` que fecha o ``(`` em ``abre``."""
    prof = 0
    for k in range(abre, len(x.m)):
        if x.m[k] == "(":
            prof += 1
        elif x.m[k] == ")":
            prof -= 1
            if prof == 0:
                return k
    raise ValueError(f"parentese nao fechado: {x.t[abre : abre + 60]!r}")


def _dividir(x: _Txt, separador: str = ",") -> list[_Txt]:
    """Divide pelo separador em profundidade zero de parenteses."""
    partes: list[_Txt] = []
    ini = 0
    prof = 0
    for k, car in enumerate(x.m):
        if car == "(":
            prof += 1
        elif car == ")":
            prof -= 1
        elif car == separador and prof == 0:
            partes.append(x[ini:k].strip())
            ini = k + 1
    partes.append(x[ini:].strip())
    return partes


def _interior(x: _Txt, abre: int) -> _Txt:
    return x[abre + 1 : _fecha(x, abre)].strip()


_RE_NUM_INT = re.compile(r"[+-]?\d+")
_RE_NUM_DEC = re.compile(r"[+-]?\d+\.\d+")
_RE_TEXTO = re.compile(
    r"(?:[A-Za-z_]\w*\s+)?('x*')(?:\s*::\s*[\w.]+(?:\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?)?"
)


def _valor_literal(x: _Txt) -> Valor:
    """Converte um literal SQL simples (string, numero, NULL, TRUE/FALSE, com cast)."""
    x = x.strip()
    mascara = x.m
    if mascara.upper() == "NULL":
        return None
    if mascara.upper() in ("TRUE", "FALSE"):
        return mascara.upper() == "TRUE"
    if _RE_NUM_INT.fullmatch(mascara):
        return int(mascara)
    if _RE_NUM_DEC.fullmatch(mascara):
        return Decimal(mascara)
    achado = _RE_TEXTO.fullmatch(mascara)
    if achado is None:
        raise ValueError(f"literal SQL nao suportado: {x.t!r}")
    return x.t[achado.start(1) + 1 : achado.end(1) - 1].replace("''", "'")


def _texto_literal(x: _Txt) -> str:
    valor = _valor_literal(x)
    if not isinstance(valor, str):
        raise ValueError(f"esperado literal de texto, obtido {x.t!r}")
    return valor


# ---------------------------------------------------------------------------
# Modelos publicos (imutaveis)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Coluna:
    nome: str
    tipo: str
    nao_nulo: bool  # NOT NULL explicito ou implicito por PRIMARY KEY
    padrao: str | None  # expressao do DEFAULT, como escrita no DDL
    geracao: Literal["ALWAYS", "BY DEFAULT"] | None  # GENERATED ALWAYS / BY DEFAULT
    identidade: bool  # GENERATED ... AS IDENTITY
    armazenada: bool  # GENERATED ... AS (expr) STORED
    expressao_geracao: str | None
    chave_primaria: bool
    unica: bool  # UNIQUE declarado na propria coluna


@dataclass(frozen=True, slots=True)
class RestricaoUnique:
    tabela: str
    nome: str
    colunas: tuple[str, ...]
    nulls_not_distinct: bool


@dataclass(frozen=True, slots=True)
class ListaIn:
    """Uma ocorrencia de ``<expressao> [NOT] IN (<valores>)`` dentro de um CHECK."""

    expressao: str
    valores: tuple[str | int | bool | Decimal | None, ...]
    negada: bool


@dataclass(frozen=True, slots=True)
class PadraoRegex:
    """Uma ocorrencia de ``<expressao> ~ '<padrao>'`` (ou ``!~``, ``~*``, ``!~*``) num CHECK."""

    expressao: str
    padrao: str  # regex POSIX como escrita no DDL, sem as aspas e com ``''`` desfeito
    negada: bool  # ``!~`` ou ``!~*``
    ignora_caixa: bool  # ``~*`` ou ``!~*``


@dataclass(frozen=True, slots=True)
class RestricaoCheck:
    tabela: str
    nome: str | None
    expressao: str
    listas_in: tuple[ListaIn, ...]
    padroes_regex: tuple[PadraoRegex, ...]


@dataclass(frozen=True, slots=True)
class ChaveEstrangeira:
    """``FOREIGN KEY (colunas) REFERENCES schema.tabela (colunas_referenciadas)``.

    ``tabela_referenciada`` vem sem o schema. Uma FK sem ``CONSTRAINT`` recebe o nome que o
    PostgreSQL daria (``<tabela>_<colunas>_fkey``).
    """

    tabela: str
    nome: str
    colunas: tuple[str, ...]
    tabela_referenciada: str
    colunas_referenciadas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Dominio:
    """``CREATE DOMAIN``: tipo base e CHECKs sobre ``VALUE``."""

    schema: str
    nome: str
    tipo: str  # tipo base, como escrito no DDL
    checks: tuple[str, ...]  # expressoes dos CHECKs
    listas_in: tuple[ListaIn, ...]
    padroes_regex: tuple[PadraoRegex, ...]


@dataclass(frozen=True, slots=True)
class Tabela:
    schema: str
    nome: str
    colunas: tuple[Coluna, ...]
    chave_primaria: tuple[str, ...]
    uniques: tuple[RestricaoUnique, ...]
    checks: tuple[RestricaoCheck, ...]
    chaves_estrangeiras: tuple[ChaveEstrangeira, ...] = ()

    def coluna(self, nome: str) -> Coluna:
        for col in self.colunas:
            if col.nome == nome:
                return col
        raise KeyError(f"{self.nome}.{nome}")

    @property
    def nomes_colunas(self) -> tuple[str, ...]:
        return tuple(c.nome for c in self.colunas)

    def padrao_regex(self, coluna: str) -> str | None:
        """Padrao de ``<coluna> ~ '...'`` exigido pelos CHECKs da tabela (None se nao houver).

        So considera o operador ``~`` aplicado diretamente a coluna; ``!~`` e ``~*`` ficam de
        fora. Falha se a coluna nao existe ou se ha mais de um padrao para ela.
        """
        self.coluna(coluna)
        padroes = {
            p.padrao
            for c in self.checks
            for p in c.padroes_regex
            if p.expressao == coluna and not p.negada and not p.ignora_caixa
        }
        if len(padroes) > 1:
            raise ValueError(f"{self.nome}.{coluna} tem mais de um padrao: {sorted(padroes)}")
        return next(iter(padroes), None)


@dataclass(frozen=True, slots=True)
class LinhaInsert:
    """Linha de um ``INSERT ... VALUES`` como pares (coluna, valor) na ordem declarada."""

    tabela: str
    valores: tuple[tuple[str, Valor], ...]

    def __getitem__(self, coluna: str) -> Valor:
        for nome, valor in self.valores:
            if nome == coluna:
                return valor
        raise KeyError(coluna)

    def como_dict(self) -> dict[str, Valor]:
        return dict(self.valores)


@dataclass(frozen=True, slots=True)
class View:
    schema: str
    nome: str
    colunas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Trigger:
    nome: str
    tabela: str
    funcao: str
    argumentos: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MapeamentoChave:
    """Resultado de ``<variavel> := CASE WHEN endpoint ... THEN '<chave>' ... END``."""

    variavel: str
    pares: tuple[tuple[str, str | None], ...]  # (cod_endpoint, chave)
    padrao: str | None  # ramo ELSE

    def por_endpoint(self) -> dict[str, str | None]:
        return dict(self.pares)

    def chave_para(self, cod_endpoint: str) -> str | None:
        return self.por_endpoint().get(cod_endpoint, self.padrao)


@dataclass(frozen=True, slots=True)
class Catalogo:
    tabelas: tuple[Tabela, ...]
    origens: tuple[LinhaInsert, ...]  # linhas de d_origem_dado
    endpoints: tuple[LinhaInsert, ...]  # linhas de cfg_endpoint
    dimensoes_nao_informado: tuple[str, ...]  # tabelas com membro -1 'Nao Informado'
    views_api: tuple[View, ...]
    triggers: tuple[Trigger, ...] = field(default_factory=tuple)
    chave_ano: MapeamentoChave | None = None  # v_chave_ano
    chave_mes: MapeamentoChave | None = None  # v_chave_mes
    dominios: tuple[Dominio, ...] = field(default_factory=tuple)

    def tabela(self, nome: str) -> Tabela:
        for tab in self.tabelas:
            if tab.nome == nome:
                return tab
        raise KeyError(nome)

    def dominio(self, nome: str) -> Dominio:
        for dom in self.dominios:
            if dom.nome == nome:
                return dom
        raise KeyError(nome)

    def view(self, nome: str) -> View:
        for vw in self.views_api:
            if vw.nome == nome:
                return vw
        raise KeyError(nome)

    @property
    def triggers_fato(self) -> tuple[Trigger, ...]:
        """Triggers que chamam ``validar_contexto_fato`` (um por tabela de fato)."""
        return tuple(t for t in self.triggers if t.funcao == FUNCAO_CONTEXTO_FATO)


# ---------------------------------------------------------------------------
# Tabelas, colunas e constraints
# ---------------------------------------------------------------------------

_RE_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+([\w]+)\.([\w]+)\s*\(", re.IGNORECASE)
_RE_ALTER_TABLE = re.compile(r"ALTER\s+TABLE\s+(?:ONLY\s+)?([\w]+)\.([\w]+)\s+", re.IGNORECASE)
_RE_ITEM_RESTRICAO = re.compile(
    r"(?:CONSTRAINT\s+(\w+)\s+)?(PRIMARY\s+KEY|UNIQUE|CHECK|FOREIGN\s+KEY)\b", re.IGNORECASE
)
_RE_PALAVRA_RESTRICAO = re.compile(
    r"(?:CONSTRAINT|PRIMARY|UNIQUE|CHECK|FOREIGN|LIKE|EXCLUDE)\b", re.IGNORECASE
)
_CLAUSULAS_COLUNA = r"NOT\s+NULL|GENERATED|PRIMARY\s+KEY|UNIQUE|REFERENCES|CHECK|CONSTRAINT|COLLATE"
_RE_INICIO_CLAUSULA = rf"\b(?:{_CLAUSULAS_COLUNA}|NULL|DEFAULT)\b"
_RE_FIM_DEFAULT = rf"\b(?:{_CLAUSULAS_COLUNA})\b"
_RE_GERADA = r"\bGENERATED\s+(ALWAYS|BY\s+DEFAULT)\s+AS\b"
# Lado esquerdo de IN e de ~: coluna, chamada de funcao simples, com cast opcional (VALUE::TEXT).
_LHS = r"(?:[\w.]+\s*\([^()]*\)|[\w.]+)(?:\s*::\s*\w+)?"
_RE_IN = re.compile(rf"(?P<lhs>{_LHS})\s+(?P<neg>NOT\s+)?IN\s*\(", re.IGNORECASE)
# Na mascara, o conteudo da string vira x: o literal do padrao aparece como 'xxx'.
_RE_REGEX = re.compile(rf"(?P<lhs>{_LHS})\s*(?P<op>!?~\*?)(?!~)\s*(?P<lit>'x*')")


def _padroes_regex(check: _Txt) -> tuple[PadraoRegex, ...]:
    padroes: list[PadraoRegex] = []
    for achado in _RE_REGEX.finditer(check.m):
        operador = achado.group("op")
        padroes.append(
            PadraoRegex(
                expressao=_compacto(check.t[achado.start("lhs") : achado.end("lhs")]),
                padrao=_texto_literal(check[achado.start("lit") : achado.end("lit")]),
                negada=operador.startswith("!"),
                ignora_caixa=operador.endswith("*"),
            )
        )
    return tuple(padroes)


def _lista_in(check: _Txt) -> tuple[ListaIn, ...]:
    listas: list[ListaIn] = []
    for achado in _RE_IN.finditer(check.m):
        abre = achado.end() - 1
        itens = _dividir(_interior(check, abre))
        listas.append(
            ListaIn(
                expressao=_compacto(check.t[achado.start("lhs") : achado.end("lhs")]),
                valores=tuple(_valor_literal(item) for item in itens),
                negada=achado.group("neg") is not None,
            )
        )
    return tuple(listas)


def _colunas_entre_parenteses(x: _Txt, pos: int) -> tuple[str, ...]:
    abre = x.m.index("(", pos)
    return tuple(_compacto(c.t) for c in _dividir(_interior(x, abre)))


_RE_REFERENCES = re.compile(r"\bREFERENCES\s+(\w+)\.(\w+)\s*\(", re.IGNORECASE)


@dataclass(slots=True)
class _Restricoes:
    pk: tuple[str, ...] | None = None
    uniques: list[RestricaoUnique] = field(default_factory=list)
    checks: list[RestricaoCheck] = field(default_factory=list)
    fks: list[ChaveEstrangeira] = field(default_factory=list)


def _ler_restricao(tabela: str, item: _Txt, destino: _Restricoes) -> None:
    achado = _RE_ITEM_RESTRICAO.match(item.m)
    if achado is None:
        raise ValueError(f"restricao nao reconhecida em {tabela}: {item.t!r}")
    nome = achado.group(1)
    tipo = _compacto(achado.group(2).upper())
    if tipo == "PRIMARY KEY":
        destino.pk = _colunas_entre_parenteses(item, achado.end())
    elif tipo == "UNIQUE":
        nulls = re.compile(r"\s*NULLS\s+(NOT\s+)?DISTINCT\s*", re.IGNORECASE).match(
            item.m, achado.end()
        )
        pos = nulls.end() if nulls else achado.end()
        colunas = _colunas_entre_parenteses(item, pos)
        destino.uniques.append(
            RestricaoUnique(
                tabela=tabela,
                nome=nome or f"{tabela}_{'_'.join(colunas)}_key",
                colunas=colunas,
                nulls_not_distinct=bool(nulls and nulls.group(1)),
            )
        )
    elif tipo == "CHECK":
        expr = _interior(item, item.m.index("(", achado.end()))
        destino.checks.append(
            RestricaoCheck(
                tabela=tabela,
                nome=nome,
                expressao=_compacto(expr.t),
                listas_in=_lista_in(expr),
                padroes_regex=_padroes_regex(expr),
            )
        )
    elif tipo == "FOREIGN KEY":
        colunas = _colunas_entre_parenteses(item, achado.end())
        referencia = _RE_REFERENCES.search(item.m, achado.end())
        if referencia is None:
            raise ValueError(f"FOREIGN KEY sem REFERENCES em {tabela}: {item.t!r}")
        destino.fks.append(
            ChaveEstrangeira(
                tabela=tabela,
                nome=nome or f"{tabela}_{'_'.join(colunas)}_fkey",
                colunas=colunas,
                tabela_referenciada=referencia.group(2),
                colunas_referenciadas=_colunas_entre_parenteses(item, referencia.end() - 1),
            )
        )


def _ler_coluna(tabela: str, item: _Txt, destino: _Restricoes) -> Coluna:
    nome_m = re.match(r"(\w+)\s+", item.m)
    if nome_m is None:
        raise ValueError(f"coluna invalida em {tabela}: {item.t!r}")
    nome = nome_m.group(1)
    resto = item[nome_m.end() :]

    inicio = next(_topo(resto, _RE_INICIO_CLAUSULA), None)
    tipo = _compacto((resto[: inicio.start()] if inicio else resto).t)
    if not tipo:
        raise ValueError(f"coluna sem tipo em {tabela}.{nome}")

    nao_nulo = next(_topo(resto, r"\bNOT\s+NULL\b"), None) is not None
    pk = next(_topo(resto, r"\bPRIMARY\s+KEY\b"), None) is not None
    unica = next(_topo(resto, r"\bUNIQUE\b"), None) is not None

    gerada = next(_topo(resto, _RE_GERADA), None)
    geracao: Literal["ALWAYS", "BY DEFAULT"] | None = None
    identidade = False
    armazenada = False
    expressao: str | None = None
    if gerada is not None:
        modo = _compacto(gerada.group(1).upper())
        geracao = "ALWAYS" if modo == "ALWAYS" else "BY DEFAULT"
        depois = resto.m[gerada.end() :].lstrip()
        deslocamento = len(resto.m) - len(depois)
        if re.match(r"IDENTITY\b", depois, re.IGNORECASE):
            identidade = True
        elif depois.startswith("("):
            expr = _interior(resto, deslocamento)
            expressao = _compacto(expr.t)
            cauda = resto.m[_fecha(resto, deslocamento) + 1 :]
            armazenada = re.match(r"\s*STORED\b", cauda, re.IGNORECASE) is not None
        else:
            raise ValueError(f"GENERATED nao suportado em {tabela}.{nome}")

    padrao: str | None = None
    for achado in _topo(resto, r"\bDEFAULT\b"):
        if gerada is not None and gerada.start() <= achado.start() < gerada.end():
            continue  # "BY DEFAULT" de GENERATED
        apos_default = resto[achado.end() :]
        fim = next(_topo(apos_default, _RE_FIM_DEFAULT), None)
        padrao = _compacto((apos_default[: fim.start()] if fim else apos_default).t)
        break

    referencia = next(_topo(resto, r"\bREFERENCES\s+(\w+)\.(\w+)\s*\("), None)
    if referencia is not None:
        destino.fks.append(
            ChaveEstrangeira(
                tabela=tabela,
                nome=f"{tabela}_{nome}_fkey",
                colunas=(nome,),
                tabela_referenciada=referencia.group(2),
                colunas_referenciadas=tuple(
                    _compacto(c.t) for c in _dividir(_interior(resto, referencia.end() - 1))
                ),
            )
        )
    if pk:
        destino.pk = (nome,)
    if unica:
        destino.uniques.append(
            RestricaoUnique(
                tabela=tabela,
                nome=f"{tabela}_{nome}_key",
                colunas=(nome,),
                nulls_not_distinct=False,
            )
        )
    return Coluna(
        nome=nome,
        tipo=tipo,
        nao_nulo=nao_nulo or pk,
        padrao=padrao,
        geracao=geracao,
        identidade=identidade,
        armazenada=armazenada,
        expressao_geracao=expressao,
        chave_primaria=pk,
        unica=unica,
    )


_RE_CREATE_DOMAIN = re.compile(r"CREATE\s+DOMAIN\s+(\w+)\.(\w+)\s+(?:AS\s+)?", re.IGNORECASE)
_RE_FIM_TIPO_DOMINIO = r"\b(?:CONSTRAINT|CHECK|NOT\s+NULL|NULL|DEFAULT|COLLATE)\b"


def _ler_dominio(instrucao: _Txt, achado: re.Match[str]) -> Dominio:
    resto = instrucao[achado.end() :]
    fim_tipo = next(_topo(resto, _RE_FIM_TIPO_DOMINIO), None)
    tipo = _compacto((resto[: fim_tipo.start()] if fim_tipo else resto).t)
    if not tipo:
        raise ValueError(f"dominio sem tipo: {achado.group(2)}")
    expressoes = [_interior(resto, check.end() - 1) for check in _topo(resto, r"\bCHECK\s*\(")]
    return Dominio(
        schema=achado.group(1),
        nome=achado.group(2),
        tipo=tipo,
        checks=tuple(_compacto(e.t) for e in expressoes),
        listas_in=tuple(lista for e in expressoes for lista in _lista_in(e)),
        padroes_regex=tuple(padrao for e in expressoes for padrao in _padroes_regex(e)),
    )


def _ler_create_table(
    instrucao: _Txt, achado: re.Match[str]
) -> tuple[str, str, list[Coluna], _Restricoes]:
    schema, tabela = achado.group(1), achado.group(2)
    corpo = _interior(instrucao, achado.end() - 1)
    colunas: list[Coluna] = []
    restricoes = _Restricoes()
    for item in _dividir(corpo):
        if _RE_PALAVRA_RESTRICAO.match(item.m):
            _ler_restricao(tabela, item, restricoes)
        else:
            colunas.append(_ler_coluna(tabela, item, restricoes))
    return schema, tabela, colunas, restricoes


# ---------------------------------------------------------------------------
# INSERTs (seeds e membros desconhecidos)
# ---------------------------------------------------------------------------

_RE_INSERT = re.compile(r"INSERT\s+INTO\s+(\w+)\.(\w+)\s*\(", re.IGNORECASE)


def _ler_insert(instrucao: _Txt, achado: re.Match[str]) -> list[LinhaInsert]:
    tabela = achado.group(2)
    colunas = [_compacto(c.t) for c in _dividir(_interior(instrucao, achado.end() - 1))]
    apos = instrucao.m[_fecha(instrucao, achado.end() - 1) + 1 :]
    valores = re.match(r"\s*VALUES\b", apos, re.IGNORECASE)
    if valores is None:
        return []  # INSERT ... SELECT nao e seed
    inicio = len(instrucao) - len(apos) + valores.end()
    linhas: list[LinhaInsert] = []
    for grupo in _dividir(instrucao[inicio:]):
        if not grupo.m.startswith("("):
            raise ValueError(f"linha VALUES invalida em {tabela}: {grupo.t!r}")
        celulas = _dividir(_interior(grupo, 0))
        if len(celulas) != len(colunas):
            raise ValueError(f"{tabela}: {len(colunas)} colunas e {len(celulas)} valores")
        linhas.append(
            LinhaInsert(
                tabela, tuple((c, _valor_literal(v)) for c, v in zip(colunas, celulas, strict=True))
            )
        )
    return linhas


def _eh_nao_informado(valor: Valor) -> bool:
    return isinstance(valor, str) and re.sub(r"[\s_-]+", "", valor).lower() == "naoinformado"


def _dimensoes_nao_informado(
    linhas: list[LinhaInsert], tabelas: dict[str, Tabela]
) -> tuple[str, ...]:
    """Tabelas cujo seed contem o membro ``-1`` com a descricao 'Nao Informado'."""
    nomes: list[str] = []
    for linha in linhas:
        tabela = tabelas.get(linha.tabela)
        if tabela is None or not tabela.chave_primaria:
            continue
        valores = linha.como_dict()
        if valores.get(tabela.chave_primaria[0]) != -1:
            continue
        if any(_eh_nao_informado(v) for v in valores.values()) and linha.tabela not in nomes:
            nomes.append(linha.tabela)
    return tuple(nomes)


# ---------------------------------------------------------------------------
# Views (colunas exatas, com resolucao de "x.*", CTEs e UNION ALL)
# ---------------------------------------------------------------------------

_RE_CREATE_VIEW = re.compile(r"CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+(\w+)\.(\w+)\b", re.IGNORECASE)
_RE_CTE = re.compile(
    r"\s*(\w+)\s*(?:\(([^)]*)\))?\s*AS\s*(?:NOT\s+MATERIALIZED\s*|MATERIALIZED\s*)?\(",
    re.IGNORECASE,
)
_NAO_ALIAS = (
    "ON|USING|LEFT|RIGHT|INNER|FULL|CROSS|NATURAL|JOIN|WHERE|GROUP|ORDER|HAVING|LIMIT|OFFSET"
    "|UNION|INTERSECT|EXCEPT|WINDOW|LATERAL|OUTER|FETCH|FOR"
)
_RE_RELACAO = re.compile(
    rf"([A-Za-z_][\w.]*)(?:\s+(?:AS\s+)?(?!(?:{_NAO_ALIAS})\b)([A-Za-z_]\w*))?", re.IGNORECASE
)
_RE_ALIAS_SUBCONSULTA = re.compile(r"\s*(?:AS\s+)?([A-Za-z_]\w*)", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class _Fonte:
    alias: str
    relacao: str | None
    subconsulta: _Txt | None


class _ResolvedorColunas:
    def __init__(self, tabelas: dict[str, tuple[str, ...]], views: dict[str, _Txt]) -> None:
        self._tabelas = tabelas
        self._views = views
        self._cache: dict[str, tuple[str, ...]] = {}

    def colunas_view(self, qualificado: str) -> tuple[str, ...]:
        if qualificado not in self._cache:
            self._cache[qualificado] = self.colunas_consulta(self._views[qualificado], {})
        return self._cache[qualificado]

    def colunas_relacao(self, nome: str, ctes: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
        if nome in ctes:
            return ctes[nome]
        if nome in self._tabelas:
            return self._tabelas[nome]
        if nome in self._views:
            return self.colunas_view(nome)
        raise KeyError(f"relacao desconhecida: {nome}")

    def colunas_consulta(self, consulta: _Txt, ctes: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
        consulta = consulta.strip()
        ctes = dict(ctes)
        com = re.match(r"WITH(?:\s+RECURSIVE)?\s+", consulta.m, re.IGNORECASE)
        if com is not None:
            pos = com.end()
            while True:
                cte = _RE_CTE.match(consulta.m, pos)
                if cte is None:
                    raise ValueError(f"CTE invalida: {consulta.t[pos : pos + 60]!r}")
                fecha = _fecha(consulta, cte.end() - 1)
                if cte.group(2) is not None:
                    ctes[cte.group(1)] = tuple(c.strip() for c in cte.group(2).split(","))
                else:
                    corpo = consulta[cte.end() : fecha]
                    ctes[cte.group(1)] = self.colunas_consulta(corpo, ctes)
                pos = fecha + 1
                resto = consulta.m[pos:]
                pos += len(resto) - len(resto.lstrip())
                if consulta.m.startswith(",", pos):
                    pos += 1
                    continue
                break
            consulta = consulta[pos:].strip()
        return self._colunas_select(consulta, ctes)

    def _colunas_select(self, consulta: _Txt, ctes: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
        select = re.match(r"SELECT\s+", consulta.m, re.IGNORECASE)
        if select is None:
            raise ValueError(f"consulta sem SELECT: {consulta.t[:60]!r}")
        pos = select.end()
        distinto = re.compile(r"(?:ALL|DISTINCT)\b\s*", re.IGNORECASE).match(consulta.m, pos)
        if distinto is not None:
            pos = distinto.end()
            em = re.compile(r"ON\s*\(", re.IGNORECASE).match(consulta.m, pos)
            if em is not None:
                pos = _fecha(consulta, em.end() - 1) + 1
        corpo = consulta[pos:]
        uniao = next(_topo(corpo, r"\b(?:UNION|INTERSECT|EXCEPT)\b"), None)
        if uniao is not None:
            corpo = corpo[: uniao.start()]
        de = next(_topo(corpo, r"\bFROM\b"), None)
        lista = corpo[: de.start()] if de else corpo
        origem = corpo[de.start() :] if de else None

        nomes: list[str] = []
        for item in _dividir(lista):
            estrela = re.fullmatch(r"(?:(\w+)\.)?\*", item.m)
            alias = re.search(r"\bAS\s+(\w+)$", item.m, re.IGNORECASE)
            simples = re.fullmatch(r"(?:\w+\.)*(\w+)", item.m)
            if estrela is not None:
                if origem is None:
                    raise ValueError("SELECT * sem FROM")
                nomes.extend(self._expandir(estrela.group(1), origem, ctes))
            elif alias is not None:
                nomes.append(alias.group(1))
            elif simples is not None:
                nomes.append(simples.group(1))
            else:
                raise ValueError(f"expressao sem alias na lista do SELECT: {_compacto(item.t)!r}")
        return tuple(nomes)

    def _fontes(self, origem: _Txt) -> list[_Fonte]:
        fontes: list[_Fonte] = []
        for achado in _topo(origem, r"\b(?:FROM|JOIN)\s+"):
            pos = achado.end()
            if origem.m[pos] == "(":
                fecha = _fecha(origem, pos)
                alias = _RE_ALIAS_SUBCONSULTA.match(origem.m, fecha + 1)
                if alias is None:
                    raise ValueError("subconsulta sem alias no FROM")
                fontes.append(_Fonte(alias.group(1), None, origem[pos + 1 : fecha]))
                continue
            rel = _RE_RELACAO.match(origem.m, pos)
            if rel is None:
                raise ValueError(f"FROM invalido: {origem.t[pos : pos + 60]!r}")
            nome = rel.group(1)
            fontes.append(_Fonte(rel.group(2) or nome.rsplit(".", 1)[-1], nome, None))
        return fontes

    def _expandir(
        self, alias: str | None, origem: _Txt, ctes: dict[str, tuple[str, ...]]
    ) -> tuple[str, ...]:
        colunas: list[str] = []
        achou = False
        for fonte in self._fontes(origem):
            if alias is not None and fonte.alias != alias:
                continue
            achou = True
            if fonte.relacao is not None:
                colunas.extend(self.colunas_relacao(fonte.relacao, ctes))
            elif fonte.subconsulta is not None:
                colunas.extend(self.colunas_consulta(fonte.subconsulta, ctes))
        if not achou:
            raise KeyError(f"alias nao encontrado no FROM: {alias}")
        return tuple(colunas)


# ---------------------------------------------------------------------------
# Triggers e funcao validar_origem_requisicao
# ---------------------------------------------------------------------------

_RE_CREATE_TRIGGER = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:CONSTRAINT\s+)?TRIGGER\s+(\w+)\b", re.IGNORECASE
)
_RE_TRIGGER_TABELA = re.compile(r"\bON\s+([\w.]+)", re.IGNORECASE)
_RE_TRIGGER_FUNCAO = re.compile(
    r"\bEXECUTE\s+(?:FUNCTION|PROCEDURE)\s+([\w.]+)\s*\(", re.IGNORECASE
)
_RE_CREATE_FUNCTION = re.compile(r"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+([\w.]+)\s*\(", re.I)


def _ler_trigger(instrucao: _Txt, achado: re.Match[str]) -> Trigger:
    tabela = _RE_TRIGGER_TABELA.search(instrucao.m, achado.end())
    funcao = _RE_TRIGGER_FUNCAO.search(instrucao.m, achado.end())
    if tabela is None or funcao is None:
        raise ValueError(f"trigger incompleto: {_compacto(instrucao.t)[:80]!r}")
    abre = funcao.end() - 1
    interior = _interior(instrucao, abre)
    argumentos = tuple(_texto_literal(a) for a in _dividir(interior)) if len(interior) > 0 else ()
    return Trigger(
        nome=achado.group(1),
        tabela=tabela.group(1).rsplit(".", 1)[-1],
        funcao=funcao.group(1),
        argumentos=argumentos,
    )


def _corpo_funcao(instrucao: _Txt) -> _Txt:
    """Corpo (entre as tags de dolar) normalizado novamente, com strings mascaradas."""
    abertura = _RE_TAG_DOLAR.search(instrucao.m)
    if abertura is None:
        raise ValueError("funcao sem bloco de dolar")
    tag = abertura.group(0)
    fim = instrucao.t.find(tag, abertura.end())
    if fim < 0:
        raise ValueError("bloco de dolar nao terminado")
    return _normalizar(instrucao.t[abertura.end() : fim])


def _ler_mapeamento(corpo: _Txt, variavel: str) -> MapeamentoChave:
    inicio = re.search(rf"\b{variavel}\s*:=\s*CASE\b", corpo.m, re.IGNORECASE)
    if inicio is None:
        raise ValueError(f"atribuicao CASE de {variavel} nao encontrada")
    nivel = 1
    fim = -1
    for palavra in re.finditer(r"\b(CASE|END)\b", corpo.m[inicio.end() :], re.IGNORECASE):
        nivel += 1 if palavra.group(1).upper() == "CASE" else -1
        if nivel == 0:
            fim = inicio.end() + palavra.start()
            break
    if fim < 0:
        raise ValueError(f"CASE de {variavel} sem END")
    caso = corpo[inicio.end() : fim]

    marcas = list(_topo(caso, r"\b(?:WHEN|ELSE)\b"))
    pares: list[tuple[str, str | None]] = []
    padrao: str | None = None
    for k, marca in enumerate(marcas):
        limite = marcas[k + 1].start() if k + 1 < len(marcas) else len(caso)
        trecho = caso[marca.end() : limite].strip()
        if marca.group(0).upper() == "ELSE":
            padrao = None if trecho.m.upper() == "NULL" else _texto_literal(trecho)
            continue
        ramo = re.fullmatch(r"(.*?)\s+THEN\s+(.*)", trecho.m, re.IGNORECASE | re.DOTALL)
        if ramo is None:
            raise ValueError(f"WHEN sem THEN em {variavel}: {_compacto(trecho.t)!r}")
        condicao = trecho[ramo.start(1) : ramo.end(1)]
        resultado = trecho[ramo.start(2) : ramo.end(2)]
        chave = _valor_literal(resultado)
        if chave is not None and not isinstance(chave, str):
            raise ValueError(f"resultado nao textual em {variavel}: {resultado.t!r}")
        igual = re.fullmatch(r"NEW\.cod_endpoint\s*=\s*('x*')", condicao.m, re.IGNORECASE)
        em = re.fullmatch(r"NEW\.cod_endpoint\s+IN\s*\(.*\)", condicao.m, re.IGNORECASE | re.DOTALL)
        if igual is not None:
            endpoints = [_texto_literal(condicao[igual.start(1) : igual.end(1)])]
        elif em is not None:
            abre = condicao.m.index("(")
            endpoints = [_texto_literal(e) for e in _dividir(_interior(condicao, abre))]
        else:
            raise ValueError(f"condicao nao suportada em {variavel}: {_compacto(condicao.t)!r}")
        pares.extend((endpoint, chave) for endpoint in endpoints)
    return MapeamentoChave(variavel=variavel, pares=tuple(pares), padrao=padrao)


# ---------------------------------------------------------------------------
# Montagem do catalogo
# ---------------------------------------------------------------------------


def analisar_ddl(sql: str) -> Catalogo:
    """Constroi o catalogo a partir do texto do DDL (sem acesso a banco)."""
    script = _normalizar(sql)

    criadas: list[tuple[str, str, list[Coluna], _Restricoes]] = []
    extras: dict[str, _Restricoes] = {}
    inserts: list[LinhaInsert] = []
    triggers: list[Trigger] = []
    views_def: dict[str, _Txt] = {}
    ordem_views: list[tuple[str, str]] = []
    corpo_origem: _Txt | None = None
    dominios: list[Dominio] = []

    for instrucao in _instrucoes(script):
        if (achado := _RE_CREATE_DOMAIN.match(instrucao.m)) is not None:
            dominios.append(_ler_dominio(instrucao, achado))
        elif (achado := _RE_CREATE_TABLE.match(instrucao.m)) is not None:
            criadas.append(_ler_create_table(instrucao, achado))
        elif (achado := _RE_ALTER_TABLE.match(instrucao.m)) is not None:
            destino = extras.setdefault(achado.group(2), _Restricoes())
            for acao in _dividir(instrucao[achado.end() :]):
                adicionar = re.match(r"ADD\s+(?=CONSTRAINT\b)", acao.m, re.IGNORECASE)
                if adicionar is not None:
                    _ler_restricao(achado.group(2), acao[adicionar.end() :], destino)
        elif (achado := _RE_INSERT.match(instrucao.m)) is not None:
            inserts.extend(_ler_insert(instrucao, achado))
        elif (achado := _RE_CREATE_VIEW.match(instrucao.m)) is not None:
            alvo = next(_topo(instrucao, r"\bAS\b", achado.end()), None)
            if alvo is None:
                raise ValueError(f"view sem AS: {achado.group(0)}")
            qualificado = f"{achado.group(1)}.{achado.group(2)}"
            views_def[qualificado] = instrucao[alvo.end() :]
            ordem_views.append((achado.group(1), achado.group(2)))
        elif (achado := _RE_CREATE_TRIGGER.match(instrucao.m)) is not None:
            triggers.append(_ler_trigger(instrucao, achado))
        elif (achado := _RE_CREATE_FUNCTION.match(instrucao.m)) is not None and achado.group(
            1
        ) == FUNCAO_ORIGEM_REQUISICAO:
            corpo_origem = _corpo_funcao(instrucao)

    tabelas: list[Tabela] = []
    for schema, nome, colunas, restricoes in criadas:
        adicionais = extras.get(nome, _Restricoes())
        tabelas.append(
            Tabela(
                schema=schema,
                nome=nome,
                colunas=tuple(colunas),
                chave_primaria=restricoes.pk or (),
                uniques=tuple(restricoes.uniques + adicionais.uniques),
                checks=tuple(restricoes.checks + adicionais.checks),
                chaves_estrangeiras=tuple(restricoes.fks + adicionais.fks),
            )
        )
    tabelas_dw = [t for t in tabelas if t.schema == SCHEMA_DW]
    por_nome = {t.nome: t for t in tabelas_dw}

    resolvedor = _ResolvedorColunas(
        {f"{t.schema}.{t.nome}": t.nomes_colunas for t in tabelas}, views_def
    )
    views_api = tuple(
        View(schema, nome, resolvedor.colunas_view(f"{schema}.{nome}"))
        for schema, nome in ordem_views
        if schema == SCHEMA_API
    )

    if corpo_origem is None:
        raise ValueError(f"funcao {FUNCAO_ORIGEM_REQUISICAO} nao encontrada")

    return Catalogo(
        tabelas=tuple(tabelas_dw),
        origens=tuple(i for i in inserts if i.tabela == "d_origem_dado"),
        endpoints=tuple(i for i in inserts if i.tabela == "cfg_endpoint"),
        dimensoes_nao_informado=_dimensoes_nao_informado(inserts, por_nome),
        views_api=views_api,
        triggers=tuple(triggers),
        chave_ano=_ler_mapeamento(corpo_origem, "v_chave_ano"),
        chave_mes=_ler_mapeamento(corpo_origem, "v_chave_mes"),
        dominios=tuple(dominios),
    )


@lru_cache(maxsize=1)
def ler_ddl(caminho: Path = CAMINHO_DDL) -> str:
    """Le o DDL; sem a pasta ``referencias/`` (ela nao vai para o GitHub), o teste e pulado."""
    if not caminho.is_file():
        pytest.skip("Pasta referencias/ não disponível neste ambiente")
    return caminho.read_text(encoding="utf-8")


def carregar_catalogo(caminho: Path = CAMINHO_DDL) -> Catalogo:
    """Le e analisa o DDL (resultado em cache; o catalogo e imutavel)."""
    return analisar_ddl(ler_ddl(caminho))


def contagens(catalogo: Catalogo) -> dict[str, int]:
    return {
        "tabelas": len(catalogo.tabelas),
        "views_api": len(catalogo.views_api),
        "origens": len(catalogo.origens),
        "endpoints": len(catalogo.endpoints),
        "dimensoes_nao_informado": len(catalogo.dimensoes_nao_informado),
        "triggers_fato": len(catalogo.triggers_fato),
    }


def main() -> int:
    catalogo = carregar_catalogo()
    obtidas = contagens(catalogo)
    divergencias = 0
    for chave, esperado in CONTAGENS_ESPERADAS.items():
        ok = obtidas[chave] == esperado
        divergencias += 0 if ok else 1
        print(f"{'OK ' if ok else 'ERRO'} {chave}: {obtidas[chave]} (esperado {esperado})")
    return 1 if divergencias else 0


if __name__ == "__main__":
    raise SystemExit(main())
