"""``RepositorioDimensoes``: resolve chaves naturais em ``sk``.

Cria os membros que faltam, inclusive os inferidos e os pais aninhados, na mesma transação e
antes do COPY dos fatos.

``RepositorioDimensoes`` é o contrato. ``RepositorioDimensoesPsycopg`` é a implementação sobre a
conexão da transação. A estrutura de cada dimensão (tabela, coluna ``sk``, chave natural,
atributos e se é SCD2) vem de ``smdhc_etl.domain.dimensoes.DIMENSOES``; o SQL é montado com
``smdhc_etl.db.sql.compilar`` sobre ``smdhc_etl.db.schema_dw``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Any, Final, Protocol

import psycopg
from psycopg import Connection
from sqlalchemy import Interval, Table, and_, case, func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from smdhc_etl.db.schema_dw import CONTROLE_CARGA, TABELAS
from smdhc_etl.db.sql import compilar
from smdhc_etl.domain.dimensoes import (
    DIMENSOES,
    ChaveNatural,
    Dimensao,
    EspecDimensao,
    MembroDimensao,
)
from smdhc_etl.domain.tipos import MEMBRO_DESCONHECIDO, ValorJson
from smdhc_etl.errors import ErroCarga, ErroIntegridadeInterna
from smdhc_etl.utils.hashes import hash_registro

__all__ = ["RepositorioDimensoes", "RepositorioDimensoesPsycopg"]

_DIMENSAO_POR_COLUNA_SK: Final[Mapping[str, Dimensao]] = MappingProxyType(
    {
        "sk_empresa": Dimensao.EMPRESA,
        "sk_orgao": Dimensao.ORGAO,
        "sk_orgao_origem": Dimensao.ORGAO,
        "sk_unidade": Dimensao.UNIDADE,
        "sk_unidade_origem": Dimensao.UNIDADE,
        "sk_funcao": Dimensao.FUNCAO,
        "sk_funcao_origem": Dimensao.FUNCAO,
        "sk_subfuncao": Dimensao.SUBFUNCAO,
        "sk_subfuncao_origem": Dimensao.SUBFUNCAO,
        "sk_programa": Dimensao.PROGRAMA,
        "sk_programa_origem": Dimensao.PROGRAMA,
        "sk_projeto_atividade": Dimensao.PROJETO_ATIVIDADE,
        "sk_projeto_atividade_origem": Dimensao.PROJETO_ATIVIDADE,
        "sk_categoria_despesa": Dimensao.CATEGORIA_DESPESA,
        "sk_grupo_despesa": Dimensao.GRUPO_DESPESA,
        "sk_modalidade": Dimensao.MODALIDADE,
        "sk_elemento": Dimensao.ELEMENTO,
        "sk_subelemento": Dimensao.SUBELEMENTO,
        "sk_item_despesa": Dimensao.ITEM_DESPESA,
        "sk_natureza_despesa": Dimensao.NATUREZA_DESPESA,
        "sk_natureza_despesa_origem": Dimensao.NATUREZA_DESPESA,
        "sk_fonte_recurso": Dimensao.FONTE_RECURSO,
        "sk_fonte_recurso_origem": Dimensao.FONTE_RECURSO,
        "sk_tipo_credito_orc": Dimensao.TIPO_CREDITO_ORCAMENTARIO,
        "sk_tipo_credito_orc_origem": Dimensao.TIPO_CREDITO_ORCAMENTARIO,
        "sk_emenda": Dimensao.EMENDA,
        "sk_administracao": Dimensao.ADMINISTRACAO,
        "sk_credor": Dimensao.CREDOR,
        "sk_tipo_contrato": Dimensao.TIPO_CONTRATO,
        "sk_categoria_contrato": Dimensao.CATEGORIA_CONTRATO,
        "sk_origem_contrato": Dimensao.ORIGEM_CONTRATO,
        "sk_empenho": Dimensao.EMPENHO,
    }
)

_COLUNAS_DESCRICAO_OBRIGATORIA: Final[Mapping[Dimensao, tuple[str, str]]] = MappingProxyType(
    {
        Dimensao.ADMINISTRACAO: ("desc_administracao", "cod_administracao"),
        Dimensao.COORDENACAO: ("desc_coordenacao", "cod_coordenacao"),
        Dimensao.POLITICA: ("desc_politica", "cod_politica"),
        Dimensao.TIPO_CONTRATO: ("desc_tipo_contrato", "cod_tipo_contrato"),
        Dimensao.CATEGORIA_CONTRATO: ("desc_categoria_contrato", "cod_categoria_contrato"),
        Dimensao.ORIGEM_CONTRATO: ("desc_origem_contrato", "cod_origem_contrato"),
    }
)


def _colunas_sk_referencia(espec: EspecDimensao) -> tuple[str, ...]:
    """Colunas ``sk_*`` da tabela que não são a PK nem fazem parte de ``chave_natural``."""
    tabela_sa = TABELAS[espec.tabela]
    chaves_nat = set(espec.chave_natural)
    return tuple(
        col.name
        for col in tabela_sa.columns
        if col.name.startswith("sk_") and col.name != espec.coluna_sk and col.name not in chaves_nat
    )


def _extrair_ano_nk(texto: str, rotulo: str) -> int:
    """Extrai o ano inicial de ``nk_contrato`` ou ``nk_compromisso`` (formato ``AAAA|...``)."""
    prefixo = texto.split("|", 1)[0].strip()
    if not prefixo.isdigit():
        raise ErroIntegridadeInterna(f"Não foi possível extrair o ano de {rotulo}: {texto!r}.")
    ano = int(prefixo)
    if not 2000 <= ano <= 2100:
        raise ErroIntegridadeInterna(f"Ano fora da faixa [2000, 2100] em {rotulo}: {ano}.")
    return ano


def _ano_da_chave(chave: ChaveNatural, atributos: Mapping[str, Any] | None = None) -> int | None:
    """Devolve o ano do exercício/documento associado a ``chave``, ou ``None`` se adimensional."""
    espec = DIMENSOES.get(chave.dimensao)
    if espec is None or len(chave.valores) != len(espec.chave_natural):
        raise ErroIntegridadeInterna(f"ChaveNatural inválida para {chave.dimensao!r}.")

    primeira_col = espec.chave_natural[0]
    if primeira_col in {"ano_exercicio", "ano_reserva", "ano_empenho"}:
        val = chave.valores[0]
        if isinstance(val, bool) or not isinstance(val, int):
            raise ErroIntegridadeInterna(
                f"Coluna {primeira_col!r} em {espec.tabela} exige int, recebeu {val!r}."
            )
        return val

    if chave.dimensao is Dimensao.CONTRATO:
        if (
            atributos is not None
            and "ano_contrato" in atributos
            and atributos["ano_contrato"] is not None
        ):
            ano_atrib = atributos["ano_contrato"]
            if isinstance(ano_atrib, bool) or not isinstance(ano_atrib, int):
                raise ErroIntegridadeInterna("d_contrato.ano_contrato exige int.")
            return ano_atrib
        nk = chave.valores[0]
        if not isinstance(nk, str) or not nk:
            raise ErroIntegridadeInterna("d_contrato.nk_contrato exige str não vazia.")
        return _extrair_ano_nk(nk, "nk_contrato")

    if chave.dimensao is Dimensao.COMPROMISSO_PAGAR:
        if (
            atributos is not None
            and "ano_empenho" in atributos
            and atributos["ano_empenho"] is not None
        ):
            ano_atrib = atributos["ano_empenho"]
            if isinstance(ano_atrib, bool) or not isinstance(ano_atrib, int):
                raise ErroIntegridadeInterna("d_compromisso_pagar.ano_empenho exige int.")
            return ano_atrib
        nk = chave.valores[0]
        if not isinstance(nk, str) or not nk:
            raise ErroIntegridadeInterna("d_compromisso_pagar.nk_compromisso exige str não vazia.")
        return _extrair_ano_nk(nk, "nk_compromisso")

    return None


def _validar_chave_e_coletar_pais(
    chave: ChaveNatural,
    pais_coletados: list[ChaveNatural],
) -> None:
    """Valida a estrutura de ``chave`` recursivamente e coleta os pais aninhados."""
    if not isinstance(chave, ChaveNatural):
        raise ErroIntegridadeInterna(f"Esperada ChaveNatural, recebido {type(chave).__name__}.")
    espec = DIMENSOES.get(chave.dimensao)
    if espec is None:
        raise ErroIntegridadeInterna(f"Dimensão desconhecida: {chave.dimensao!r}.")
    if len(chave.valores) != len(espec.chave_natural):
        raise ErroIntegridadeInterna(
            f"ChaveNatural de {espec.tabela} tem {len(chave.valores)} valores, "
            f"mas chave_natural exige {len(espec.chave_natural)} ({espec.chave_natural})."
        )

    ano_filho = _ano_da_chave(chave)
    for col_nome, valor in zip(espec.chave_natural, chave.valores, strict=True):
        if col_nome.startswith("sk_"):
            dim_esperada = _DIMENSAO_POR_COLUNA_SK.get(col_nome)
            if not isinstance(valor, ChaveNatural) or valor.dimensao is not dim_esperada:
                raise ErroIntegridadeInterna(
                    f"Coluna {col_nome!r} na chave de {espec.tabela} exige ChaveNatural de "
                    f"{dim_esperada!r}, mas recebeu {valor!r}."
                )
            _validar_chave_e_coletar_pais(valor, pais_coletados)
            ano_pai = _ano_da_chave(valor)
            if ano_filho is not None and ano_pai is not None and ano_pai != ano_filho:
                raise ErroIntegridadeInterna(
                    f"Violação de validar_ano_referencias na chave de {espec.tabela}: "
                    f"ano do filho ({ano_filho}) != ano do pai {valor.dimensao.value} ({ano_pai})."
                )
            pais_coletados.append(valor)
        else:
            if isinstance(valor, (ChaveNatural, bool)) or not isinstance(valor, (int, str)):
                raise ErroIntegridadeInterna(
                    f"Coluna {col_nome!r} na chave de {espec.tabela} exige int ou str, "
                    f"mas recebeu {valor!r}."
                )


_UM_MICROSSEGUNDO: Final = literal_column("INTERVAL '1 microsecond'", type_=Interval)
"""Menor passo de ``TIMESTAMPTZ``: o fechamento de uma vigência é sempre posterior ao início."""

_RE_INSTANTE_ISO: Final = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?([+-]\d{2}:\d{2}|Z)$"
)


def _canonico(valor: Any) -> ValorJson:
    """Forma estável de um atributo para o ``hash_atributos`` (SCD2).

    O valor novo chega como texto ISO 8601 e o gravado volta do banco como ``date`` ou
    ``datetime``; sem uma forma comum, o mesmo valor teria hashes diferentes e abriria versão sem
    mudança real. ``datetime`` (e texto de instante com deslocamento) vira ISO em UTC, ``date``
    vira ISO, e o resto vira texto, exceto ``None`` e ``int``.
    """
    if valor is None or isinstance(valor, (int, bool)):
        return valor
    if isinstance(valor, datetime):
        return valor.astimezone(UTC).isoformat() if valor.tzinfo else valor.isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor)
    if _RE_INSTANTE_ISO.fullmatch(texto):
        try:
            return datetime.fromisoformat(texto).astimezone(UTC).isoformat()
        except ValueError:
            return texto
    return texto


LIMITE_PARAMETROS_POR_COMANDO: Final = 30_000
"""Teto de parâmetros por comando SQL. O protocolo do PostgreSQL aceita até 65.535 por comando
(``number of parameters must be between 0 and 65535``); lotes grandes, como os 2.513 empenhos de
um CSV do PAINEL, são divididos para ficar bem abaixo disso."""


def _lotes[T](itens: Sequence[T], parametros_por_item: int) -> list[Sequence[T]]:
    """Divide ``itens`` em fatias com no máximo ``LIMITE_PARAMETROS_POR_COMANDO`` parâmetros."""
    tamanho = max(1, LIMITE_PARAMETROS_POR_COMANDO // max(1, parametros_por_item))
    return [itens[i : i + tamanho] for i in range(0, len(itens), tamanho)]


def _chave_ordenacao_db(valores_db: tuple[Any, ...]) -> tuple[tuple[int, Any], ...]:
    """Chave de ordenação determinística que aceita ``None`` (para ``d_fonte_recurso``)."""
    return tuple((0, "") if v is None else (1, v) for v in valores_db)


def _condicao_chaves(
    tabela_sa: Table,
    colunas_chave: tuple[str, ...],
    chaves_db: Sequence[tuple[Any, ...]],
) -> Any:
    """Monta predicado SQL ``WHERE`` para buscar um lote de chaves naturais (incluindo ``NULL``)."""
    clausulas = []
    for tupla in chaves_db:
        termos = []
        for col_nome, valor in zip(colunas_chave, tupla, strict=True):
            col_sa = tabela_sa.c[col_nome]
            if valor is None or col_sa.nullable:
                termos.append(col_sa.is_not_distinct_from(valor))
            else:
                termos.append(col_sa == valor)
        clausulas.append(and_(*termos))
    return or_(*clausulas)


class RepositorioDimensoes(Protocol):
    """Resolve chaves naturais de dimensão em chaves substitutas (``sk``)."""

    def resolver(
        self, membros: Sequence[MembroDimensao], *, id_carga: int
    ) -> Mapping[ChaveNatural, int]:
        """Garante que cada membro e cada pai aninhado existe e devolve o ``sk`` de cada chave."""
        ...


class RepositorioDimensoesPsycopg:
    """Implementação psycopg de ``RepositorioDimensoes``.

    Usa a conexão da transação da unidade de trabalho e nunca chama ``commit``, ``rollback`` nem
    ``close``. O construtor apenas guarda a conexão. O ``repr`` não expõe a conexão.
    """

    def __init__(self, conexao: Connection[Any]) -> None:
        """Guarda a conexão da transação, sem abrir nem usar a conexão.

        Args:
            conexao: conexão do pool de escrita, já dentro da transação da unidade de trabalho.
        """
        self._conexao = conexao

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def resolver(
        self, membros: Sequence[MembroDimensao], *, id_carga: int
    ) -> Mapping[ChaveNatural, int]:
        """Cria os membros que faltam e devolve o ``sk`` de cada chave natural.

        É chamado pelo pipeline **antes** do COPY dos fatos, na mesma transação. Regras
        (Ajuste 2 do plano):

        1. **Criação completa e recursiva.** Todo membro que falta é criado na mesma transação e
           antes do COPY dos fatos, incluindo os pais aninhados. Uma ``ChaveNatural`` aninhada em
           ``valores`` (o pai) é resolvida antes do filho, e os pais dos pais também (por exemplo,
           ``d_unidade`` → ``d_orgao`` → ``d_empresa``). A ordem é topológica: pais antes dos
           filhos, em passes por dimensão, com um ``INSERT ... SELECT`` em lote por dimensão e
           por passe, nunca uma consulta por linha. Um pai que não consta de ``membros`` é criado
           como inferido (regra 3), com a empresa e o ano que a própria chave do filho informa.
        2. **Trigger de ano.** O DDL tem o trigger ``BEFORE INSERT OR UPDATE``
           ``validar_ano_referencias()`` (função ``dw_smdhc.validar_ano_referencias``), ligado por
           ``trg_orgao_validar_ano``, ``trg_unidade_validar_ano``,
           ``trg_grupo_despesa_validar_ano``, ``trg_modalidade_validar_ano``,
           ``trg_elemento_validar_ano``, ``trg_subelemento_validar_ano``,
           ``trg_item_despesa_validar_ano``, ``trg_natureza_despesa_validar_ano``,
           ``trg_dotacao_validar_ano``, ``trg_empenho_validar_ano``,
           ``trg_contrato_validar_ano`` e ``trg_compromisso_validar_ano`` (e, nos fatos,
           ``trg_fres_``, ``trg_fso_``, ``trg_fdc_``, ``trg_fem_``, ``trg_fep_``, ``trg_fmr_`` e
           ``trg_bcd_validar_ano``). Ele exige que cada ``sk_*`` de pai pertença ao **mesmo ano**
           do filho (ou seja ``-1``). Por isso o pai é sempre o do ano da chave do filho, nunca o
           do ano da carga: um empenho de 2024 carregado em 2026 usa ``d_empresa`` de 2024
           (``trg_empenho_validar_ano`` compara ``d_empenho.sk_empresa`` com
           ``d_empenho.ano_empenho``), e essa empresa é criada como inferida se faltar. O
           repositório não contorna nem desliga o trigger: um membro que o violaria é erro de
           programação (``ErroIntegridadeInterna``).
        3. **Inferido e real.** Um membro com ``inferido=True`` grava só a chave natural (mais as
           colunas obrigatórias do DDL e a auditoria) e **nunca** sobrescreve um atributo já
           gravado: se a linha existe, nada muda nela. O membro real (``inferido=False``) da mesma
           chave natural completa **a mesma linha** do inferido (``ON CONFLICT ... DO UPDATE``
           nas colunas de ``colunas_atributo``), sem criar outra linha, mantendo o ``sk``. Um
           membro real já gravado é atualizado quando os atributos mudam; atributo ``None`` no
           membro real não apaga o valor gravado (``COALESCE``), porque várias fontes completam a
           mesma linha com partes diferentes dos atributos. **SCD2**
           (``d_credor`` e ``d_dotacao``): a chave natural identifica a entidade, e o membro
           resolve para a versão corrente (``versao_ativa``). Se o ``hash_atributos`` do membro
           real difere do da versão corrente, o repositório fecha a versão (``versao_ativa =
           FALSE``, ``valido_ate`` e ``id_carga_fim``) e abre outra (``versao + 1``,
           ``valido_de``, ``id_carga_inicio``); se for igual, nada muda. Um inferido SCD2 só cria
           a versão 1 quando não há versão. ``id_carga`` alimenta as colunas de auditoria de
           carga que a tabela tiver (``id_carga_primeira``, ``id_carga_ultima``,
           ``id_carga_inicio`` e ``id_carga_fim``) e ``cod_origem_principal`` de ``d_dotacao`` e
           ``d_contrato``.
        4. **Um ``sk`` para cada chave.** O mapeamento devolvido tem uma entrada para cada
           ``ChaveNatural`` de ``membros`` e também para cada pai criado ou encontrado no
           caminho, de modo que o chamador resolva qualquer chave que aparecer numa linha de fato.
           O ``sk`` é o da linha existente ou o da recém-criada (``INSERT ... RETURNING``), nunca
           ``-1``.
        5. **Chave sem membro é erro de programação.** Se um atributo ``ChaveNatural`` de um
           membro (uma referência a outra dimensão) ou uma chave pedida depois por uma linha de
           fato não corresponde a nenhum membro declarado nem a um pai derivável, o repositório
           levanta ``ErroIntegridadeInterna``. Nunca grava ``NULL`` nem ``-1`` em silêncio. O
           ``-1`` só vale para um valor ausente na fonte (``None`` no transformador), decidido
           por ``valor_sk_ausente`` no repositório de fatos.
        6. **Idempotência e concorrência.** A resolução é idempotente: repetir a chamada com os
           mesmos membros não cria linhas nem altera atributos. A garantia vem de
           ``INSERT ... ON CONFLICT`` na chave natural ``uq_*`` do DDL, isto é, as colunas de
           ``DIMENSOES[dimensao].chave_natural`` (por exemplo ``uq_empenho_natural`` em
           ``d_empenho`` e ``uq_credor_ativo``/``uq_dotacao_ativa`` nas SCD2). Duas cargas
           simultâneas que criam o mesmo membro não geram duplicata nem erro: o conflito
           resolve para a linha vencedora, e o repositório lê o ``sk`` dela. Para evitar
           impasse, os lotes são ordenados pela chave natural antes de gravar. Onde o DDL tem
           ``nk_*`` além do UNIQUE sobre os valores (``d_reserva`` e ``d_empenho``), o repositório
           monta ``nk_*`` a partir dos valores da chave, para que o inferido e o real caiam na
           mesma linha.

        Os membros ``-1`` (``Nao Informado``) já existem por seed do DDL e não passam por aqui.

        Args:
            membros: membros declarados pelos transformadores (reais e inferidos). Podem ter
                chaves repetidas; o membro real prevalece sobre o inferido da mesma chave.
            id_carga: carga que cria ou altera os membros, para a auditoria.

        Returns:
            Mapeamento ``ChaveNatural -> sk`` com uma entrada para cada chave pedida e para cada
            pai criado.

        Raises:
            ErroIntegridadeInterna: se uma referência não tem membro declarado, se o membro
                viola as regras da dimensão (atributo desconhecido, pai de outro ano) ou se a
                dimensão não existe em ``DIMENSOES``.
            ErroCarga: se o banco recusa a gravação.
        """
        if isinstance(id_carga, bool) or not isinstance(id_carga, int) or id_carga <= 0:
            raise ErroIntegridadeInterna(
                f"id_carga deve ser um inteiro positivo (recebido: {id_carga!r})."
            )
        if not membros:
            return {}

        por_chave: dict[ChaveNatural, MembroDimensao] = {}
        pais_coletados: list[ChaveNatural] = []

        for membro in membros:
            if not isinstance(membro, MembroDimensao):
                raise ErroIntegridadeInterna(
                    "Cada item de membros deve ser MembroDimensao, "
                    f"recebeu {type(membro).__name__}."
                )
            _validar_chave_e_coletar_pais(membro.chave, pais_coletados)
            existente = por_chave.get(membro.chave)
            if existente is None:
                por_chave[membro.chave] = MembroDimensao(
                    chave=membro.chave,
                    atributos=dict(membro.atributos),
                    inferido=membro.inferido,
                )
            elif existente.inferido and not membro.inferido:
                por_chave[membro.chave] = MembroDimensao(
                    chave=membro.chave,
                    atributos={**existente.atributos, **membro.atributos},
                    inferido=False,
                )
            elif not existente.inferido and membro.inferido:
                pass
            else:
                por_chave[membro.chave] = MembroDimensao(
                    chave=membro.chave,
                    atributos={**existente.atributos, **membro.atributos},
                    inferido=existente.inferido,
                )

        for chave_pai in pais_coletados:
            if chave_pai not in por_chave:
                por_chave[chave_pai] = MembroDimensao(
                    chave=chave_pai,
                    atributos={},
                    inferido=True,
                )

        chaves_conhecidas = set(por_chave)

        for membro in list(por_chave.values()):
            espec = DIMENSOES[membro.chave.dimensao]
            atrib_permitidos = set(espec.colunas_atributo)
            sk_refs_permitidas = set(_colunas_sk_referencia(espec))
            ano_membro = _ano_da_chave(membro.chave, membro.atributos)

            for nome_col, val_atrib in membro.atributos.items():
                if nome_col in atrib_permitidos:
                    if isinstance(val_atrib, ChaveNatural):
                        raise ErroIntegridadeInterna(
                            f"Atributo descritivo {nome_col!r} em {espec.tabela} não aceita "
                            f"ChaveNatural."
                        )
                    if isinstance(val_atrib, float):
                        raise ErroIntegridadeInterna(
                            f"Atributo {nome_col!r} em {espec.tabela} recebeu float nativo."
                        )
                elif nome_col in sk_refs_permitidas:
                    if val_atrib is None:
                        continue
                    dim_esperada = _DIMENSAO_POR_COLUNA_SK[nome_col]
                    if (
                        not isinstance(val_atrib, ChaveNatural)
                        or val_atrib.dimensao is not dim_esperada
                    ):
                        raise ErroIntegridadeInterna(
                            f"Referência {nome_col!r} em {espec.tabela} exige ChaveNatural de "
                            f"{dim_esperada.value} ou None, recebeu {val_atrib!r}."
                        )
                    if val_atrib not in chaves_conhecidas:
                        raise ErroIntegridadeInterna(
                            f"Referência {nome_col!r} em {espec.tabela} aponta para "
                            f"{val_atrib!r}, que não consta dos membros declarados nem dos pais "
                            f"deriváveis."
                        )
                    ano_ref = _ano_da_chave(val_atrib, por_chave[val_atrib].atributos)
                    if ano_membro is not None and ano_ref is not None and ano_ref != ano_membro:
                        raise ErroIntegridadeInterna(
                            f"Violação de validar_ano_referencias em {espec.tabela}.{nome_col}: "
                            f"ano do membro ({ano_membro}) != ano da referência ({ano_ref})."
                        )
                else:
                    raise ErroIntegridadeInterna(
                        f"Atributo desconhecido {nome_col!r} para a dimensão {espec.tabela}."
                    )

        resolvidos: dict[ChaveNatural, int] = {}
        try:
            with self._conexao.cursor() as cur:
                for dimensao in Dimensao:
                    lote_dim = [m for m in por_chave.values() if m.chave.dimensao is dimensao]
                    if not lote_dim:
                        continue
                    espec = DIMENSOES[dimensao]
                    if espec.scd2:
                        self._resolver_dimensao_scd2(
                            cur,
                            dimensao=dimensao,
                            espec=espec,
                            lote=lote_dim,
                            id_carga=id_carga,
                            resolvidos=resolvidos,
                        )
                    else:
                        self._resolver_dimensao_simples(
                            cur,
                            dimensao=dimensao,
                            espec=espec,
                            lote=lote_dim,
                            id_carga=id_carga,
                            resolvidos=resolvidos,
                        )
        except psycopg.Error as exc:
            raise ErroCarga(
                f"Falha ao resolver dimensões no banco ({type(exc).__name__})."
            ) from exc

        for chave, sk in resolvidos.items():
            if sk == MEMBRO_DESCONHECIDO or sk <= 0:
                raise ErroIntegridadeInterna(f"Chave {chave!r} resolveu para sk inválido ({sk}).")
        return resolvidos

    def _montar_valores_chave_db(
        self,
        chave: ChaveNatural,
        espec: EspecDimensao,
        resolvidos: Mapping[ChaveNatural, int],
    ) -> tuple[Any, ...]:
        """Converte ``chave.valores`` na tupla de valores das colunas de ``espec.chave_natural``."""
        valores_db: list[Any] = []
        for idx, (col_nome, valor) in enumerate(
            zip(espec.chave_natural, chave.valores, strict=True)
        ):
            if col_nome.startswith("sk_"):
                if not isinstance(valor, ChaveNatural):
                    raise ErroIntegridadeInterna(
                        f"Esperava ChaveNatural em {col_nome!r}, recebeu {valor!r}."
                    )
                sk_pai = resolvidos.get(valor)
                if sk_pai is None:
                    raise ErroIntegridadeInterna(
                        f"Pai {valor!r} ainda não resolvido ao montar {espec.tabela}."
                    )
                valores_db.append(sk_pai)
            elif chave.dimensao is Dimensao.FONTE_RECURSO and idx >= 2 and valor == "":
                valores_db.append(None)
            else:
                valores_db.append(valor)
        return tuple(valores_db)

    def _montar_linha_base(
        self,
        membro: MembroDimensao,
        espec: EspecDimensao,
        valores_chave_db: tuple[Any, ...],
        id_carga: int,
        resolvidos: Mapping[ChaveNatural, int],
        *,
        padrao_origem: str = "SOF_API",
    ) -> dict[str, Any]:
        """Monta o dicionário de colunas (chave natural + atributos + FKs + nk_* + origem)."""
        tabela_sa = TABELAS[espec.tabela]
        linha: dict[str, Any] = dict(zip(espec.chave_natural, valores_chave_db, strict=True))

        if membro.chave.dimensao is Dimensao.RESERVA:
            ano_res, cod_res = membro.chave.valores
            linha["nk_reserva"] = f"{ano_res}|{cod_res}"
        elif membro.chave.dimensao is Dimensao.EMPENHO:
            ano_emp, chave_emp, cod_emp = membro.chave.valores
            if not isinstance(chave_emp, ChaveNatural):
                raise ErroIntegridadeInterna(
                    f"Esperava ChaveNatural de EMPRESA em EMPENHO, recebeu {chave_emp!r}."
                )
            cod_empresa = chave_emp.valores[1]
            linha["nk_empenho"] = f"{ano_emp}|{cod_empresa}|{cod_emp}"

        for col_atrib in espec.colunas_atributo:
            linha[col_atrib] = None if membro.inferido else membro.atributos.get(col_atrib, None)

        if membro.chave.dimensao in _COLUNAS_DESCRICAO_OBRIGATORIA:
            col_desc, col_cod = _COLUNAS_DESCRICAO_OBRIGATORIA[membro.chave.dimensao]
            if linha.get(col_desc) is None:
                linha[col_desc] = linha[col_cod]

        if "ativo" in espec.colunas_atributo and linha.get("ativo") is None:
            linha["ativo"] = True

        if membro.chave.dimensao is Dimensao.CONTRATO and linha.get("ano_contrato") is None:
            linha["ano_contrato"] = _ano_da_chave(membro.chave, membro.atributos)
        if membro.chave.dimensao is Dimensao.COMPROMISSO_PAGAR and linha.get("ano_empenho") is None:
            linha["ano_empenho"] = _ano_da_chave(membro.chave, membro.atributos)

        for col_sk in _colunas_sk_referencia(espec):
            ref = None if membro.inferido else membro.atributos.get(col_sk)
            if isinstance(ref, ChaveNatural):
                sk_ref = resolvidos.get(ref)
                if sk_ref is None:
                    raise ErroIntegridadeInterna(
                        f"Referência {ref!r} não resolvida para {espec.tabela}.{col_sk}."
                    )
                linha[col_sk] = sk_ref
            else:
                linha[col_sk] = None if tabela_sa.columns[col_sk].nullable else MEMBRO_DESCONHECIDO

        if "cod_origem_principal" in tabela_sa.columns:
            linha["cod_origem_principal"] = func.coalesce(
                select(CONTROLE_CARGA.c.cod_origem_dado)
                .where(CONTROLE_CARGA.c.id_carga == id_carga)
                .scalar_subquery(),
                padrao_origem,
            )

        return linha

    def _resolver_dimensao_simples(
        self,
        cur: psycopg.Cursor[Any],
        *,
        dimensao: Dimensao,
        espec: EspecDimensao,
        lote: Sequence[MembroDimensao],
        id_carga: int,
        resolvidos: dict[ChaveNatural, int],
    ) -> None:
        """Resolve em lote uma dimensão não-SCD2 (``inferido=True`` e ``inferido=False``)."""
        tabela_sa = TABELAS[espec.tabela]
        itens_ordenados: list[tuple[tuple[Any, ...], MembroDimensao]] = []
        mapa_chave_por_db: dict[tuple[Any, ...], ChaveNatural] = {}

        for membro in lote:
            valores_db = self._montar_valores_chave_db(membro.chave, espec, resolvidos)
            itens_ordenados.append((valores_db, membro))
            mapa_chave_por_db[valores_db] = membro.chave

        itens_ordenados.sort(key=lambda par: _chave_ordenacao_db(par[0]))

        inferidos = [(v_db, m) for v_db, m in itens_ordenados if m.inferido]
        reais = [(v_db, m) for v_db, m in itens_ordenados if not m.inferido]
        colunas_ret = (
            tabela_sa.c[espec.coluna_sk],
            *(tabela_sa.c[c] for c in espec.chave_natural),
        )

        if inferidos:
            linhas_inf: list[dict[str, Any]] = []
            for v_db, m in inferidos:
                linha = self._montar_linha_base(m, espec, v_db, id_carga, resolvidos)
                if "id_carga_primeira" in tabela_sa.columns:
                    linha["id_carga_primeira"] = id_carga
                if "id_carga_ultima" in tabela_sa.columns:
                    linha["id_carga_ultima"] = id_carga
                linhas_inf.append(linha)

            for parte_inf in _lotes(linhas_inf, len(linhas_inf[0])):
                ins_inf = pg_insert(tabela_sa).values(list(parte_inf))
                if dimensao is Dimensao.FONTE_RECURSO:
                    stmt_inf = ins_inf.on_conflict_do_nothing(
                        constraint="uq_fonte_recurso"
                    ).returning(*colunas_ret)
                else:
                    stmt_inf = ins_inf.on_conflict_do_nothing(
                        index_elements=list(espec.chave_natural)
                    ).returning(*colunas_ret)

                sql_txt, params = compilar(stmt_inf)
                cur.execute(sql_txt, params)
                for row in cur.fetchall():
                    sk_lido = int(row[0])
                    chave_db_lida = tuple(row[1:])
                    chave_nat = mapa_chave_por_db.get(chave_db_lida)
                    if chave_nat is not None:
                        resolvidos[chave_nat] = sk_lido

            faltantes_db = [v_db for v_db, m in inferidos if m.chave not in resolvidos]
            for parte_sel in _lotes(faltantes_db, len(espec.chave_natural)):
                stmt_sel = select(*colunas_ret).where(
                    _condicao_chaves(tabela_sa, espec.chave_natural, parte_sel)
                )
                sql_sel, params_sel = compilar(stmt_sel)
                cur.execute(sql_sel, params_sel)
                for row in cur.fetchall():
                    sk_lido = int(row[0])
                    chave_db_lida = tuple(row[1:])
                    chave_nat = mapa_chave_por_db.get(chave_db_lida)
                    if chave_nat is not None:
                        resolvidos[chave_nat] = sk_lido

        if reais:
            linhas_reais: list[dict[str, Any]] = []
            for v_db, m in reais:
                linha = self._montar_linha_base(m, espec, v_db, id_carga, resolvidos)
                if "id_carga_primeira" in tabela_sa.columns:
                    linha["id_carga_primeira"] = id_carga
                if "id_carga_ultima" in tabela_sa.columns:
                    linha["id_carga_ultima"] = id_carga
                linhas_reais.append(linha)

            for parte_real in _lotes(linhas_reais, len(linhas_reais[0])):
                self._inserir_reais(
                    cur,
                    dimensao,
                    espec,
                    list(parte_real),
                    colunas_ret,
                    mapa_chave_por_db,
                    resolvidos,
                )

        for _, m in itens_ordenados:
            if m.chave not in resolvidos:
                raise ErroCarga(
                    f"Não foi possível obter o {espec.coluna_sk} para {m.chave!r} em "
                    f"dw_smdhc.{espec.tabela}."
                )

    def _inserir_reais(
        self,
        cur: psycopg.Cursor[Any],
        dimensao: Dimensao,
        espec: EspecDimensao,
        linhas_reais: list[dict[str, Any]],
        colunas_ret: tuple[Any, ...],
        mapa_chave_por_db: Mapping[tuple[Any, ...], ChaveNatural],
        resolvidos: dict[ChaveNatural, int],
    ) -> None:
        """``INSERT ... ON CONFLICT DO UPDATE`` de um lote de membros reais (ver ``resolver``)."""
        tabela_sa = TABELAS[espec.tabela]
        ins_real = pg_insert(tabela_sa).values(linhas_reais)
        # Várias fontes completam a mesma linha (por exemplo, PAINEL_EMPENHOS e /empenhos em
        # d_empenho), cada uma com parte dos atributos: o valor ausente (NULL) na fonte atual
        # não apaga o que outra fonte gravou.
        set_update: dict[str, Any] = {
            col: func.coalesce(ins_real.excluded[col], tabela_sa.c[col])
            for col in espec.colunas_atributo
        }
        for col_sk in _colunas_sk_referencia(espec):
            if tabela_sa.columns[col_sk].nullable:
                set_update[col_sk] = func.coalesce(ins_real.excluded[col_sk], tabela_sa.c[col_sk])
            else:
                set_update[col_sk] = case(
                    (
                        ins_real.excluded[col_sk] == MEMBRO_DESCONHECIDO,
                        tabela_sa.c[col_sk],
                    ),
                    else_=ins_real.excluded[col_sk],
                )
        if "id_carga_ultima" in tabela_sa.columns:
            set_update["id_carga_ultima"] = ins_real.excluded.id_carga_ultima
        if "id_carga_primeira" in tabela_sa.columns:
            set_update["id_carga_primeira"] = func.coalesce(
                tabela_sa.c.id_carga_primeira, ins_real.excluded.id_carga_primeira
            )
        if "atualizado_em" in tabela_sa.columns:
            set_update["atualizado_em"] = func.current_timestamp()
        if "cod_origem_principal" in tabela_sa.columns:
            set_update["cod_origem_principal"] = ins_real.excluded.cod_origem_principal

        if dimensao is Dimensao.FONTE_RECURSO:
            stmt_real = ins_real.on_conflict_do_update(
                constraint="uq_fonte_recurso",
                set_=set_update,
            ).returning(*colunas_ret)
        else:
            stmt_real = ins_real.on_conflict_do_update(
                index_elements=list(espec.chave_natural),
                set_=set_update,
            ).returning(*colunas_ret)

        sql_txt, params = compilar(stmt_real)
        cur.execute(sql_txt, params)
        for row in cur.fetchall():
            sk_lido = int(row[0])
            chave_db_lida = tuple(row[1:])
            chave_nat = mapa_chave_por_db.get(chave_db_lida)
            if chave_nat is not None:
                resolvidos[chave_nat] = sk_lido

    def _resolver_dimensao_scd2(
        self,
        cur: psycopg.Cursor[Any],
        *,
        dimensao: Dimensao,
        espec: EspecDimensao,
        lote: Sequence[MembroDimensao],
        id_carga: int,
        resolvidos: dict[ChaveNatural, int],
    ) -> None:
        """Resolve uma dimensão SCD2 (``d_credor`` ou ``d_dotacao``)."""
        tabela_sa = TABELAS[espec.tabela]
        padrao_origem = "PAINEL" if dimensao is Dimensao.DOTACAO else "SOF_API"

        itens_ordenados: list[tuple[tuple[Any, ...], MembroDimensao]] = []
        for membro in lote:
            valores_db = self._montar_valores_chave_db(membro.chave, espec, resolvidos)
            itens_ordenados.append((valores_db, membro))
        itens_ordenados.sort(key=lambda par: _chave_ordenacao_db(par[0]))

        chaves_db = [par[0] for par in itens_ordenados]
        colunas_sk_ref = _colunas_sk_referencia(espec)
        colunas_mescladas = (*espec.colunas_atributo, *colunas_sk_ref)
        linhas_ativas: list[Any] = []
        for parte_chaves in _lotes(chaves_db, len(espec.chave_natural) + 1):
            stmt_ativas = (
                select(
                    tabela_sa.c[espec.coluna_sk],
                    tabela_sa.c.versao,
                    tabela_sa.c.hash_atributos,
                    *(tabela_sa.c[c] for c in espec.chave_natural),
                    *(tabela_sa.c[c] for c in colunas_mescladas),
                )
                .where(tabela_sa.c.versao_ativa.is_(True))
                .where(_condicao_chaves(tabela_sa, espec.chave_natural, parte_chaves))
            )
            sql_ativas, params_ativas = compilar(stmt_ativas)
            cur.execute(sql_ativas, params_ativas)
            linhas_ativas.extend(cur.fetchall())

        ativas_por_chave: dict[tuple[Any, ...], tuple[int, int, str | None, dict[str, Any]]] = {}
        n_chave = len(espec.chave_natural)
        for row in linhas_ativas:
            sk_at = int(row[0])
            versao_at = int(row[1])
            hash_at = str(row[2]) if row[2] is not None else None
            chave_db_at = tuple(row[3 : 3 + n_chave])
            gravados = dict(zip(colunas_mescladas, row[3 + n_chave :], strict=False))
            ativas_por_chave[chave_db_at] = (sk_at, versao_at, hash_at, gravados)

        for valores_db, membro in itens_ordenados:
            linha_base = self._montar_linha_base(
                membro,
                espec,
                valores_db,
                id_carga,
                resolvidos,
                padrao_origem=padrao_origem,
            )

            ativa = ativas_por_chave.get(valores_db)
            if ativa is not None and not membro.inferido:
                # Um endpoint que traz só parte das colunas (ou o mesmo credor vindo de /credores
                # e de /credoresDeContrato) não apaga o que a versão ativa já tem: o valor ausente
                # herda o gravado, e só mudança real de valor abre nova versão.
                gravados = ativa[3]
                for col_a in espec.colunas_atributo:
                    if linha_base.get(col_a) is None and gravados.get(col_a) is not None:
                        linha_base[col_a] = gravados[col_a]
                for col_sk in colunas_sk_ref:
                    novo = linha_base.get(col_sk)
                    antigo = gravados.get(col_sk)
                    if novo in (None, MEMBRO_DESCONHECIDO) and antigo not in (
                        None,
                        MEMBRO_DESCONHECIDO,
                    ):
                        linha_base[col_sk] = antigo

            if membro.inferido:
                novo_hash: str | None = None
            else:
                mapa_hash: dict[str, ValorJson] = {
                    col_a: _canonico(linha_base.get(col_a)) for col_a in espec.colunas_atributo
                }
                for col_sk in colunas_sk_ref:
                    mapa_hash[col_sk] = int(linha_base[col_sk])
                novo_hash = str(hash_registro(mapa_hash))
            if ativa is None:
                valores_v1 = {
                    **linha_base,
                    "versao": 1,
                    "valido_de": func.current_timestamp(),
                    "valido_ate": None,
                    "versao_ativa": True,
                    "hash_atributos": novo_hash,
                    "id_carga_inicio": id_carga,
                    "id_carga_fim": None,
                }
                stmt_v1 = (
                    pg_insert(tabela_sa)
                    .values(valores_v1)
                    .on_conflict_do_nothing()
                    .returning(tabela_sa.c[espec.coluna_sk])
                )
                sql_v1, params_v1 = compilar(stmt_v1)
                cur.execute(sql_v1, params_v1)
                row_v1 = cur.fetchone()
                if row_v1 is not None:
                    resolvidos[membro.chave] = int(row_v1[0])
                else:
                    stmt_re = (
                        select(tabela_sa.c[espec.coluna_sk])
                        .where(tabela_sa.c.versao_ativa.is_(True))
                        .where(_condicao_chaves(tabela_sa, espec.chave_natural, [valores_db]))
                    )
                    sql_re, params_re = compilar(stmt_re)
                    cur.execute(sql_re, params_re)
                    row_re = cur.fetchone()
                    if row_re is None:
                        raise ErroCarga(
                            f"Falha ao obter versão ativa de {membro.chave!r} em "
                            f"dw_smdhc.{espec.tabela}."
                        )
                    resolvidos[membro.chave] = int(row_re[0])
                continue

            sk_atual, versao_atual, hash_atual, _ = ativa
            if membro.inferido or hash_atual == novo_hash:
                resolvidos[membro.chave] = sk_atual
                continue

            if hash_atual is None:
                valores_completar: dict[str, Any] = {
                    col: linha_base[col] for col in (*espec.colunas_atributo, *colunas_sk_ref)
                }
                valores_completar["hash_atributos"] = novo_hash
                valores_completar["id_carga_inicio"] = id_carga
                if "cod_origem_principal" in linha_base:
                    valores_completar["cod_origem_principal"] = linha_base["cod_origem_principal"]
                stmt_comp = (
                    update(tabela_sa)
                    .where(tabela_sa.c[espec.coluna_sk] == sk_atual)
                    .values(valores_completar)
                )
                sql_comp, params_comp = compilar(stmt_comp)
                cur.execute(sql_comp, params_comp)
                resolvidos[membro.chave] = sk_atual
                continue

            # ``chk_*_validade`` exige valido_ate > valido_de. Numa transação que abriu a versão há
            # menos que a resolução do relógio (ou com o relógio do banco atrás do da versão), o
            # CURRENT_TIMESTAMP empataria ou ficaria antes: o fechamento nunca é anterior a
            # valido_de + 1 microssegundo. A nova versão começa exatamente quando a anterior
            # termina, para os intervalos [) não se sobreporem.
            stmt_fechar = (
                update(tabela_sa)
                .where(tabela_sa.c[espec.coluna_sk] == sk_atual)
                .values(
                    versao_ativa=False,
                    valido_ate=func.greatest(
                        func.current_timestamp(), tabela_sa.c.valido_de + _UM_MICROSSEGUNDO
                    ),
                    id_carga_fim=id_carga,
                )
                .returning(tabela_sa.c.valido_ate)
            )
            sql_fechar, params_fechar = compilar(stmt_fechar)
            cur.execute(sql_fechar, params_fechar)
            linha_fechada = cur.fetchone()
            if linha_fechada is None:
                raise ErroCarga(
                    f"Falha ao encerrar a versão {versao_atual} de {membro.chave!r} em "
                    f"dw_smdhc.{espec.tabela}."
                )

            valores_nova = {
                **linha_base,
                "versao": versao_atual + 1,
                "valido_de": linha_fechada[0],
                "valido_ate": None,
                "versao_ativa": True,
                "hash_atributos": novo_hash,
                "id_carga_inicio": id_carga,
                "id_carga_fim": None,
            }
            stmt_nova = (
                pg_insert(tabela_sa).values(valores_nova).returning(tabela_sa.c[espec.coluna_sk])
            )
            sql_nova, params_nova = compilar(stmt_nova)
            cur.execute(sql_nova, params_nova)
            row_nova = cur.fetchone()
            if row_nova is None:
                raise ErroCarga(
                    f"Falha ao abrir nova versão SCD2 de {membro.chave!r} em "
                    f"dw_smdhc.{espec.tabela}."
                )
            resolvidos[membro.chave] = int(row_nova[0])
