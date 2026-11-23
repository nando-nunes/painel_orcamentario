"""Registro dos transformadores: uma classe por endpoint em escopo (28 endpoints).

``TRANSFORMADORES`` liga cada endpoint com ``escopo_fase1=True`` em ``ESPECIFICACOES`` à classe que
o transforma. Ficam fora ``PAINEL_EXECUCAO``, ``PAINEL_CONTRATOS`` e ``CADASTRO_CONTRATOS``. Cada
classe satisfaz o ``Protocol`` ``Transformador[L]`` (``transformar(registros, contexto)``) e
documenta, na própria docstring, o grão, as chaves e as rejeições. Há uma classe por endpoint:
mesmo quando dois endpoints produzem a mesma tabela (``PAINEL_EMPENHOS`` e ``empenhos``), a
origem, os campos e as chaves são diferentes.

Declarações de cada classe (``ClassVar``)
-----------------------------------------
- ``ENDPOINT``: o endpoint que a classe transforma (a chave em ``TRANSFORMADORES``).
- ``TABELAS_SAIDA``: tabelas que a classe produz e que o catálogo lista em
  ``ESPECIFICACOES[ENDPOINT].tabelas_destino``: as tabelas de fato ou ponte de ``linhas`` e, nos
  endpoints de catálogo, a dimensão cujos membros a classe produz. Dimensões derivadas dos
  registros de fato (por exemplo, ``d_empenho`` a partir de uma liquidação) não entram aqui.
- ``MODELOS_LINHA``: os modelos de ``transformers/facts.py`` que a classe põe em ``linhas``. É o
  tipo ``L`` do ``Transformador[L]``. Nos endpoints de catálogo é ``()`` e ``L`` é ``SemLinhas``.
- ``DIMENSOES_SAIDA``: as dimensões de que a classe devolve membros em ``membros``, reais
  (``inferido=False``) ou inferidos (``inferido=True``, só a chave).
- ``TABELA_REJEICAO``: ``tabela_destino`` dos ``RegistroRejeitado`` (a tabela de fato principal
  ou, nos catálogos, a dimensão).

Contrato comum
--------------
- **Sem I/O**. A classe é construída **sem argumentos**. A empresa do escopo
  (``SMDHC_ESCOPO_EMPRESA``) chega em ``contexto.cod_empresa_escopo`` e o fuso em
  ``contexto.fuso``: as camadas de ``transformers`` não leem a configuração, e várias fontes não
  trazem a empresa (o CSV do painel só tem o id interno ``COD_IDT_EMP_SOF``; ``/orgaos`` não tem
  parâmetro de empresa).
- **Entrada**: ``registros`` são os itens brutos (``ValorJson``), validados pelos modelos de
  ``registros_painel`` e ``registros_sof``. ``contexto`` traz a competência, a data de extração do
  arquivo e os parâmetros da requisição (``contexto.parametros``, sempre texto). Os códigos
  enviados como parâmetro (``"1"``, sem zeros à esquerda) são normalizados por
  ``utils.parsers.codigo`` antes de entrar na chave.
- **Rejeição**: um registro inválido não gera linhas nem membros e vira um ``RegistroRejeitado``
  (``tabela_destino`` = ``TABELA_REJEICAO``; ``chave_registro`` = identificação na origem;
  ``dados_rejeitados`` = o registro como veio). As demais linhas seguem. Categorias:
  ``VALIDACAO_SCHEMA`` (o modelo do registro recusou: campo ausente ou de tipo errado),
  ``NORMALIZACAO_VALOR`` (um parser de ``utils.parsers`` levantou ``ErroNormalizacao`` ou o valor
  não cabe na coluna de destino), ``CHAVE_NATURAL_INVALIDA`` (um construtor de
  ``transformers.dimensions`` levantou ``ErroNormalizacao``, ou falta um componente da chave) e
  ``REGRA_NEGOCIO`` (o registro viola uma regra do DDL que cruza colunas, como o ano do empenho
  diferente do ano da competência no snapshot mensal). Um parâmetro da requisição inválido
  rejeita todos os registros da página.
- **Linhas**: só os campos de negócio. As colunas de ``COLUNAS_CONTEXTO`` (``id_carga``,
  ``id_requisicao``, ``cod_origem_dado``, ``extraido_em``, ``hash_filtros``) são do pipeline, e as
  de ``COLUNAS_GERENCIADAS`` são do banco ou do repositório. ``hash_registro`` vem de
  ``utils.hashes.hash_registro`` aplicado ao registro bruto. Valores monetários passam por
  ``parsers.valor_monetario`` (``""`` vira ``None``; ``0`` vira ``0.00``).
- **Chaves ``sk_*``**: referências a dimensões são ``ChaveNatural`` (construtores de
  ``transformers.dimensions``). Chave ausente é ``None``: vira -1 se a coluna é ``NOT NULL`` e
  ``NULL`` se aceita ``NULL``. Quem decide é o DDL (ver ``transformers/facts.py``).
- **Membros**: o membro real leva ``atributos`` (nomes de ``DIMENSOES[...].colunas_atributo`` e
  as ``sk_*`` do membro como ``ChaveNatural``). O inferido leva só a chave e nunca sobrescreve
  atributo já gravado. Toda ``ChaveNatural`` usada numa linha ou num atributo também vai para
  ``membros`` (inferida, quando a fonte não traz os atributos), para que o repositório a resolva;
  o pai aninhado que faltar é criado pelo repositório (``resolver``). Datas e instantes dos
  atributos viajam como texto ISO 8601 (``ValorJson`` não tem ``date``), e o PostgreSQL os
  converte para ``DATE`` e ``TIMESTAMPTZ``. Membros repetidos na página saem uma vez só, e o real
  prevalece sobre o inferido da mesma chave.
- O mapeamento campo a campo de cada fonte para as colunas do DW fica em ``docs/contratos.md``;
  as docstrings abaixo fixam o que define o grão, as chaves e as rejeições.

Regra de ``sk_empenho`` (Ajuste 2)
----------------------------------
Vale para as duas liquidações (``PAINEL_LIQUIDACOES`` e ``liquidacoes``), sempre com
``chave_empenho``:

1. **Ano e código válidos**: ``sk_empenho = chave_empenho(ano, cod_empresa, cod_empenho)`` e o
   empenho entra em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano do empenho.
   Se o empenho já existe, nada muda nele; se não existe (por exemplo, restos a pagar de um
   exercício anterior), o repositório o cria.
2. **Ano ou código ausente** (``None`` ou ``""``): ``sk_empenho = None`` (gravado como -1), sem
   rejeitar a linha e sem membro.
3. **Valor presente e inválido** (não inteiro, código menor ou igual a zero, ano fora de 2000 a
   2100): a linha vai para ``rejeitados`` (``CHAVE_NATURAL_INVALIDA``), nunca para -1. Se um valor
   está ausente e o outro é presente e inválido, vale esta regra.
4. ``ano_empenho`` e ``cod_empenho_origem`` de ``FLiquidacao`` guardam os valores da fonte mesmo
   com ``sk_empenho = None``.

Em ``compromissosPagar`` o empenho é parte do grão (``nk_compromisso``), então ano ou número
ausente rejeita o item (ver ``TransformadorCompromissosPagarSof``).
"""

from __future__ import annotations

import calendar
import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Any, ClassVar, Final
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao, MembroDimensao
from smdhc_etl.domain.enums import CategoriaErro, TipoEventoContrato, TipoNaturezaCredor
from smdhc_etl.domain.modelos import ContextoTransformacao, RegistroRejeitado
from smdhc_etl.domain.tipos import LARGURA_CODIGO, Competencia, TipoCodigo, ValorJson
from smdhc_etl.errors import ErroIntegridadeInterna, ErroNormalizacao
from smdhc_etl.transformers.base import ResultadoTransformacao, Transformador
from smdhc_etl.transformers.dimensions import (
    chave_categoria_despesa,
    chave_compromisso_pagar,
    chave_conta_receita,
    chave_contrato,
    chave_credor,
    chave_dotacao,
    chave_elemento,
    chave_empenho,
    chave_empresa,
    chave_fonte_recurso,
    chave_funcao,
    chave_grupo_despesa,
    chave_item_despesa,
    chave_modalidade,
    chave_natureza_despesa,
    chave_orgao,
    chave_programa,
    chave_projeto_atividade,
    chave_reserva,
    chave_subelemento,
    chave_subfuncao,
    chave_tipo_contrato,
    chave_tipo_credito_orcamentario,
    chave_unidade,
)
from smdhc_etl.transformers.facts import (
    BContratoCredor,
    FCompromissoPagarSnapshot,
    FContratoEvento,
    FContratoSnapshot,
    FDespesaCredorSofSnapshot,
    FDespesaSofSnapshot,
    FDotacaoSofSnapshot,
    FEmpenhoSnapshotMensal,
    FLiquidacao,
    FMovimentoReceitaSnapshot,
    FReservaSnapshot,
    LinhaFato,
    LinhaPonte,
)
from smdhc_etl.transformers.registros_painel import (
    RegistroDotacaoPainel,
    RegistroEmpenhoPainel,
    RegistroLiquidacaoPainel,
    RegistroReservaPainel,
)
from smdhc_etl.transformers.registros_sof import (
    RegistroCategoriaSof,
    RegistroCompromissoPagarSof,
    RegistroContaReceitaSof,
    RegistroContratoSof,
    RegistroCredorContratoSof,
    RegistroCredorSof,
    RegistroDespesaCredorSof,
    RegistroDespesaSof,
    RegistroElementoSof,
    RegistroEmpenhoSof,
    RegistroEmpresaSof,
    RegistroFonteRecursoSof,
    RegistroFuncaoSof,
    RegistroGrupoSof,
    RegistroItemDespesaSof,
    RegistroLiquidacaoSof,
    RegistroModalidadeSof,
    RegistroMovimentoReceitaSof,
    RegistroOrgaoSof,
    RegistroProgramaSof,
    RegistroProjetoAtividadeSof,
    RegistroSubElementoSof,
    RegistroSubFuncaoSof,
    RegistroUnidadeSof,
)
from smdhc_etl.utils import parsers
from smdhc_etl.utils.hashes import hash_registro

__all__ = ["TRANSFORMADORES", "SemLinhas"]

type SemLinhas = LinhaFato
"""Tipo ``L`` dos transformadores de catálogo, que só produzem membros de dimensão.

``linhas`` é sempre vazia: o tipo só existe para que o ``Transformador[L]`` tenha um ``L``
concreto, validável pelo pydantic.
"""

_ESTRUTURA: Final = frozenset({Dimensao.EMPRESA, Dimensao.ORGAO, Dimensao.UNIDADE})
_FUNCIONAL: Final = frozenset(
    {Dimensao.FUNCAO, Dimensao.SUBFUNCAO, Dimensao.PROGRAMA, Dimensao.PROJETO_ATIVIDADE}
)
_NATUREZA: Final = frozenset(
    {
        Dimensao.CATEGORIA_DESPESA,
        Dimensao.GRUPO_DESPESA,
        Dimensao.MODALIDADE,
        Dimensao.ELEMENTO,
        Dimensao.SUBELEMENTO,
        Dimensao.NATUREZA_DESPESA,
    }
)
_SEM_LINHAS: Final[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = ()

_RE_INTEIRO: Final = re.compile(r"^[+-]?[0-9]+$")
_RE_MOEDA_PONTO: Final = re.compile(r"^[+-]?[0-9]+\.[0-9]{1,2}$")
_RE_FONTE_CURTA: Final = re.compile(r"^[0-9]{2}$")
_ANO_MINIMO: Final = 2000
_ANO_MAXIMO: Final = 2100

_TAMANHO_DOCUMENTO: Final[Mapping[str, frozenset[int]]] = MappingProxyType(
    {
        TipoNaturezaCredor.F.value: frozenset({11}),
        TipoNaturezaCredor.J.value: frozenset({14}),
        TipoNaturezaCredor.C.value: frozenset({14}),
        TipoNaturezaCredor.E.value: frozenset({11, 14}),
    }
)
"""Tamanho do documento por ``txt_tipo_natureza`` (``chk_credor_tipo_documento``)."""


# ---------------------------------------------------------------------------------------------
# Infraestrutura comum
# ---------------------------------------------------------------------------------------------


class _Rejeicao(Exception):
    """Motivo e categoria de um registro recusado (interno; nunca sai de ``transformar``)."""

    def __init__(self, categoria: CategoriaErro, motivo: str) -> None:
        super().__init__(motivo)
        self.categoria = categoria
        self.motivo = motivo or categoria.value


@dataclass
class _Saida[L]:
    """Linhas e membros produzidos por um registro aceito."""

    linhas: list[L] = field(default_factory=list)
    membros: list[MembroDimensao] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    """Motivos de campos suspeitos descartados; o registro foi aceito (``AVISO_QUALIDADE``)."""


@dataclass(frozen=True)
class _Pagina:
    """Valores da página comuns a todos os registros (calculados uma vez por ``transformar``)."""

    empresa: str
    fuso: ZoneInfo
    competencia: Competencia | None = None
    ano: int | None = None
    chaves: Mapping[str, ChaveNatural] = field(default_factory=dict)
    textos: Mapping[str, str | None] = field(default_factory=dict)
    inteiros: Mapping[str, int | None] = field(default_factory=dict)


def _resumo_validacao(exc: ValidationError) -> str:
    """Resume os erros do pydantic sem repetir os valores recebidos."""
    partes = [
        f"{'.'.join(str(p) for p in erro['loc']) or 'registro'}: {erro['msg']}"
        for erro in exc.errors(include_url=False, include_input=False, include_context=False)
    ]
    return "; ".join(partes) or "registro inválido"


def _acumular(membros: dict[ChaveNatural, MembroDimensao], membro: MembroDimensao) -> None:
    """Junta ``membro`` aos já vistos: o real prevalece sobre o inferido da mesma chave."""
    existente = membros.get(membro.chave)
    if existente is None or (existente.inferido and not membro.inferido):
        membros[membro.chave] = membro
    elif not existente.inferido and not membro.inferido:
        membros[membro.chave] = MembroDimensao(
            chave=membro.chave,
            atributos={**existente.atributos, **membro.atributos},
            inferido=False,
        )


class _TransformadorBase[L, P](ABC):
    """Laço comum: prepara a página, transforma registro a registro e isola as rejeições.

    As subclasses declaram ``ENDPOINT``, ``TABELAS_SAIDA``, ``MODELOS_LINHA``,
    ``DIMENSOES_SAIDA`` e ``TABELA_REJEICAO`` e implementam ``_preparar`` (valores da página,
    como competência e parâmetros) e ``_transformar_registro``. Uma ``_Rejeicao`` levantada em
    ``_preparar`` rejeita todos os registros da página; em ``_transformar_registro``, só o
    registro. ``ValidationError`` de uma linha ou de um membro vira ``NORMALIZACAO_VALOR``.
    """

    ENDPOINT: ClassVar[Endpoint]
    TABELAS_SAIDA: ClassVar[frozenset[str]]
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]]
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]]
    TABELA_REJEICAO: ClassVar[str]
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ()
    ORDINAL_POR_CARGA: ClassVar[bool] = False
    """``True`` quando o UNIQUE da tabela usa ``id_carga``: o ``ordinal`` passado a
    ``_transformar_registro`` soma ``contexto.offset_ordinal`` e não reinicia entre páginas."""

    def __init__(self) -> None:
        """Não recebe argumentos: a empresa do escopo vem de ``contexto.cod_empresa_escopo``."""
        super().__init__()

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def transformar(
        self,
        registros: Sequence[Mapping[str, ValorJson]],
        contexto: ContextoTransformacao,
    ) -> ResultadoTransformacao[L]:
        """Transforma os registros brutos de uma página (ou do arquivo) do endpoint.

        Args:
            registros: itens da lista de retorno ou registros do CSV do painel, como vieram.
            contexto: carga, endpoint, competência, data de extração e parâmetros da requisição.

        Returns:
            Os membros de dimensão (sem repetição), as linhas de ``MODELOS_LINHA`` e os
            registros rejeitados. Cada registro de entrada vira linhas e membros, ou exatamente
            um rejeitado.

        Raises:
            ErroIntegridadeInterna: se ``contexto.endpoint`` não é o ``ENDPOINT`` da classe ou se
                falta ao contexto o que o endpoint exige (por exemplo, a competência). É erro de
                programação do pipeline, não de dado.
        """
        if contexto.endpoint is not self.ENDPOINT:
            raise ErroIntegridadeInterna(
                f"{type(self).__name__} transforma {self.ENDPOINT.value}, "
                f"recebeu contexto de {contexto.endpoint.value}."
            )
        if not registros:
            return ResultadoTransformacao[L](membros=[], linhas=[], rejeitados=[])
        try:
            pagina = self._preparar(contexto)
        except _Rejeicao as rejeicao:
            rejeitados = [self._rejeitado(registro, rejeicao) for registro in registros]
            return ResultadoTransformacao[L](membros=[], linhas=[], rejeitados=rejeitados)

        membros: dict[ChaveNatural, MembroDimensao] = {}
        linhas: list[L] = []
        rejeitados = []
        avisos: list[RegistroRejeitado] = []
        inicio = contexto.offset_ordinal + 1 if self.ORDINAL_POR_CARGA else 1
        for ordinal, registro in enumerate(registros, start=inicio):
            try:
                saida = self._transformar_registro(registro, contexto, pagina, ordinal)
            except _Rejeicao as rejeicao:
                rejeitados.append(self._rejeitado(registro, rejeicao))
                continue
            except ValidationError as exc:
                fora_do_destino = _Rejeicao(
                    CategoriaErro.NORMALIZACAO_VALOR, _resumo_validacao(exc)
                )
                rejeitados.append(self._rejeitado(registro, fora_do_destino))
                continue
            linhas.extend(saida.linhas)
            avisos.extend(self._aviso(registro, motivo) for motivo in saida.avisos)
            for membro in saida.membros:
                _acumular(membros, membro)
        return ResultadoTransformacao[L](
            membros=list(membros.values()), linhas=linhas, rejeitados=rejeitados, avisos=avisos
        )

    @abstractmethod
    def _preparar(self, contexto: ContextoTransformacao) -> P:
        """Calcula os valores da página; ``_Rejeicao`` aqui rejeita todos os registros."""

    @abstractmethod
    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: P,
        ordinal: int,
    ) -> _Saida[L]:
        """Transforma um registro; ``_Rejeicao`` aqui rejeita só este registro."""

    def _rejeitado(
        self, registro: Mapping[str, ValorJson], rejeicao: _Rejeicao
    ) -> RegistroRejeitado:
        return RegistroRejeitado(
            tabela_destino=self.TABELA_REJEICAO,
            chave_registro=self._chave_registro(registro),
            dados_rejeitados=dict(registro),
            motivo_erro=rejeicao.motivo,
            categoria_erro=rejeicao.categoria,
        )

    def _aviso(self, registro: Mapping[str, ValorJson], motivo: str) -> RegistroRejeitado:
        return RegistroRejeitado(
            tabela_destino=self.TABELA_REJEICAO,
            chave_registro=self._chave_registro(registro),
            dados_rejeitados=dict(registro),
            motivo_erro=motivo,
            categoria_erro=CategoriaErro.AVISO_QUALIDADE,
        )

    def _chave_registro(self, registro: Mapping[str, ValorJson]) -> str | None:
        """Identificação do registro na origem, com os campos de ``CAMPOS_CHAVE_REGISTRO``."""
        partes = [
            f"{campo}={registro[campo]}"
            for campo in self.CAMPOS_CHAVE_REGISTRO
            if registro.get(campo) not in (None, "")
        ]
        return "|".join(partes) or None


# ---------------------------------------------------------------------------------------------
# Funções auxiliares: validação, parsers, parâmetros e chaves
# ---------------------------------------------------------------------------------------------


def _validar_registro[M: BaseModel](modelo: type[M], registro: Mapping[str, ValorJson]) -> M:
    """Valida o registro bruto com o modelo da fonte; recusa vira ``VALIDACAO_SCHEMA``."""
    try:
        return modelo.model_validate(dict(registro))
    except ValidationError as exc:
        raise _Rejeicao(CategoriaErro.VALIDACAO_SCHEMA, _resumo_validacao(exc)) from exc


def _normalizar[T](
    parser: Callable[[ValorJson], T | None], valor: ValorJson, campo: str
) -> T | None:
    """Aplica um parser de ``utils.parsers``; ``ErroNormalizacao`` vira ``NORMALIZACAO_VALOR``."""
    try:
        return parser(valor)
    except ErroNormalizacao as exc:
        raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: {exc}") from exc


def _chave[**P](
    construtor: Callable[P, ChaveNatural], /, *args: P.args, **kwargs: P.kwargs
) -> ChaveNatural:
    """Chama um construtor de chave; ``ErroNormalizacao`` vira ``CHAVE_NATURAL_INVALIDA``."""
    try:
        return construtor(*args, **kwargs)
    except ErroNormalizacao as exc:
        raise _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, str(exc)) from exc


def _ausente(campo: str) -> _Rejeicao:
    return _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, f"{campo} ausente: a chave não fecha.")


def _monetario(valor: ValorJson, campo: str) -> Decimal | None:
    return _normalizar(parsers.valor_monetario, valor, campo)


def _monetario_compromisso(valor: ValorJson, campo: str) -> Decimal | None:
    """Valor monetário de ``compromissosPagar``: aceita ``Decimal``, ``int`` e texto BR/ponto."""
    if isinstance(valor, str):
        texto = valor.strip()
        if _RE_MOEDA_PONTO.fullmatch(texto):
            valor = texto.replace(".", ",")
    return _monetario(valor, campo)


def _data(valor: ValorJson, campo: str) -> date | None:
    return _normalizar(parsers.data, valor, campo)


def _data_iso(valor: ValorJson, campo: str) -> str | None:
    data = _data(valor, campo)
    return None if data is None else data.isoformat()


def _data_hora(valor: ValorJson, fuso: ZoneInfo, campo: str) -> datetime | None:
    return _normalizar(lambda v: parsers.data_hora(v, fuso), valor, campo)


def _data_hora_iso(valor: ValorJson, fuso: ZoneInfo, campo: str) -> str | None:
    instante = _data_hora(valor, fuso, campo)
    return None if instante is None else instante.isoformat()


def _codigo(valor: ValorJson, tipo: TipoCodigo, campo: str) -> str | None:
    """Código com zeros à esquerda até a largura canônica (``parsers.codigo``)."""
    return _normalizar(lambda v: parsers.codigo(v, LARGURA_CODIGO[tipo]), valor, campo)


def _codigo_obrigatorio(valor: ValorJson, tipo: TipoCodigo, campo: str) -> str:
    codigo = _codigo(valor, tipo, campo)
    if codigo is None:
        raise _ausente(campo)
    return codigo


def _conta(valor: ValorJson, campo: str) -> str | None:
    return _normalizar(parsers.conta_despesa, valor, campo)


def _fonte(valor: ValorJson, campo: str) -> str | None:
    return _normalizar(parsers.fonte_recurso, valor, campo)


def _documento(valor: ValorJson, campo: str) -> str | None:
    return _normalizar(parsers.documento, valor, campo)


def _processo(valor: ValorJson, campo: str) -> int | None:
    return _normalizar(parsers.processo_digitos, valor, campo)


def _indicador(valor: ValorJson, campo: str) -> str | None:
    return _normalizar(parsers.indicador, valor, campo)


def _inteiro(valor: ValorJson, campo: str) -> int | None:
    """Inteiro da fonte: ``int`` ou texto só de dígitos; ``None`` e ``""`` são ausentes."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: bool não é inteiro.")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if _RE_INTEIRO.fullmatch(texto):
            return int(texto)
    raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: inteiro inválido {valor!r}.")


def _inteiro_chave(valor: ValorJson, campo: str) -> int | None:
    """Inteiro de chave natural (``int``/texto numérico); erro vira ``CHAVE_NATURAL_INVALIDA``."""
    try:
        return _inteiro(valor, campo)
    except _Rejeicao as exc:
        raise _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, exc.motivo) from exc


def _inteiro_chave_obrigatorio(valor: ValorJson, campo: str) -> int:
    numero = _inteiro_chave(valor, campo)
    if numero is None:
        raise _ausente(campo)
    return numero


def _texto(valor: ValorJson, maximo: int | None, campo: str) -> str | None:
    """Texto da fonte sem espaços nas pontas; vazio é ausente; ``int`` vira texto."""
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (str, int)):
        raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: texto inválido {valor!r}.")
    texto = str(valor).strip()
    if not texto:
        return None
    if maximo is not None and len(texto) > maximo:
        raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: excede {maximo} caracteres.")
    return texto


def _tipo_natureza(valor: ValorJson, documento: str, campo: str) -> str | None:
    """``txt_tipo_natureza`` (``F``, ``J``, ``E`` ou ``C``) coerente com o tamanho do documento."""
    texto = _texto(valor, 1, campo)
    if texto is None:
        return None
    tipo = texto.upper()
    tamanhos = _TAMANHO_DOCUMENTO.get(tipo)
    if tamanhos is None:
        raise _Rejeicao(CategoriaErro.NORMALIZACAO_VALOR, f"{campo}: tipo desconhecido {texto!r}.")
    if len(documento) not in tamanhos:
        raise _Rejeicao(
            CategoriaErro.REGRA_NEGOCIO,
            f"{campo} {tipo} incompatível com documento de {len(documento)} dígitos "
            "(chk_credor_tipo_documento).",
        )
    return tipo


def _parametro(contexto: ContextoTransformacao, nome: str) -> str | None:
    """Parâmetro da requisição sem espaços nas pontas; ausente ou vazio é ``None``."""
    valor = contexto.parametros.get(nome)
    if valor is None:
        return None
    texto = valor.strip()
    return texto or None


def _parametro_inteiro(contexto: ContextoTransformacao, nome: str) -> int | None:
    """Parâmetro inteiro; texto não inteiro é ``CHAVE_NATURAL_INVALIDA`` (rejeita a página)."""
    texto = _parametro(contexto, nome)
    if texto is None:
        return None
    if not _RE_INTEIRO.fullmatch(texto):
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA, f"parâmetro {nome} não é inteiro: {texto!r}."
        )
    return int(texto)


def _parametro_codigo(contexto: ContextoTransformacao, nome: str, tipo: TipoCodigo) -> str | None:
    """Código enviado como parâmetro (``"1"``), normalizado para a largura canônica (``"01"``)."""
    texto = _parametro(contexto, nome)
    if texto is None:
        return None
    try:
        return parsers.codigo(texto, LARGURA_CODIGO[tipo])
    except ErroNormalizacao as exc:
        raise _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, f"parâmetro {nome}: {exc}") from exc


def _parametro_obrigatorio(contexto: ContextoTransformacao, nome: str, tipo: TipoCodigo) -> str:
    codigo = _parametro_codigo(contexto, nome, tipo)
    if codigo is None:
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA,
            f"parâmetro {nome} ausente: o membro pai não é determinável.",
        )
    return codigo


def _empresa_escopo(contexto: ContextoTransformacao) -> str:
    """Empresa do escopo com a largura canônica (``"1"`` vira ``"01"``)."""
    largura = LARGURA_CODIGO[TipoCodigo.EMPRESA]
    return parsers.codigo(contexto.cod_empresa_escopo, largura) or contexto.cod_empresa_escopo


def _competencia(contexto: ContextoTransformacao) -> Competencia:
    """Competência do contexto ou, nos CSVs do painel, a do mês da data de extração."""
    if contexto.competencia is not None:
        return contexto.competencia
    if contexto.data_extracao is not None:
        return Competencia(ano=contexto.data_extracao.year, mes=contexto.data_extracao.month)
    raise ErroIntegridadeInterna(
        f"{contexto.endpoint.value}: a transformação exige competência ou data de extração."
    )


def _competencia_parametros(
    contexto: ContextoTransformacao, chave_ano: str, chave_mes: str
) -> Competencia:
    """Competência do contexto ou dos parâmetros de ano e mês da requisição."""
    if contexto.competencia is not None:
        return contexto.competencia
    ano = _parametro_inteiro(contexto, chave_ano)
    mes = _parametro_inteiro(contexto, chave_mes)
    if ano is None or mes is None:
        raise ErroIntegridadeInterna(
            f"{contexto.endpoint.value}: a transformação exige competência ou os parâmetros "
            f"{chave_ano} e {chave_mes}."
        )
    try:
        return Competencia(ano=ano, mes=mes)
    except ValidationError as exc:
        raise _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, _resumo_validacao(exc)) from exc


def _ano_parametro(contexto: ContextoTransformacao, nome: str) -> int:
    """Exercício do parâmetro ``nome`` (``anoExercicio``) ou, se faltar, o da competência."""
    ano = _parametro_inteiro(contexto, nome)
    if ano is not None:
        return ano
    if contexto.competencia is not None:
        return contexto.competencia.ano
    raise _Rejeicao(
        CategoriaErro.CHAVE_NATURAL_INVALIDA,
        f"parâmetro {nome} ausente e contexto sem competência: o exercício não é determinável.",
    )


def _pagina_basica(contexto: ContextoTransformacao) -> _Pagina:
    return _Pagina(empresa=_empresa_escopo(contexto), fuso=ZoneInfo(contexto.fuso))


def _ultimo_dia(competencia: Competencia) -> date:
    dias = calendar.monthrange(competencia.ano, competencia.mes)[1]
    return date(competencia.ano, competencia.mes, dias)


def _inferidos(*chaves: ChaveNatural | None) -> list[MembroDimensao]:
    """Membros inferidos (só a chave) das chaves informadas, ignorando ``None``."""
    return [
        MembroDimensao(chave=chave, atributos={}, inferido=True)
        for chave in chaves
        if chave is not None
    ]


def _real(chave: ChaveNatural, atributos: Mapping[str, ValorJson | ChaveNatural]) -> MembroDimensao:
    return MembroDimensao(chave=chave, atributos=dict(atributos), inferido=False)


def _hierarquia_da_conta(ano: int, conta: str) -> dict[str, ChaveNatural]:
    """``sk_*`` da natureza derivadas da conta (categoria, grupo, modalidade e elemento).

    A conta SOF tem a forma ``C G MM EE [DD]`` (``33903900``: categoria 3, grupo 3, modalidade
    90, elemento 39). Os dois últimos dígitos não identificam o subelemento do registro (o
    painel traz ``COD_SUB_ELEM_DESP`` à parte), então ``sk_subelemento`` da natureza fica -1.
    """
    categoria, grupo, modalidade, elemento = conta[0], conta[1], conta[2:4], conta[4:6]
    return {
        "sk_categoria_despesa": _chave(chave_categoria_despesa, ano, categoria),
        "sk_grupo_despesa": _chave(chave_grupo_despesa, ano, categoria, grupo),
        "sk_modalidade": _chave(chave_modalidade, ano, categoria, grupo, modalidade),
        "sk_elemento": _chave(chave_elemento, ano, categoria, grupo, modalidade, elemento),
    }


def _chave_comum_sof(*partes: str | None, fonte: str | None) -> str | None:
    """``OO.UU.FF.SSS.PPPP.AAAA.CGMMEE.FF`` (``docs/contratos.md``), se todas as partes existem.

    ``partes`` são órgão, unidade, função, subfunção, programa, projeto/atividade e o prefixo de
    6 dígitos da natureza. A fonte só entra na forma curta de 2 dígitos.
    """
    if any(parte is None for parte in partes) or fonte is None:
        return None
    if not _RE_FONTE_CURTA.fullmatch(fonte):
        return None
    return ".".join([*(p for p in partes if p is not None), fonte])


def _validar_ano_empenho(valor: int, campo: str) -> int:
    if not _ANO_MINIMO <= valor <= _ANO_MAXIMO:
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA,
            f"{campo} fora do intervalo {_ANO_MINIMO} a {_ANO_MAXIMO}: {valor}.",
        )
    return valor


def _validar_codigo_empenho(valor: int, campo: str) -> int:
    if valor <= 0:
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA, f"{campo} deve ser inteiro positivo: {valor}."
        )
    return valor


def _valor_bruto_do_empenho(valor: ValorJson, campo: str) -> int | None:
    """``ANO_EPH`` ou ``COD_EPH`` do registro bruto: ausente (``None``/``""``) ou ``int``.

    Qualquer outro valor presente (texto não vazio, fracionário, ``bool``) é rejeitado com
    ``CHAVE_NATURAL_INVALIDA`` (Ajuste 2, regra 3).
    """
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA, f"{campo} presente e inválido: {valor!r}."
        )
    return valor


@dataclass(frozen=True)
class _ChaveEmpenho:
    """Resultado da regra de ``sk_empenho`` (Ajuste 2) para uma liquidação."""

    chave: ChaveNatural | None
    ano: int | None
    codigo: int | None


def _regra_sk_empenho(ano: int | None, codigo: int | None, empresa: str) -> _ChaveEmpenho:
    """Aplica as regras 1 a 4 do Ajuste 2 a valores já lidos (``None`` = ausente)."""
    if ano is not None:
        _validar_ano_empenho(ano, "ano do empenho")
    if codigo is not None:
        _validar_codigo_empenho(codigo, "código do empenho")
    if ano is None or codigo is None:
        return _ChaveEmpenho(chave=None, ano=ano, codigo=codigo)
    return _ChaveEmpenho(chave=_chave(chave_empenho, ano, empresa, codigo), ano=ano, codigo=codigo)


@dataclass(frozen=True)
class _Filtros:
    """Chaves ``sk_*`` dos filtros da requisição (``despesas`` e ``despesasCredor``)."""

    chaves: Mapping[str, ChaveNatural]
    chave_comum_sof: str | None


def _filtros_da_requisicao(
    contexto: ContextoTransformacao, ano: int, *, com_subelemento_e_item: bool
) -> _Filtros:
    """Monta as ``sk_*`` dos filtros; dimensão fora do filtro fica fora (grava ``NULL``).

    A chave de unidade exige o órgão, e a da hierarquia da natureza exige o caminho completo
    (``codGrupo`` só gera ``sk_grupo_despesa`` com ``codCategoria`` e assim por diante).
    """
    empresa_filtro = _parametro_codigo(contexto, "codEmpresa", TipoCodigo.EMPRESA)
    empresa = empresa_filtro or _empresa_escopo(contexto)
    orgao = _parametro_codigo(contexto, "codOrgao", TipoCodigo.ORGAO)
    unidade = _parametro_codigo(contexto, "codUnidade", TipoCodigo.UNIDADE)
    funcao = _parametro_codigo(contexto, "codFuncao", TipoCodigo.FUNCAO)
    subfuncao = _parametro_codigo(contexto, "codSubFuncao", TipoCodigo.SUBFUNCAO)
    programa = _parametro_codigo(contexto, "codPrograma", TipoCodigo.PROGRAMA)
    acao = _parametro_codigo(contexto, "codProjetoAtividade", TipoCodigo.PROJETO_ATIVIDADE)
    categoria = _parametro_codigo(contexto, "codCategoria", TipoCodigo.CATEGORIA)
    grupo = _parametro_codigo(contexto, "codGrupo", TipoCodigo.GRUPO)
    modalidade = _parametro_codigo(contexto, "codModalidade", TipoCodigo.MODALIDADE)
    elemento = _parametro_codigo(contexto, "codElemento", TipoCodigo.ELEMENTO)
    texto_fonte = _parametro(contexto, "codFonteRecurso")
    try:
        fonte = parsers.fonte_recurso(texto_fonte)
    except ErroNormalizacao as exc:
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA, f"parâmetro codFonteRecurso: {exc}"
        ) from exc

    chaves: dict[str, ChaveNatural] = {}
    if empresa_filtro is not None:
        chaves["sk_empresa"] = _chave(chave_empresa, ano, empresa)
    if orgao is not None:
        chaves["sk_orgao"] = _chave(chave_orgao, ano, empresa, orgao)
        if unidade is not None:
            chaves["sk_unidade"] = _chave(chave_unidade, ano, empresa, orgao, unidade)
    if funcao is not None:
        chaves["sk_funcao"] = _chave(chave_funcao, ano, funcao)
    if subfuncao is not None:
        chaves["sk_subfuncao"] = _chave(chave_subfuncao, ano, subfuncao)
    if programa is not None:
        chaves["sk_programa"] = _chave(chave_programa, ano, programa)
    if acao is not None:
        chaves["sk_projeto_atividade"] = _chave(chave_projeto_atividade, ano, acao)
    if categoria is not None:
        chaves["sk_categoria_despesa"] = _chave(chave_categoria_despesa, ano, categoria)
        if grupo is not None:
            chaves["sk_grupo_despesa"] = _chave(chave_grupo_despesa, ano, categoria, grupo)
            if modalidade is not None:
                chaves["sk_modalidade"] = _chave(
                    chave_modalidade, ano, categoria, grupo, modalidade
                )
                if elemento is not None:
                    chaves["sk_elemento"] = _chave(
                        chave_elemento, ano, categoria, grupo, modalidade, elemento
                    )
                    if com_subelemento_e_item:
                        _filtros_subelemento_e_item(
                            contexto, chaves, ano, (categoria, grupo, modalidade, elemento)
                        )
    if fonte is not None:
        chaves["sk_fonte_recurso"] = _chave(chave_fonte_recurso, ano, fonte)

    natureza = (
        None
        if None in (categoria, grupo, modalidade, elemento)
        else f"{categoria}{grupo}{modalidade}{elemento}"
    )
    comum = _chave_comum_sof(
        orgao, unidade, funcao, subfuncao, programa, acao, natureza, fonte=fonte
    )
    return _Filtros(chaves=chaves, chave_comum_sof=comum)


def _filtros_subelemento_e_item(
    contexto: ContextoTransformacao,
    chaves: dict[str, ChaveNatural],
    ano: int,
    caminho: tuple[str, str, str, str],
) -> None:
    subelemento = _parametro_codigo(contexto, "codSubElemento", TipoCodigo.SUBELEMENTO)
    if subelemento is None:
        return
    chaves["sk_subelemento"] = _chave(chave_subelemento, ano, *caminho, subelemento)
    texto_item = _parametro(contexto, "codItemDespesa")
    try:
        item = parsers.item_despesa(texto_item)
    except ErroNormalizacao as exc:
        raise _Rejeicao(
            CategoriaErro.CHAVE_NATURAL_INVALIDA, f"parâmetro codItemDespesa: {exc}"
        ) from exc
    if item is not None:
        chaves["sk_item_despesa"] = _chave(chave_item_despesa, ano, *caminho, subelemento, item)


class _TransformadorPainel[L](_TransformadorBase[L, _Pagina]):
    """Base dos CSVs do painel: a competência vem do contexto ou da data de extração."""

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        competencia = _competencia(contexto)
        return _Pagina(
            empresa=_empresa_escopo(contexto),
            fuso=ZoneInfo(contexto.fuso),
            competencia=competencia,
            ano=competencia.ano,
        )


class _TransformadorCatalogo(_TransformadorBase[SemLinhas, _Pagina]):
    """Base dos catálogos da API-SOF: o exercício vem de ``anoExercicio`` (ou da competência)."""

    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = _SEM_LINHAS

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        base = _pagina_basica(contexto)
        return _Pagina(
            empresa=base.empresa,
            fuso=base.fuso,
            ano=_ano_parametro(contexto, "anoExercicio"),
            textos=self._caminho(contexto),
        )

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        """Códigos dos pais vindos dos parâmetros; o padrão é nenhum."""
        _ = contexto
        return {}

    @staticmethod
    def _ano(pagina: _Pagina) -> int:
        if pagina.ano is None:  # pragma: no cover - _preparar sempre define o ano
            raise ErroIntegridadeInterna("página de catálogo sem exercício.")
        return pagina.ano

    @staticmethod
    def _membro(chave: ChaveNatural, atributos: Mapping[str, ValorJson]) -> _Saida[SemLinhas]:
        return _Saida(membros=[_real(chave, atributos)])


# ---------------------------------------------------------------------------------------------
# CSVs do painel
# ---------------------------------------------------------------------------------------------


class TransformadorDotacoesPainel(_TransformadorPainel[FDotacaoSofSnapshot]):
    """``PAINEL_DOTACOES`` (``gestao_orcamentaria_dotacoes``) → ``f_dotacao_sof_snapshot``.

    Entrada: ``RegistroDotacaoPainel``. A competência (``ano_exercicio``, ``ano_execucao``,
    ``mes_referencia`` e ``data_competencia``) vem de ``contexto.competencia`` (ou do mês de
    ``contexto.data_extracao``), e ``data_extracao_fonte`` de ``contexto.data_extracao``. A janela
    do snapshot vai do início do exercício (``data_inicial``) ao último dia do mês da competência
    (``data_final``).

    Linhas: uma ``FDotacaoSofSnapshot`` por registro, com
    ``sk_dotacao = chave_dotacao(ano_exercicio, DOTACAO_FORMATADA)`` (o grão do fato, obrigatória).
    ``sk_coordenacao`` e ``sk_politica`` ficam ``None``: o arquivo não traz esses campos.

    Membros:
      - ``d_dotacao`` (SCD2), real, com os atributos da dotação, ``chave_comum_sof`` e as
        ``sk_*`` do membro: empresa (``contexto.cod_empresa_escopo``), órgão (``COD_ORG_EMP``),
        unidade (``COD_UNID_ORCM_SOF``), função (``COD_FCAO_GOVR``), subfunção
        (``COD_SUB_FCAO_GOVR``), programa (``COD_PGM_GOVR``), projeto/atividade
        (``COD_PROJ_ATVD_SOF``), natureza (``COD_CTA_DESP``), fonte de recurso (``COD_FONT_REC``,
        ``COD_EX_FONT_REC``, ``COD_DSTN_REC`` e ``COD_VINC_REC_PMSP``) e tipo de crédito
        (``COD_TIP_CRED_ORCM``).
      - Órgão, unidade, função, subfunção, programa, projeto/atividade, natureza e fonte, reais,
        com as descrições ``TXT_*`` do arquivo. A natureza leva a hierarquia da conta
        (categoria a elemento, inferidas) do mesmo ano. Empresa e tipo de crédito, inferidos.
      - ``d_emenda``: a regra está em aberto (``utils.emendas``); ``sk_emenda`` fica -1.

    Pendência: o mesmo recurso chega curto aqui e estruturado em reservas e empenhos (Ajuste 1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_DOTACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_dotacao_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FDotacaoSofSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.TIPO_CREDITO_ORCAMENTARIO, Dimensao.DOTACAO})
    )
    TABELA_REJEICAO: ClassVar[str] = "f_dotacao_sof_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("DOTACAO_FORMATADA", "COD_IDT_DOTA")

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FDotacaoSofSnapshot]:
        r = _validar_registro(RegistroDotacaoPainel, registro)
        competencia = _competencia(contexto)
        ano, empresa = competencia.ano, pagina.empresa
        orgao = _codigo_obrigatorio(r.cod_org_emp, TipoCodigo.ORGAO, "COD_ORG_EMP")
        unidade = _codigo_obrigatorio(r.cod_unid_orcm_sof, TipoCodigo.UNIDADE, "COD_UNID_ORCM_SOF")
        funcao = _codigo_obrigatorio(r.cod_fcao_govr, TipoCodigo.FUNCAO, "COD_FCAO_GOVR")
        subfuncao = _codigo_obrigatorio(
            r.cod_sub_fcao_govr, TipoCodigo.SUBFUNCAO, "COD_SUB_FCAO_GOVR"
        )
        programa = _codigo_obrigatorio(r.cod_pgm_govr, TipoCodigo.PROGRAMA, "COD_PGM_GOVR")
        acao = _codigo_obrigatorio(
            r.cod_proj_atvd_sof, TipoCodigo.PROJETO_ATIVIDADE, "COD_PROJ_ATVD_SOF"
        )
        conta = _conta(r.cod_cta_desp, "COD_CTA_DESP")
        fonte = _fonte(r.cod_font_rec, "COD_FONT_REC")
        if conta is None:
            raise _ausente("COD_CTA_DESP")
        if fonte is None:
            raise _ausente("COD_FONT_REC")

        k_empresa = _chave(chave_empresa, ano, empresa)
        k_orgao = _chave(chave_orgao, ano, empresa, orgao)
        k_unidade = _chave(chave_unidade, ano, empresa, orgao, unidade)
        k_funcao = _chave(chave_funcao, ano, funcao)
        k_subfuncao = _chave(chave_subfuncao, ano, subfuncao)
        k_programa = _chave(chave_programa, ano, programa)
        k_acao = _chave(chave_projeto_atividade, ano, acao)
        k_natureza = _chave(chave_natureza_despesa, ano, conta)
        hierarquia = _hierarquia_da_conta(ano, conta)
        k_fonte = _chave(
            chave_fonte_recurso,
            ano,
            fonte,
            cod_exercicio_fonte=str(r.cod_ex_font_rec),
            cod_destinacao_recurso=str(r.cod_dstn_rec),
            cod_vinculacao_pmsp=str(r.cod_vinc_rec_pmsp),
        )
        k_tipo = _chave(chave_tipo_credito_orcamentario, ano, str(r.cod_tip_cred_orcm))
        k_dotacao = _chave(chave_dotacao, ano, r.dotacao_formatada)
        comum = _chave_comum_sof(
            orgao, unidade, funcao, subfuncao, programa, acao, conta[:6], fonte=fonte
        )

        dotacao = _real(
            k_dotacao,
            {
                "chave_comum_sof": comum,
                "cod_dotacao_formatado": _texto(r.dotacao_formatada, 80, "DOTACAO_FORMATADA"),
                "dotacao_formatada_resumida": _texto(
                    r.dotacao_formatada_resumida, 80, "DOTACAO_FORMATADA_RESUMIDA"
                ),
                "dotacao_origem": _texto(r.dotacao_origem, 80, "DOTACAO_ORIGEM"),
                "dotacao_resumida": _texto(r.dotacao_resumida, 80, "DOTACAO_RESUMIDA"),
                "cod_idt_dota_sof": r.cod_idt_dota,
                "proj_ativ_descricao": _texto(r.txt_proj_atvd, 500, "TXT_PROJ_ATVD"),
                "dt_cria_dotacao": _data_iso(r.dt_cria_dota, "DT_CRIA_DOTA"),
                "ind_actc_redc": _indicador(r.ind_actc_redc, "IND_ACTC_REDC"),
                "ind_cntr_cota_pesl": _indicador(r.ind_cntr_cota_pesl, "IND_CNTR_COTA_PESL"),
                "ind_cota_pesl": _indicador(r.ind_cota_pesl, "IND_COTA_PESL"),
                "ind_dota_lqdd_pago": _indicador(r.ind_dota_lqdd_pago, "IND_DOTA_LQDD_PAGO"),
                "ind_emnd_orcm": _indicador(r.ind_emnd_orcm, "IND_EMND_ORCM"),
                "ind_dvda_pubc": _indicador(r.ind_dvda_pubc, "IND_DVDA_PUBC"),
                "ind_lanc_rcta": _indicador(r.ind_lanc_rcta, "IND_LANC_RCTA"),
                "criado_na_origem_em": _data_hora_iso(r.criado_em, pagina.fuso, "CRIADO_EM"),
                "sk_empresa": k_empresa,
                "sk_orgao": k_orgao,
                "sk_unidade": k_unidade,
                "sk_funcao": k_funcao,
                "sk_subfuncao": k_subfuncao,
                "sk_programa": k_programa,
                "sk_projeto_atividade": k_acao,
                "sk_natureza_despesa": k_natureza,
                "sk_fonte_recurso": k_fonte,
                "sk_tipo_credito_orc": k_tipo,
            },
        )
        membros = [
            *_inferidos(k_empresa, k_tipo, *hierarquia.values()),
            _real(k_orgao, {"desc_orgao": _texto(r.txt_org_emp, 255, "TXT_ORG_EMP")}),
            _real(k_unidade, {"desc_unidade": _texto(r.txt_unid_orcm, 255, "TXT_UNID_ORCM")}),
            _real(k_funcao, {"desc_funcao": _texto(r.txt_fcao_govr, 255, "TXT_FCAO_GOVR")}),
            _real(
                k_subfuncao,
                {"desc_subfuncao": _texto(r.txt_sub_fcao_govr, 255, "TXT_SUB_FCAO_GOVR")},
            ),
            _real(k_programa, {"desc_programa": _texto(r.txt_pgm_govr, 255, "TXT_PGM_GOVR")}),
            _real(
                k_acao,
                {"desc_projeto_atividade": _texto(r.txt_proj_atvd, 500, "TXT_PROJ_ATVD")},
            ),
            _real(
                k_natureza,
                {
                    "cod_cta_desp_sof": conta,
                    "desc_natureza": _texto(r.txt_cta_desp, 500, "TXT_CTA_DESP"),
                    **hierarquia,
                },
            ),
            _real(k_fonte, {"desc_fonte_recurso": _texto(r.txt_font_rec, 255, "TXT_FONT_REC")}),
            dotacao,
        ]
        linha = FDotacaoSofSnapshot(
            sk_dotacao=k_dotacao,
            ano_exercicio=ano,
            ano_execucao=ano,
            mes_referencia=competencia.mes,
            data_competencia=competencia.inicio,
            data_inicial=date(ano, 1, 1),
            data_final=_ultimo_dia(competencia),
            data_extracao_fonte=contexto.data_extracao,
            hash_registro=hash_registro(dict(registro)),
            vl_orcado_ano=_monetario(r.val_dota_autr, "VAL_DOTA_AUTR"),
            vl_suplementado=_monetario(r.val_tot_cred_splm, "VAL_TOT_CRED_SPLM"),
            vl_credito_especial=_monetario(r.val_tot_cred_espc, "VAL_TOT_CRED_ESPC"),
            vl_credito_extraordinario=_monetario(r.val_tot_cred_ext, "VAL_TOT_CRED_EXT"),
            vl_reduzido=_monetario(r.val_tot_redc, "VAL_TOT_REDC"),
            vl_orcado_atualizado=_monetario(r.orcado_atual, "ORCADO_ATUAL"),
            vl_congelado=_monetario(r.val_tot_cngl, "VAL_TOT_CNGL"),
            vl_bloqueado_decreto=_monetario(r.val_tot_bloq_decr, "VAL_TOT_BLOQ_DECR"),
            vl_disponivel=_monetario(r.orcado_disponivel, "ORCADO_DISPONIVEL"),
            vl_saldo_reserva_dotacao=_monetario(r.val_sldo_resv_dota, "VAL_SLDO_RESV_DOTA"),
            vl_saldo_reservado=_monetario(r.saldo_reservado, "SALDO_RESERVADO"),
            vl_total_empenhado_bruto=_monetario(r.val_tot_eph, "VAL_TOT_EPH"),
            vl_total_cancelado_empenho=_monetario(r.val_tot_canc_eph, "VAL_TOT_CANC_EPH"),
            vl_saldo_empenhado=_monetario(r.saldo_empenhado, "SALDO_EMPENHADO"),
            vl_liquidado=_monetario(r.val_tot_lqdc_eph, "VAL_TOT_LQDC_EPH"),
            vl_pago_exercicio=_monetario(r.val_tot_pgto_dota, "VAL_TOT_PGTO_DOTA"),
            vl_saldo_dotacao=_monetario(r.saldo_dotacao, "SALDO_DOTACAO"),
        )
        return _Saida(linhas=[linha], membros=membros)


class TransformadorReservasPainel(_TransformadorPainel[FReservaSnapshot]):
    """``PAINEL_RESERVAS`` (``gestao_orcamentaria_reservas``) → ``f_reserva_snapshot``.

    Entrada: ``RegistroReservaPainel``. A competência vem de ``contexto.competencia`` (ou do mês
    de ``contexto.data_extracao``).

    Linhas: uma ``FReservaSnapshot`` por registro, com
    ``sk_reserva = chave_reserva(ANO_RESV, COD_RESV_DOTA_SOF)`` (o grão do fato, obrigatória).
    O arquivo traz só ``DOTACAO_FORMATADA`` da dotação, então
    ``sk_dotacao = chave_dotacao(ano_referencia, DOTACAO_FORMATADA)``. Órgão e unidade vêm de
    ``COD_ORG_EMP`` e ``COD_UNID_ORCM_SOF``, e o executor de ``COD_ORG_EMP_EXEC`` e
    ``COD_UNID_ORCM_SOF_EXEC``. A fonte (``COD_FONT_REC``) chega estruturada
    (``"00.1.500.9001"``).

    Membros:
      - ``d_reserva``, real, com os atributos da reserva (data de efetivação, processo, histórico,
        dotação, fonte do relatório e eixo temático).
      - ``d_dotacao``, inferido (só a chave), e as dimensões de estrutura, funcional, natureza e
        fonte de recurso, inferidas, no ano de ``ano_referencia``.

    Regra adotada: ``fk_fres_reserva_ano`` exige ``ano_referencia == ano_reserva``, então um
    registro com ``ANO_RESV`` diferente do ano da competência é rejeitado (``REGRA_NEGOCIO``) em
    vez de derrubar o COPY da página. ``d_emenda`` depende de ``utils.emendas`` (fica -1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_RESERVAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_reserva_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FReservaSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.DOTACAO, Dimensao.RESERVA})
    )
    TABELA_REJEICAO: ClassVar[str] = "f_reserva_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("ANO_RESV", "COD_RESV_DOTA_SOF")

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FReservaSnapshot]:
        r = _validar_registro(RegistroReservaPainel, registro)
        competencia = _competencia(contexto)
        ano, empresa = competencia.ano, pagina.empresa
        k_reserva = _chave(chave_reserva, r.ano_resv, r.cod_resv_dota_sof)
        if r.ano_resv != ano:
            raise _Rejeicao(
                CategoriaErro.REGRA_NEGOCIO,
                f"ANO_RESV {r.ano_resv} difere do ano da competência {ano} (fk_fres_reserva_ano).",
            )
        orgao = _codigo_obrigatorio(r.cod_org_emp, TipoCodigo.ORGAO, "COD_ORG_EMP")
        unidade = _codigo_obrigatorio(r.cod_unid_orcm_sof, TipoCodigo.UNIDADE, "COD_UNID_ORCM_SOF")
        orgao_exec = _codigo_obrigatorio(r.cod_org_emp_exec, TipoCodigo.ORGAO, "COD_ORG_EMP_EXEC")
        unidade_exec = _codigo_obrigatorio(
            r.cod_unid_orcm_sof_exec, TipoCodigo.UNIDADE, "COD_UNID_ORCM_SOF_EXEC"
        )
        conta = _conta(r.cod_cta_desp, "COD_CTA_DESP")
        fonte = _fonte(r.cod_font_rec, "COD_FONT_REC")

        k_empresa = _chave(chave_empresa, ano, empresa)
        k_orgao = _chave(chave_orgao, ano, empresa, orgao)
        k_unidade = _chave(chave_unidade, ano, empresa, orgao, unidade)
        k_orgao_exec = _chave(chave_orgao, ano, empresa, orgao_exec)
        k_unidade_exec = _chave(chave_unidade, ano, empresa, orgao_exec, unidade_exec)
        k_funcao = _chave(
            chave_funcao,
            ano,
            _codigo_obrigatorio(r.cod_fcao_govr, TipoCodigo.FUNCAO, "COD_FCAO_GOVR"),
        )
        k_subfuncao = _chave(
            chave_subfuncao,
            ano,
            _codigo_obrigatorio(r.cod_sub_fcao_govr, TipoCodigo.SUBFUNCAO, "COD_SUB_FCAO_GOVR"),
        )
        k_programa = _chave(
            chave_programa,
            ano,
            _codigo_obrigatorio(r.cod_pgm_govr, TipoCodigo.PROGRAMA, "COD_PGM_GOVR"),
        )
        k_acao = _chave(
            chave_projeto_atividade,
            ano,
            _codigo_obrigatorio(
                r.cod_proj_atvd_sof, TipoCodigo.PROJETO_ATIVIDADE, "COD_PROJ_ATVD_SOF"
            ),
        )
        k_natureza = None if conta is None else _chave(chave_natureza_despesa, ano, conta)
        k_fonte = None if fonte is None else _chave(chave_fonte_recurso, ano, fonte)
        k_dotacao = _chave(chave_dotacao, ano, r.dotacao_formatada)

        reserva = _real(
            k_reserva,
            {
                "data_efetivacao": _data_iso(r.dt_efet_resv, "DT_EFET_RESV"),
                "cod_processo": _texto(r.cod_nro_pcss_sof, 80, "COD_NRO_PCSS_SOF"),
                "processo_sof": _processo(r.processo_sof, "PROCESSO_SOF"),
                "historico_reserva": _texto(r.hist_resv, None, "HIST_RESV"),
                "dotacao_formatada": _texto(r.dotacao_formatada, 80, "DOTACAO_FORMATADA"),
                "dotacao_formatada_resumida": _texto(
                    r.dotacao_formatada_resumida, 80, "DOTACAO_FORMATADA_RESUMIDA"
                ),
                "dotacao_origem": _texto(r.dotacao_origem, 80, "DOTACAO_ORIGEM"),
                "dotacao_resumida": _texto(r.dotacao_resumida, 80, "DOTACAO_RESUMIDA"),
                "fonte_relatorio": _texto(r.fonte_relatorio, 60, "FONTE_RELATORIO"),
                "eixo_tematico": _texto(r.eixo_tematico, 150, "EIXO_TEMATICO"),
                "criado_na_origem_em": _data_hora_iso(r.criado_em, pagina.fuso, "CRIADO_EM"),
            },
        )
        membros = [
            *_inferidos(
                k_empresa,
                k_orgao,
                k_unidade,
                k_orgao_exec,
                k_unidade_exec,
                k_funcao,
                k_subfuncao,
                k_programa,
                k_acao,
                k_natureza,
                k_fonte,
                k_dotacao,
            ),
            reserva,
        ]
        linha = FReservaSnapshot(
            sk_reserva=k_reserva,
            ano_referencia=ano,
            mes_referencia=competencia.mes,
            data_competencia=competencia.inicio,
            hash_registro=hash_registro(dict(registro)),
            sk_dotacao=k_dotacao,
            sk_orgao=k_orgao,
            sk_unidade=k_unidade,
            sk_orgao_executor=k_orgao_exec,
            sk_unidade_executora=k_unidade_exec,
            sk_funcao=k_funcao,
            sk_subfuncao=k_subfuncao,
            sk_programa=k_programa,
            sk_projeto_atividade=k_acao,
            sk_natureza_despesa=k_natureza,
            sk_fonte_recurso=k_fonte,
            vl_reservado=_monetario(r.vl_resv, "VL_RESV"),
            vl_transferido_reserva=_monetario(r.vl_transf_resv, "VL_TRANSF_RESV"),
            vl_cancelado_reserva=_monetario(r.vl_canc_resv, "VL_CANC_RESV"),
            vl_empenhado=_monetario(r.vl_eph, "VL_EPH"),
            vl_saldo_reserva=_monetario(r.vl_saldo_resv, "VL_SALDO_RESV"),
        )
        return _Saida(linhas=[linha], membros=membros)


class TransformadorEmpenhosPainel(_TransformadorPainel[FEmpenhoSnapshotMensal]):
    """``PAINEL_EMPENHOS`` (``gestao_orcamentaria_empenhos``) → ``f_empenho_snapshot_mensal``.

    Entrada: ``RegistroEmpenhoPainel``. A competência vem de ``contexto.competencia`` (ou do mês
    de ``contexto.data_extracao``).

    Linhas: uma ``FEmpenhoSnapshotMensal`` por registro, com
    ``sk_empenho = chave_empenho(ANO_EPH, contexto.cod_empresa_escopo, COD_EPH)`` (o grão do fato,
    obrigatória): aqui ``ANO_EPH`` ou ``COD_EPH`` ausente ou inválido **rejeita** o registro. O
    credor vem de ``COD_CPF_CNPJ_SOF`` (``parsers.documento``). Órgão e unidade executores vêm de
    ``COD_ORG_EMP_EXECT`` e ``COD_UNID_ORCM_SOF_EXECT``. ``nk_dotacao_origem`` guarda
    ``DOTACAO_ORIGEM``.

    Membros:
      - ``d_empenho``, real (``inferido=False``), com os atributos do empenho. Completa a linha
        que uma liquidação anterior tenha inferido.
      - ``d_credor``, inferido: os atributos vêm de ``/credores`` (SCD2).
      - Estrutura, funcional, natureza e fonte de recurso (``COD_FONT_REC`` e
        ``COD_FONT_REC_EXEC``, estruturadas), inferidas.

    Regra adotada: ``fk_fem_empenho_ano`` exige ``ano_referencia == ano_empenho``, então um
    ``ANO_EPH`` diferente do ano da competência é rejeitado (``REGRA_NEGOCIO``). O registro não
    traz ``DOTACAO_FORMATADA`` (só ``COD_IDT_DOTA`` e ``TXT_DOTACAO_FMT``), então ``sk_dotacao``
    fica ``None`` até a ligação ser definida. O item de despesa fica fora até
    ``parsers.item_despesa`` ter a forma canônica confirmada.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_EMPENHOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_empenho_snapshot_mensal"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FEmpenhoSnapshotMensal,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.CREDOR, Dimensao.EMPENHO})
    )
    TABELA_REJEICAO: ClassVar[str] = "f_empenho_snapshot_mensal"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("ANO_EPH", "COD_EPH", "COD_IDT_EPH")

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FEmpenhoSnapshotMensal]:
        r = _validar_registro(RegistroEmpenhoPainel, registro)
        competencia = _competencia(contexto)
        ano, empresa, fuso = competencia.ano, pagina.empresa, pagina.fuso
        k_empenho = _chave(chave_empenho, r.ano_eph, empresa, r.cod_eph)
        if r.ano_eph != ano:
            raise _Rejeicao(
                CategoriaErro.REGRA_NEGOCIO,
                f"ANO_EPH {r.ano_eph} difere do ano da competência {ano} (fk_fem_empenho_ano).",
            )
        documento = _documento(r.cod_cpf_cnpj_sof, "COD_CPF_CNPJ_SOF")
        k_credor = None if documento is None else _chave(chave_credor, documento)
        orgao_exec = _codigo_obrigatorio(r.cod_org_emp_exect, TipoCodigo.ORGAO, "COD_ORG_EMP_EXECT")
        unidade_exec = _codigo_obrigatorio(
            r.cod_unid_orcm_sof_exect, TipoCodigo.UNIDADE, "COD_UNID_ORCM_SOF_EXECT"
        )
        k_orgao_exec = _chave(chave_orgao, ano, empresa, orgao_exec)
        k_unidade_exec = _chave(chave_unidade, ano, empresa, orgao_exec, unidade_exec)
        k_funcao = _chave(
            chave_funcao,
            ano,
            _codigo_obrigatorio(r.cod_fcao_govr, TipoCodigo.FUNCAO, "COD_FCAO_GOVR"),
        )
        k_subfuncao = _chave(
            chave_subfuncao,
            ano,
            _codigo_obrigatorio(r.cod_sub_fcao_govr, TipoCodigo.SUBFUNCAO, "COD_SUB_FCAO_GOVR"),
        )
        k_programa = _chave(
            chave_programa,
            ano,
            _codigo_obrigatorio(r.cod_pgm_govr, TipoCodigo.PROGRAMA, "COD_PGM_GOVR"),
        )
        k_acao = _chave(
            chave_projeto_atividade,
            ano,
            _codigo_obrigatorio(
                r.cod_proj_atvd_sof_p, TipoCodigo.PROJETO_ATIVIDADE, "COD_PROJ_ATVD_SOF_P"
            ),
        )
        conta = _conta(r.cod_cta_desp, "COD_CTA_DESP")
        k_natureza = None if conta is None else _chave(chave_natureza_despesa, ano, conta)
        fonte = _fonte(r.cod_font_rec, "COD_FONT_REC")
        fonte_exec = _fonte(r.cod_font_rec_exec, "COD_FONT_REC_EXEC")
        k_fonte = None if fonte is None else _chave(chave_fonte_recurso, ano, fonte)
        k_fonte_exec = None if fonte_exec is None else _chave(chave_fonte_recurso, ano, fonte_exec)

        empenho = _real(
            k_empenho,
            {
                "cod_idt_empenho_sof": r.cod_idt_eph,
                "cod_tipo_empenho_sof": _texto(r.cod_tip_eph_sof, 5, "COD_TIP_EPH_SOF"),
                "cod_tipo_documento": _texto(r.cod_tip_doc, 5, "COD_TIP_DOC"),
                "cod_idt_modalidade_licitacao": r.cod_idt_modl_lici,
                "cod_modalidade_licitacao_sof": r.cod_modl_lici_sof,
                "desc_modalidade_licitacao": _texto(r.txt_modl_lici, 120, "TXT_MODL_LICI"),
                "data_emissao": _data_iso(r.dt_eph, "DT_EPH"),
                "cod_processo": _texto(r.cod_nro_pcss_sof, 80, "COD_NRO_PCSS_SOF"),
                "processo_sof": _processo(r.processo_sof, "PROCESSO_SOF"),
                "objeto": _texto(r.txt_obs_eph, None, "TXT_OBS_EPH"),
                "fonte_recurso_texto": _texto(r.txt_font_rec, 255, "TXT_FONT_REC"),
                "cod_car": _texto(r.cod_car, 40, "COD_CAR"),
                "desc_car": _texto(r.desc_car, 255, "DESC_CAR"),
                "fonte_relatorio": _texto(r.fonte_relatorio, 60, "FONTE_RELATORIO"),
                "eixo_tematico": _texto(r.eixo_tematico, 150, "EIXO_TEMATICO"),
                "dotacao_formatada": _texto(r.txt_dotacao_fmt, 80, "TXT_DOTACAO_FMT"),
                "dotacao_formatada_resumida": _texto(
                    r.dotacao_formatada_resumida, 80, "DOTACAO_FORMATADA_RESUMIDA"
                ),
                "dotacao_origem": _texto(r.dotacao_origem, 80, "DOTACAO_ORIGEM"),
                "dotacao_resumida": _texto(r.dotacao_resumida, 80, "DOTACAO_RESUMIDA"),
                "criado_na_origem_em": _data_hora_iso(r.criado_em, fuso, "CRIADO_EM"),
                "atualizado_na_origem_em": _data_hora_iso(r.atualizado_em, fuso, "ATUALIZADO_EM"),
            },
        )
        membros = [
            *_inferidos(
                k_credor,
                k_orgao_exec,
                k_unidade_exec,
                k_funcao,
                k_subfuncao,
                k_programa,
                k_acao,
                k_natureza,
                k_fonte,
                k_fonte_exec,
            ),
            empenho,
        ]
        linha = FEmpenhoSnapshotMensal(
            sk_empenho=k_empenho,
            ano_referencia=ano,
            mes_referencia=competencia.mes,
            data_competencia=competencia.inicio,
            hash_registro=hash_registro(dict(registro)),
            sk_credor=k_credor,
            sk_orgao_executor=k_orgao_exec,
            sk_unidade_executora=k_unidade_exec,
            sk_funcao=k_funcao,
            sk_subfuncao=k_subfuncao,
            sk_programa=k_programa,
            sk_projeto_atividade=k_acao,
            sk_natureza_despesa=k_natureza,
            sk_fonte_recurso=k_fonte,
            sk_fonte_recurso_exec=k_fonte_exec,
            nk_dotacao_origem=_texto(r.dotacao_origem, 240, "DOTACAO_ORIGEM"),
            val_total_empenhado=_monetario(r.val_tot_eph, "VAL_TOT_EPH"),
            val_anulado_empenho=_monetario(r.val_tot_canc_eph, "VAL_TOT_CANC_EPH"),
            val_liquidado=_monetario(r.val_tot_lqdc_eph, "VAL_TOT_LQDC_EPH"),
            val_pago_exercicio=_monetario(r.val_tot_pago_eph, "VAL_TOT_PAGO_EPH"),
            val_a_liquidar=_monetario(r.val_tot_a_liq_eph, "VAL_TOT_A_LIQ_EPH"),
            val_a_pagar=_monetario(r.val_tot_a_pag_eph, "VAL_TOT_A_PAG_EPH"),
        )
        return _Saida(linhas=[linha], membros=membros)


class TransformadorLiquidacoesPainel(_TransformadorPainel[FLiquidacao]):
    """``PAINEL_LIQUIDACOES`` (``gestao_orcamentaria_liquidacoes``) → ``f_liquidacao``.

    Entrada: ``RegistroLiquidacaoPainel``. Uma ``FLiquidacao`` por registro. ``cod_liquidacao`` e
    ``cod_idt_eph_mvto`` vêm de ``COD_IDT_EPH_MVTO`` e ``ano_liquidacao`` do ano de
    ``DT_MVTO_EPH`` (ou, sem a data, do ano da competência). O credor vem de
    ``COD_CPF_CNPJ_SOF`` (``parsers.documento``) e o órgão e a unidade, de ``ORGAOUNIDADE`` e
    ``ORGUNEXECUTORA`` (``parsers.orgao_unidade``, gravados como ``"78.10"``).

    Regra de ``sk_empenho`` (Ajuste 2), com ano e código lidos de ``ANO_EPH`` e ``COD_EPH`` e a
    empresa de ``contexto.cod_empresa_escopo`` (o arquivo só traz o id interno ``COD_IDT_EMP_SOF``):

    1. ``ANO_EPH`` e ``COD_EPH`` válidos → ``sk_empenho = chave_empenho(ANO_EPH,
       contexto.cod_empresa_escopo, COD_EPH)`` e o empenho entra em ``membros`` com
       ``inferido=True``, com a empresa do **mesmo** ano de ``ANO_EPH``. Exemplo: uma liquidação
       de 2024 carregada em 2026 infere o empenho com a ``d_empresa`` de 2024.
    2. ``ANO_EPH`` ou ``COD_EPH`` ausente (``None`` ou ``""``) → ``sk_empenho = None`` (gravado
       -1), sem rejeitar a linha.
    3. Valor presente e inválido (não inteiro, ``COD_EPH <= 0`` — por exemplo ``COD_EPH = 0`` —,
       ``ANO_EPH`` fora de 2000 a 2100) → a linha vai para ``rejeitados``
       (``CHAVE_NATURAL_INVALIDA``), não para -1.
    4. ``ano_empenho`` e ``cod_empenho_origem`` guardam ``ANO_EPH`` e ``COD_EPH`` mesmo com
       ``sk_empenho = None``.

    Os dois campos são lidos do registro bruto **antes** do modelo: ``RegistroLiquidacaoPainel``
    os declara como ``int | str | None`` (padrão ``None``), e um fracionário (que o modelo
    recusaria com ``VALIDACAO_SCHEMA``) também é valor presente e inválido da regra 3. Outros
    membros: o credor, inferido (``d_credor``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PAINEL_LIQUIDACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_liquidacao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FLiquidacao,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {Dimensao.EMPRESA, Dimensao.EMPENHO, Dimensao.CREDOR}
    )
    TABELA_REJEICAO: ClassVar[str] = "f_liquidacao"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("COD_IDT_EPH_MVTO", "ANO_EPH", "COD_EPH")
    ORDINAL_POR_CARGA: ClassVar[bool] = True

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FLiquidacao]:
        regra = _regra_sk_empenho(
            _valor_bruto_do_empenho(registro.get("ANO_EPH"), "ANO_EPH"),
            _valor_bruto_do_empenho(registro.get("COD_EPH"), "COD_EPH"),
            pagina.empresa,
        )
        r = _validar_registro(RegistroLiquidacaoPainel, registro)
        documento = _documento(r.cod_cpf_cnpj_sof, "COD_CPF_CNPJ_SOF")
        k_credor = None if documento is None else _chave(chave_credor, documento)
        data_movimento = _data(r.dt_mvto_eph, "DT_MVTO_EPH")
        ano_liquidacao = (
            data_movimento.year if data_movimento is not None else _competencia(contexto).ano
        )
        origem = _normalizar(parsers.orgao_unidade, r.orgaounidade, "ORGAOUNIDADE")
        executora = _normalizar(parsers.orgao_unidade, r.orgunexecutora, "ORGUNEXECUTORA")
        fuso = pagina.fuso

        linha = FLiquidacao(
            sk_empenho=regra.chave,
            sk_credor=k_credor,
            ordinal_registro=ordinal,
            cod_liquidacao=r.cod_idt_eph_mvto,
            cod_idt_eph_mvto=r.cod_idt_eph_mvto,
            cod_nlp=r.cod_nlp,
            cod_nlp_canc=r.cod_nlp_canc,
            ano_empenho=regra.ano,
            cod_empenho_origem=regra.codigo,
            ano_liquidacao=ano_liquidacao,
            data_movimento=data_movimento,
            data_inicio_realizacao=_data(r.dt_inic_rlzc_lqdc, "DT_INIC_RLZC_LQDC"),
            data_fim_realizacao=_data(r.dt_fim_rlzc_lqdc, "DT_FIM_RLZC_LQDC"),
            data_previsao_pagamento=_data(r.dt_prev_pgto, "DT_PREV_PGTO"),
            data_pagamento=_data(r.dt_pgto, "DT_PGTO"),
            cod_processo_liquidacao=_texto(r.cod_nro_pcss_sof, 80, "COD_NRO_PCSS_SOF"),
            processo_sof=_processo(r.processo_sof, "PROCESSO_SOF"),
            cod_processo_ne=_texto(r.cod_nro_pcss_sof_ne, 80, "COD_NRO_PCSS_SOF_NE"),
            processo_sof_ne=_processo(r.processo_sof_ne, "PROCESSO_SOF_NE"),
            orgao_unidade_origem=None if origem is None else ".".join(origem),
            orgao_unidade_executora=None if executora is None else ".".join(executora),
            cod_receita_sof=r.cod_rec_sof,
            cod_conta_despesa=_conta(r.cod_cta_desp, "COD_CTA_DESP"),
            cod_subelemento_despesa=_inteiro(r.cod_sub_elem_desp, "COD_SUB_ELEM_DESP"),
            txt_descricao_doc_liquidado=_texto(r.txt_dcr_doc_lqdd, None, "TXT_DCR_DOC_LQDD"),
            ind_b3=_texto(r.b3, 1, "B3"),
            ind_b2=_texto(r.b2, 1, "B2"),
            val_transacao=_monetario(r.val_mvto_eph, "VAL_MVTO_EPH"),
            val_estorno_movimento=_monetario(r.val_estn_mvto, "VAL_ESTN_MVTO"),
            vl_inss=_monetario(r.vl_inss, "VL_INSS"),
            vl_irrf=_monetario(r.vl_irrf, "VL_IRRF"),
            vl_iss=_monetario(r.vl_iss, "VL_ISS"),
            vl_outros=_monetario(r.vl_outros, "VL_OUTROS"),
            vl_liquido=_monetario(r.vl_liquido, "VL_LIQUIDO"),
            vl_liquido_canc=_monetario(r.vl_liquido_canc, "VL_LIQUIDO_CANC"),
            valor_bruto_canc=_monetario(r.valor_bruto_canc, "VALOR_BRUTO_CANC"),
            codigo_retencao_ir=_inteiro(r.codigo_retencao_ir, "CODIGO_RETENCAO_IR"),
            descricao_retencao_ir=_texto(r.descricao_retencao_ir, 150, "DESCRICAO_RETENCAO_IR"),
            numero_lancamento_ir=_inteiro(r.numero_lancamento_ir, "NUMERO_LANCAMENTO_IR"),
            ano_lancamento_ir=_inteiro(r.ano_lancamento_ir, "ANO_LANCAMENTO_IR"),
            numero_guia_ir=_inteiro(r.numero_guia_ir, "NUMERO_GUIA_IR"),
            ano_guia_ir=_inteiro(r.ano_guia_ir, "ANO_GUIA_IR"),
            codigo_motivo_isencao_ir=_inteiro(
                r.codigo_motivo_isencao_ir, "CODIGO_MOTIVO_ISENCAO_IR"
            ),
            texto_motivo_isencao_ir=_texto(
                r.texto_motivo_isencao_ir, 150, "TEXTO_MOTIVO_ISENCAO_IR"
            ),
            cod_idt_operador=_texto(r.cod_idt_opea, 30, "COD_IDT_OPEA"),
            atualizado_por=_texto(r.atualizado_por, 60, "ATUALIZADO_POR"),
            atualizado_na_origem_em=_data_hora(r.atualizado_em, fuso, "ATUALIZADO_EM"),
            hash_registro=hash_registro(dict(registro)),
        )
        return _Saida(linhas=[linha], membros=_inferidos(regra.chave, k_credor))


# ---------------------------------------------------------------------------------------------
# API-SOF: fatos
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _PaginaFiltros:
    """Página de ``despesas`` e ``despesasCredor``: competência e chaves dos filtros."""

    competencia: Competencia
    filtros: _Filtros


class TransformadorDespesasSof(_TransformadorBase[FDespesaSofSnapshot, _PaginaFiltros]):
    """``despesas`` → ``f_despesa_sof_snapshot``.

    Entrada: ``RegistroDespesaSof`` (só valores; o item não traz código). Uma
    ``FDespesaSofSnapshot`` por item, com ``ordinal_registro`` = posição do item na página, a
    partir de 1. ``ano_dotacao``, ``mes_dotacao`` e ``data_competencia`` vêm de
    ``contexto.competencia`` ou dos parâmetros ``anoDotacao`` e ``mesDotacao`` (o mês é o
    acumulado).

    As ``sk_*`` vêm dos filtros da requisição em ``contexto.parametros`` (``codEmpresa``,
    ``codOrgao``, ``codUnidade``, ``codFuncao``, ``codSubFuncao``, ``codPrograma``,
    ``codProjetoAtividade``, ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento``,
    ``codFonteRecurso``). Dimensão **fora do filtro** é ``None`` e grava ``NULL`` (não -1). Como a
    chave de grupo, modalidade e elemento aninha a hierarquia, ``codGrupo`` só gera
    ``sk_grupo_despesa`` com ``codCategoria`` presente, e assim por diante. Um filtro presente e
    inválido rejeita a página inteira (``CHAVE_NATURAL_INVALIDA``).

    Membros: as dimensões dos filtros, inferidas. ``chave_comum_sof`` segue o formato de
    ``docs/contratos.md`` e só é preenchida quando todos os seus componentes estão nos filtros.
    Os itens não têm identidade própria, então nenhum é rejeitado por chave, só por valor.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.DESPESAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_despesa_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FDespesaSofSnapshot,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | frozenset(
            {
                Dimensao.CATEGORIA_DESPESA,
                Dimensao.GRUPO_DESPESA,
                Dimensao.MODALIDADE,
                Dimensao.ELEMENTO,
                Dimensao.FONTE_RECURSO,
            }
        )
    )
    TABELA_REJEICAO: ClassVar[str] = "f_despesa_sof_snapshot"

    def _preparar(self, contexto: ContextoTransformacao) -> _PaginaFiltros:
        competencia = _competencia_parametros(contexto, "anoDotacao", "mesDotacao")
        filtros = _filtros_da_requisicao(contexto, competencia.ano, com_subelemento_e_item=False)
        return _PaginaFiltros(competencia=competencia, filtros=filtros)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _PaginaFiltros,
        ordinal: int,
    ) -> _Saida[FDespesaSofSnapshot]:
        r = _validar_registro(RegistroDespesaSof, registro)
        competencia, chaves = pagina.competencia, pagina.filtros.chaves
        linha = FDespesaSofSnapshot(
            ordinal_registro=ordinal,
            ano_dotacao=competencia.ano,
            mes_dotacao=competencia.mes,
            data_competencia=competencia.inicio,
            hash_registro=hash_registro(dict(registro)),
            chave_comum_sof=pagina.filtros.chave_comum_sof,
            **chaves,
            val_orcado_inicial=_monetario(r.val_orcado_inicial, "valOrcadoInicial"),
            val_suplementado=_monetario(r.val_suplementado, "valSuplementado"),
            val_reduzido=_monetario(r.val_reduzido, "valReduzido"),
            val_orcado_atualizado=_monetario(r.val_orcado_atualizado, "valOrcadoAtualizado"),
            val_congelado=_monetario(r.val_congelado, "valCongelado"),
            val_descongelado=_monetario(r.val_descongelado, "valDescongelado"),
            val_disponivel=_monetario(r.val_disponivel, "valDisponivel"),
            val_reservado=_monetario(r.val_reservado, "valReservado"),
            val_cancelado_reserva=_monetario(r.val_cancelado_reserva, "valCanceladoReserva"),
            val_reservado_liquido=_monetario(r.val_reservado_liquido, "valReservadoLiquido"),
            val_empenhado=_monetario(r.val_empenhado, "valEmpenhado"),
            val_anulado_empenho=_monetario(r.val_anulado_empenho, "valAnuladoEmpenho"),
            val_empenhado_liquido=_monetario(r.val_empenhado_liquido, "valEmpenhadoLiquido"),
            val_liquidado=_monetario(r.val_liquidado, "valLiquidado"),
            val_pago_exercicio=_monetario(r.val_pago_exercicio, "valPagoExercicio"),
            val_pago_restos=_monetario(r.val_pago_restos, "valPagoRestos"),
        )
        return _Saida(linhas=[linha], membros=_inferidos(*chaves.values()))


class TransformadorEmpenhosSof(_TransformadorBase[FEmpenhoSnapshotMensal, _Pagina]):
    """``empenhos`` → ``f_empenho_snapshot_mensal``.

    Entrada: ``RegistroEmpenhoSof``. A competência (``ano_referencia``, ``mes_referencia`` e
    ``data_competencia``) vem de ``contexto.competencia`` ou dos parâmetros ``anoEmpenho`` e
    ``mesEmpenho`` (o mês é o acumulado, então os valores não se somam entre competências).

    Linhas: uma ``FEmpenhoSnapshotMensal`` por item, com
    ``sk_empenho = chave_empenho(anoEmpenho, codEmpresa, codEmpenho)`` (o grão do fato,
    obrigatória): ausência ou valor inválido em qualquer um dos três **rejeita** o item. Credor de
    ``numCpfCnpj`` (``parsers.documento``). Órgão, unidade, função (``codFuncao``), programa,
    subfunção, projeto/atividade, natureza da despesa e fonte vêm do item; qualquer dimensão cujo
    código esteja ausente fica ``None`` (gravada como ``-1`` no banco). A conta da natureza é
    montada a partir de ``codCategoria``, ``codGrupo``, ``codModalidade`` e ``codElemento`` no
    formato canônico de 8 dígitos (``CGMMEE00``, igual ao PAINEL); ``sk_subelemento`` da natureza
    fica ``-1`` porque a API-SOF trunca ``codSubElemento`` na resposta de ``/empenhos``.

    Membros:
      - ``d_empenho``, real (``cod_processo``, ``processo_sof``, ``num_reserva`` e a data do
        empenho), que completa o que uma liquidação tenha inferido.
      - ``d_natureza_despesa``, real (com ``cod_cta_desp_sof`` e ``sk_categoria_despesa`` a
        ``sk_elemento``), quando os quatro níveis da natureza estão presentes.
      - ``d_credor``, inferido. Estrutura, funcional (incluindo ``d_funcao``), hierarquia da
        natureza (categoria a elemento) e fonte de recurso, inferidas.

    Regra adotada: ``fk_fem_empenho_ano`` exige ``ano_referencia == ano_empenho``, então um item
    de outro ano é rejeitado (``REGRA_NEGOCIO``). O item de despesa fica fora até
    ``parsers.item_despesa`` ter a forma canônica confirmada.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.EMPENHOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_empenho_snapshot_mensal"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FEmpenhoSnapshotMensal,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | _NATUREZA
        | frozenset({Dimensao.FONTE_RECURSO, Dimensao.CREDOR, Dimensao.EMPENHO})
    )
    TABELA_REJEICAO: ClassVar[str] = "f_empenho_snapshot_mensal"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("anoEmpenho", "codEmpresa", "codEmpenho")

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        base = _pagina_basica(contexto)
        competencia = _competencia_parametros(contexto, "anoEmpenho", "mesEmpenho")
        return _Pagina(
            empresa=base.empresa, fuso=base.fuso, competencia=competencia, ano=competencia.ano
        )

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FEmpenhoSnapshotMensal]:
        r = _validar_registro(RegistroEmpenhoSof, registro)
        competencia = _competencia_parametros(contexto, "anoEmpenho", "mesEmpenho")
        ano = competencia.ano
        empresa = _codigo_obrigatorio(r.cod_empresa, TipoCodigo.EMPRESA, "codEmpresa")
        ano_empenho = _inteiro_chave_obrigatorio(r.ano_empenho, "anoEmpenho")
        cod_empenho = _inteiro_chave_obrigatorio(r.cod_empenho, "codEmpenho")
        k_empenho = _chave(chave_empenho, ano_empenho, empresa, cod_empenho)
        if ano_empenho != ano:
            raise _Rejeicao(
                CategoriaErro.REGRA_NEGOCIO,
                f"anoEmpenho {ano_empenho} difere do ano da competência {ano} "
                "(fk_fem_empenho_ano).",
            )
        documento = _documento(r.num_cpf_cnpj, "numCpfCnpj")
        k_credor = None if documento is None else _chave(chave_credor, documento)
        orgao = _codigo(r.cod_orgao, TipoCodigo.ORGAO, "codOrgao")
        unidade = _codigo(r.cod_unidade, TipoCodigo.UNIDADE, "codUnidade")
        funcao = _codigo(r.cod_funcao, TipoCodigo.FUNCAO, "codFuncao")
        programa = _codigo(r.cod_programa, TipoCodigo.PROGRAMA, "codPrograma")
        subfuncao = _codigo(r.cod_sub_funcao, TipoCodigo.SUBFUNCAO, "codSubFuncao")
        acao = _codigo(r.cod_projeto_atividade, TipoCodigo.PROJETO_ATIVIDADE, "codProjetoAtividade")
        categoria = _codigo(r.cod_categoria, TipoCodigo.CATEGORIA, "codCategoria")
        grupo = _codigo(r.cod_grupo, TipoCodigo.GRUPO, "codGrupo")
        modalidade = _codigo(r.cod_modalidade, TipoCodigo.MODALIDADE, "codModalidade")
        elemento = _codigo(r.cod_elemento, TipoCodigo.ELEMENTO, "codElemento")
        fonte = _fonte(r.cod_fonte_recurso, "codFonteRecurso")

        k_orgao = None if orgao is None else _chave(chave_orgao, ano, empresa, orgao)
        k_unidade = (
            None
            if orgao is None or unidade is None
            else _chave(chave_unidade, ano, empresa, orgao, unidade)
        )
        k_funcao = None if funcao is None else _chave(chave_funcao, ano, funcao)
        k_programa = None if programa is None else _chave(chave_programa, ano, programa)
        k_subfuncao = None if subfuncao is None else _chave(chave_subfuncao, ano, subfuncao)
        k_acao = None if acao is None else _chave(chave_projeto_atividade, ano, acao)
        k_categoria = None if categoria is None else _chave(chave_categoria_despesa, ano, categoria)
        k_grupo = (
            None
            if categoria is None or grupo is None
            else _chave(chave_grupo_despesa, ano, categoria, grupo)
        )
        k_modalidade = (
            None
            if categoria is None or grupo is None or modalidade is None
            else _chave(chave_modalidade, ano, categoria, grupo, modalidade)
        )
        k_elemento = (
            None
            if categoria is None or grupo is None or modalidade is None or elemento is None
            else _chave(chave_elemento, ano, categoria, grupo, modalidade, elemento)
        )
        k_natureza: ChaveNatural | None = None
        membro_natureza: MembroDimensao | None = None
        if (
            categoria is not None
            and grupo is not None
            and modalidade is not None
            and elemento is not None
            and k_categoria is not None
            and k_grupo is not None
            and k_modalidade is not None
            and k_elemento is not None
        ):
            prefixo_conta = f"{categoria}{grupo}{modalidade}{elemento}"
            conta = f"{prefixo_conta}00" if len(prefixo_conta) == 6 else prefixo_conta[:8]
            k_natureza = _chave(chave_natureza_despesa, ano, conta)
            membro_natureza = _real(
                k_natureza,
                {
                    "cod_cta_desp_sof": conta,
                    "sk_categoria_despesa": k_categoria,
                    "sk_grupo_despesa": k_grupo,
                    "sk_modalidade": k_modalidade,
                    "sk_elemento": k_elemento,
                },
            )
        k_fonte = None if fonte is None else _chave(chave_fonte_recurso, ano, fonte)

        empenho = _real(
            k_empenho,
            {
                "cod_processo": _texto(r.cod_processo, 80, "codProcesso"),
                "processo_sof": _processo(r.cod_processo, "codProcesso"),
                "num_reserva": _inteiro(r.num_reserva, "numReserva"),
                "data_emissao": _data_iso(r.dat_empenho, "datEmpenho"),
            },
        )
        membros = [
            *_inferidos(k_credor, k_orgao, k_unidade, k_funcao, k_programa, k_subfuncao, k_acao),
            *_inferidos(k_categoria, k_grupo, k_modalidade, k_elemento, k_fonte),
            empenho,
        ]
        if membro_natureza is not None:
            membros.append(membro_natureza)
        linha = FEmpenhoSnapshotMensal(
            sk_empenho=k_empenho,
            ano_referencia=ano,
            mes_referencia=competencia.mes,
            data_competencia=competencia.inicio,
            hash_registro=hash_registro(dict(registro)),
            sk_credor=k_credor,
            sk_orgao=k_orgao,
            sk_unidade=k_unidade,
            sk_funcao=k_funcao,
            sk_subfuncao=k_subfuncao,
            sk_programa=k_programa,
            sk_projeto_atividade=k_acao,
            sk_natureza_despesa=k_natureza,
            sk_fonte_recurso=k_fonte,
            val_total_empenhado=_monetario(r.val_total_empenhado, "valTotalEmpenhado"),
            val_anulado_empenho=_monetario(r.val_anulado_empenho, "valAnuladoEmpenho"),
            val_empenhado_liquido=_monetario(r.val_empenhado_liquido, "valEmpenhadoLiquido"),
            val_liquidado=_monetario(r.val_liquidado, "valLiquidado"),
            val_liquidado_restos=_monetario(r.val_liquidado_restos, "valLiquidadoRestos"),
            val_pago_exercicio=_monetario(r.val_pago_exercicio, "valPagoExercicio"),
            val_pago_restos=_monetario(r.val_pago_restos, "valPagoRestos"),
        )
        return _Saida(linhas=[linha], membros=membros)


class TransformadorContratosSof(_TransformadorBase[FContratoSnapshot | FContratoEvento, _Pagina]):
    """``contratos`` → ``f_contrato_snapshot`` e ``f_contrato_evento``.

    Entrada: ``RegistroContratoSof``. O contrato é
    ``sk_contrato = chave_contrato(anoContrato, codEmpresa, codContrato)`` (obrigatória nas duas
    tabelas): ausência ou valor inválido em qualquer um dos três **rejeita** o item.

    Linhas:
      - ``FContratoSnapshot``: os valores do item (``valPrincipal``, ``valAditamentos`` e os
        demais) e ``cod_evento_sof`` de ``codEvento``. ``data_referencia`` é
        ``contexto.data_extracao`` (a data da carga, informada pelo pipeline); sem ela vale o
        ``DEFAULT CURRENT_DATE`` do banco. ``ordinal_registro`` é a posição do item na carga
        (``contexto.offset_ordinal`` + posição na página), única no UNIQUE por ``id_carga``.
      - ``FContratoEvento``: para o item com ``codEvento``. Regra adotada (a definição final está
        em aberto): ``nk_evento = "SOF|<codEvento>"`` e ``tipo_evento = EVENTO_SOF``; um evento
        repetido na página sai uma vez.

    Membros: ``d_contrato``, real, com os atributos do contrato e as ``sk_*`` do membro: empresa
    (``chave_empresa(anoContrato, codEmpresa)``) e órgão (``chave_orgao(anoContrato, ...)``), do
    mesmo ano do contrato, e o tipo (``chave_tipo_contrato(codTipoContratacao)``). Empresa e órgão
    inferidos; ``d_tipo_contrato`` real quando o item traz ``txtTipoContratacao``, senão inferido.
    Categoria e origem do contrato não existem na fonte (ficam -1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CONTRATOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset(
        {"f_contrato_snapshot", "f_contrato_evento"}
    )
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FContratoSnapshot,
        FContratoEvento,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {
            Dimensao.EMPRESA,
            Dimensao.ORGAO,
            Dimensao.CONTRATO,
            Dimensao.TIPO_CONTRATO,
        }
    )
    TABELA_REJEICAO: ClassVar[str] = "f_contrato_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = (
        "anoContrato",
        "codEmpresa",
        "codContrato",
        "codEvento",
    )
    ORDINAL_POR_CARGA: ClassVar[bool] = True

    def transformar(
        self,
        registros: Sequence[Mapping[str, ValorJson]],
        contexto: ContextoTransformacao,
    ) -> ResultadoTransformacao[FContratoSnapshot | FContratoEvento]:
        """Transforma a página e descarta eventos repetidos nela (ver a classe)."""
        resultado = super().transformar(registros, contexto)
        eventos: set[tuple[ChaveNatural, str]] = set()
        linhas: list[FContratoSnapshot | FContratoEvento] = []
        for linha in resultado.linhas:
            if isinstance(linha, FContratoEvento):
                if (linha.sk_contrato, linha.nk_evento) in eventos:
                    continue
                eventos.add((linha.sk_contrato, linha.nk_evento))
            linhas.append(linha)
        return ResultadoTransformacao[FContratoSnapshot | FContratoEvento](
            membros=resultado.membros,
            linhas=linhas,
            rejeitados=resultado.rejeitados,
            avisos=resultado.avisos,
        )

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        return _pagina_basica(contexto)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FContratoSnapshot | FContratoEvento]:
        r = _validar_registro(RegistroContratoSof, registro)
        empresa = _codigo_obrigatorio(r.cod_empresa, TipoCodigo.EMPRESA, "codEmpresa")
        ano = _inteiro_chave_obrigatorio(r.ano_contrato, "anoContrato")
        cod_contrato = _inteiro_chave_obrigatorio(r.cod_contrato, "codContrato")
        k_contrato = _chave(chave_contrato, ano, empresa, cod_contrato)
        k_empresa = _chave(chave_empresa, ano, empresa)
        orgao = _codigo(r.cod_orgao, TipoCodigo.ORGAO, "codOrgao")
        k_orgao = None if orgao is None else _chave(chave_orgao, ano, empresa, orgao)
        cod_tipo = _texto(r.cod_tipo_contratacao, 60, "codTipoContratacao")
        k_tipo = None if cod_tipo is None else _chave(chave_tipo_contrato, cod_tipo)
        desc_tipo = _texto(r.txt_tipo_contratacao, 255, "txtTipoContratacao")
        cod_evento = _inteiro(r.cod_evento, "codEvento")

        contrato = _real(
            k_contrato,
            {
                "ano_contrato": ano,
                "cod_contrato_sof": cod_contrato,
                "numero_original_contrato": _texto(
                    r.num_original_contrato, 100, "numOriginalContrato"
                ),
                "cod_processo": _texto(r.cod_processo, 80, "codProcesso"),
                "processo_sof": _processo(r.cod_processo, "codProcesso"),
                "objeto": _texto(r.txt_objeto_contrato, None, "txtObjetoContrato"),
                "data_assinatura": _data_iso(r.dat_assinatura_contrato, "datAssinaturaContrato"),
                "data_publicacao": _data_iso(r.dat_publicacao_contrato, "datPublicacaoContrato"),
                "data_fim_vigencia": _data_iso(r.dat_vigencia, "datVigencia"),
                "cod_modalidade_licitacao": _texto(r.cod_modalidade, 20, "codModalidade"),
                "desc_modalidade_licitacao": _texto(
                    r.txt_descricao_modalidade, 255, "txtDescricaoModalidade"
                ),
                "sk_empresa": k_empresa,
                "sk_orgao": k_orgao,
                "sk_tipo_contrato": k_tipo,
            },
        )
        membros = [*_inferidos(k_empresa, k_orgao), contrato]
        if k_tipo is not None:
            membros.append(
                _inferidos(k_tipo)[0]
                if desc_tipo is None
                else _real(k_tipo, {"desc_tipo_contrato": desc_tipo})
            )
        h_registro = hash_registro(dict(registro))
        linhas: list[FContratoSnapshot | FContratoEvento] = [
            FContratoSnapshot(
                sk_contrato=k_contrato,
                ordinal_registro=ordinal,
                cod_evento_sof=cod_evento,
                data_referencia=contexto.data_extracao,
                hash_registro=h_registro,
                valor_principal=_monetario(r.val_principal, "valPrincipal"),
                valor_aditamentos=_monetario(r.val_aditamentos, "valAditamentos"),
                valor_reajustes=_monetario(r.val_reajustes, "valReajustes"),
                valor_anulacao=_monetario(r.val_anulacao, "valAnulacao"),
                valor_total_empenhado=_monetario(r.val_total_empenhado, "valTotalEmpenhado"),
                valor_anulado_empenho=_monetario(r.val_anulado_empenho, "valAnuladoEmpenho"),
                valor_empenhado_liquido=_monetario(r.val_empenhado_liquido, "valEmpenhadoLiquido"),
                valor_liquidado=_monetario(r.val_liquidado, "valLiquidado"),
                valor_pago=_monetario(r.val_pago, "valPago"),
            )
        ]
        if cod_evento is not None:
            linhas.append(
                FContratoEvento(
                    sk_contrato=k_contrato,
                    nk_evento=f"SOF|{cod_evento}",
                    cod_evento_sof=cod_evento,
                    tipo_evento=TipoEventoContrato.EVENTO_SOF,
                    hash_registro=h_registro,
                )
            )
        return _Saida(linhas=linhas, membros=membros)


class TransformadorDespesasCredorSof(_TransformadorBase[FDespesaCredorSofSnapshot, _PaginaFiltros]):
    """``despesasCredor`` → ``f_despesa_credor_sof_snapshot``.

    Entrada: ``RegistroDespesaCredorSof``. Uma ``FDespesaCredorSofSnapshot`` por item, com
    ``ordinal_registro`` = posição do item na página, a partir de 1. ``ano_exercicio``,
    ``mes_empenho`` e ``data_competencia`` vêm de ``contexto.competencia`` ou dos parâmetros
    ``anoExercicio`` e ``mesEmpenho``.

    ``sk_credor = chave_credor(parsers.documento(numCpfCnpj))``: documento ausente → ``None``,
    gravado -1 (``sk_credor`` é ``NOT NULL DEFAULT -1``); documento presente e inválido → o item
    é rejeitado. As demais ``sk_*`` vêm dos filtros em ``contexto.parametros`` (``codEmpresa``,
    ``codOrgao``, ``codUnidade``, ``codFuncao``, ``codSubFuncao``, ``codProjetoAtividade``,
    ``codPrograma``, ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento``,
    ``codSubElemento``, ``codItemDespesa``, ``codFonteRecurso``): dimensão fora do filtro é
    ``None`` e grava ``NULL``. A hierarquia da natureza exige o caminho completo dos filtros.

    Membros: ``d_credor`` e as dimensões dos filtros, inferidos.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.DESPESAS_CREDOR
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_despesa_credor_sof_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FDespesaCredorSofSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = (
        _ESTRUTURA
        | _FUNCIONAL
        | frozenset(
            {
                Dimensao.CATEGORIA_DESPESA,
                Dimensao.GRUPO_DESPESA,
                Dimensao.MODALIDADE,
                Dimensao.ELEMENTO,
                Dimensao.SUBELEMENTO,
                Dimensao.ITEM_DESPESA,
                Dimensao.FONTE_RECURSO,
                Dimensao.CREDOR,
            }
        )
    )
    TABELA_REJEICAO: ClassVar[str] = "f_despesa_credor_sof_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("numCpfCnpj",)

    def _preparar(self, contexto: ContextoTransformacao) -> _PaginaFiltros:
        competencia = _competencia_parametros(contexto, "anoExercicio", "mesEmpenho")
        filtros = _filtros_da_requisicao(contexto, competencia.ano, com_subelemento_e_item=True)
        return _PaginaFiltros(competencia=competencia, filtros=filtros)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _PaginaFiltros,
        ordinal: int,
    ) -> _Saida[FDespesaCredorSofSnapshot]:
        r = _validar_registro(RegistroDespesaCredorSof, registro)
        competencia, chaves = pagina.competencia, pagina.filtros.chaves
        documento = _documento(r.num_cpf_cnpj, "numCpfCnpj")
        k_credor = None if documento is None else _chave(chave_credor, documento)
        linha = FDespesaCredorSofSnapshot(
            ordinal_registro=ordinal,
            ano_exercicio=competencia.ano,
            mes_empenho=competencia.mes,
            data_competencia=competencia.inicio,
            sk_credor=k_credor,
            hash_registro=hash_registro(dict(registro)),
            chave_comum_sof=pagina.filtros.chave_comum_sof,
            **chaves,
            val_total_empenhado=_monetario(r.val_total_empenhado, "valTotalEmpenhado"),
            val_anulado_empenho=_monetario(r.val_anulado_empenho, "valAnuladoEmpenho"),
            val_liquidado=_monetario(r.val_liquidado, "valLiquidado"),
            val_liquidado_restos=_monetario(r.val_liquidado_restos, "valLiquidadoRestos"),
            val_empenhado_liquido=_monetario(r.val_empenhado_liquido, "valEmpenhadoLiquido"),
            val_pago_exercicio=_monetario(r.val_pago_exercicio, "valPagoExercicio"),
            val_pago_restos=_monetario(r.val_pago_restos, "valPagoRestos"),
        )
        return _Saida(linhas=[linha], membros=_inferidos(k_credor, *chaves.values()))


@dataclass(frozen=True)
class _PaginaLiquidacao:
    """Página de ``liquidacoes``: o empenho dos parâmetros, já com a regra do Ajuste 2."""

    empenho: _ChaveEmpenho


class TransformadorLiquidacoesSof(_TransformadorBase[FLiquidacao, _PaginaLiquidacao]):
    """``liquidacoes`` → ``f_liquidacao``.

    Entrada: ``RegistroLiquidacaoSof``. Os itens só trazem ``codLiquidacao``, ``anoLiquidacao``,
    ``datMovimento`` e ``valTransacao``, e uma requisição vale para um único empenho. Uma
    ``FLiquidacao`` por item (``cod_liquidacao``, ``ano_liquidacao``, ``data_movimento`` e
    ``val_transacao``); ``codLiquidacao`` e ``anoLiquidacao`` ausentes rejeitam o item.

    Regra de ``sk_empenho`` (Ajuste 2), com ano, código e empresa lidos de ``contexto.parametros``
    (``anoEmpenho``, ``codEmpenho`` e ``codEmpresa``; sem ``codEmpresa``, a do escopo), porque o
    item não os traz:

    1. Parâmetros válidos → ``sk_empenho = chave_empenho(anoEmpenho, codEmpresa, codEmpenho)`` e o
       empenho entra em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano de
       ``anoEmpenho``. Exemplo: ``anoEmpenho=2024`` carregado em 2026 infere o empenho com a
       ``d_empresa`` de 2024.
    2. ``anoEmpenho`` ou ``codEmpenho`` ausente de ``contexto.parametros`` (ou ``""``) →
       ``sk_empenho = None`` (gravado -1), sem rejeitar o item.
    3. Valor presente e inválido (texto não inteiro, ``codEmpenho <= 0``, ``anoEmpenho`` fora de
       2000 a 2100) → todos os itens da página vão para ``rejeitados`` (``CHAVE_NATURAL_INVALIDA``),
       não para -1.
    4. ``ano_empenho`` e ``cod_empenho_origem`` guardam ``anoEmpenho`` e ``codEmpenho`` mesmo com
       ``sk_empenho = None``.

    Não há credor no item: ``sk_credor = None`` (gravado -1).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.LIQUIDACOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_liquidacao"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (FLiquidacao,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.EMPRESA, Dimensao.EMPENHO})
    TABELA_REJEICAO: ClassVar[str] = "f_liquidacao"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("anoLiquidacao", "codLiquidacao")
    ORDINAL_POR_CARGA: ClassVar[bool] = True

    def _preparar(self, contexto: ContextoTransformacao) -> _PaginaLiquidacao:
        empresa = _parametro_codigo(contexto, "codEmpresa", TipoCodigo.EMPRESA)
        regra = _regra_sk_empenho(
            _parametro_inteiro(contexto, "anoEmpenho"),
            _parametro_inteiro(contexto, "codEmpenho"),
            empresa or _empresa_escopo(contexto),
        )
        return _PaginaLiquidacao(empenho=regra)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _PaginaLiquidacao,
        ordinal: int,
    ) -> _Saida[FLiquidacao]:
        r = _validar_registro(RegistroLiquidacaoSof, registro)
        cod_liquidacao = _inteiro_chave_obrigatorio(r.cod_liquidacao, "codLiquidacao")
        ano_liquidacao = _inteiro_chave_obrigatorio(r.ano_liquidacao, "anoLiquidacao")
        empenho = pagina.empenho
        linha = FLiquidacao(
            sk_empenho=empenho.chave,
            ordinal_registro=ordinal,
            cod_liquidacao=cod_liquidacao,
            ano_empenho=empenho.ano,
            cod_empenho_origem=empenho.codigo,
            ano_liquidacao=ano_liquidacao,
            data_movimento=_data(r.dat_movimento, "datMovimento"),
            val_transacao=_monetario(r.val_transacao, "valTransacao"),
            hash_registro=hash_registro(dict(registro)),
        )
        return _Saida(linhas=[linha], membros=_inferidos(empenho.chave))


class TransformadorMovimentosReceitaSof(_TransformadorBase[FMovimentoReceitaSnapshot, _Pagina]):
    """``movimentosReceita`` → ``f_movimento_receita_snapshot``.

    Entrada: ``RegistroMovimentoReceitaSof``. Uma ``FMovimentoReceitaSnapshot`` por item, com
    ``ordinal_registro`` = posição do item na página, a partir de 1. ``ano_exercicio`` e
    ``mes_ate_movimento`` vêm dos parâmetros ``anoExercicio`` e ``mesAteMovimento`` (receita
    acumulada até o mês; sem o parâmetro, valem o ano e o mês da competência).
    ``cod_movimento_receita`` (obrigatório) e ``desc_movimento_receita`` vêm de
    ``codMovimentoReceita`` e ``txtDescricaoMovimentoReceita``.

    ``sk_empresa`` e ``sk_conta_receita`` vêm dos filtros ``codEmpresa`` e ``codReceita``
    (``contexto.parametros``); filtro ausente é ``None`` e grava -1 (as duas colunas são
    ``NOT NULL DEFAULT -1``). Membros: ``d_empresa`` e ``d_conta_receita``, inferidos.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.MOVIMENTOS_RECEITA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_movimento_receita_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FMovimentoReceitaSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {Dimensao.EMPRESA, Dimensao.CONTA_RECEITA}
    )
    TABELA_REJEICAO: ClassVar[str] = "f_movimento_receita_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codMovimentoReceita",)

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        base = _pagina_basica(contexto)
        ano = _ano_parametro(contexto, "anoExercicio")
        mes = _parametro_inteiro(contexto, "mesAteMovimento")
        if mes is None and contexto.competencia is not None:
            mes = contexto.competencia.mes
        if mes is not None and not 1 <= mes <= 12:
            raise _Rejeicao(
                CategoriaErro.CHAVE_NATURAL_INVALIDA, f"parâmetro mesAteMovimento inválido: {mes}."
            )
        empresa = _parametro_codigo(contexto, "codEmpresa", TipoCodigo.EMPRESA)
        receita = _parametro(contexto, "codReceita")
        chaves: dict[str, ChaveNatural] = {}
        if empresa is not None:
            chaves["sk_empresa"] = _chave(chave_empresa, ano, empresa)
        if receita is not None:
            chaves["sk_conta_receita"] = _chave(chave_conta_receita, ano, receita)
        return _Pagina(
            empresa=base.empresa, fuso=base.fuso, ano=ano, chaves=chaves, inteiros={"mes": mes}
        )

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FMovimentoReceitaSnapshot]:
        r = _validar_registro(RegistroMovimentoReceitaSof, registro)
        codigo = _texto(r.cod_movimento_receita, 30, "codMovimentoReceita")
        if codigo is None:
            raise _ausente("codMovimentoReceita")
        ano, mes = pagina.ano, pagina.inteiros.get("mes")
        if ano is None:  # pragma: no cover - _preparar sempre define o ano
            raise ErroIntegridadeInterna("página de movimentos de receita sem exercício.")
        linha = FMovimentoReceitaSnapshot(
            ordinal_registro=ordinal,
            ano_exercicio=ano,
            mes_ate_movimento=mes,
            data_competencia=None if mes is None else date(ano, mes, 1),
            cod_movimento_receita=codigo,
            desc_movimento_receita=_texto(
                r.txt_descricao_movimento_receita, 255, "txtDescricaoMovimentoReceita"
            ),
            val_orcado_inicial=_monetario(r.val_orcado_inicial, "valOrcadoInicial"),
            val_realizado=_monetario(r.val_realizado, "valRealizado"),
            hash_registro=hash_registro(dict(registro)),
            **pagina.chaves,
        )
        return _Saida(linhas=[linha], membros=_inferidos(*pagina.chaves.values()))


class TransformadorCompromissosPagarSof(_TransformadorBase[FCompromissoPagarSnapshot, _Pagina]):
    """``compromissosPagar`` → ``f_compromisso_pagar_snapshot``.

    Entrada: ``RegistroCompromissoPagarSof``. Uma ``FCompromissoPagarSnapshot`` por item, com
    ``sk_compromisso = chave_compromisso_pagar(anoEmpenho, codigoEmpresa, numeroEmpenho,
    numero_documento=numeroDocumento, ano_nlp=anoNLP, nr_nlp=nrNLP)`` (o grão do fato,
    obrigatória) e ``val_documento``, ``val_cancelado`` e ``val_pago`` (texto, por
    ``parsers.valor_monetario``). ``codigoEmpresa`` é inteiro na fonte e vira 2 dígitos (sem ele,
    vale a empresa do escopo). ``ordinal_registro`` é a posição do item na carga
    (``contexto.offset_ordinal`` + posição na página), único no UNIQUE por ``id_carga``.

    Empenho do compromisso (Ajuste 2), com o mesmo construtor das liquidações e os valores
    ``anoEmpenho``, ``numeroEmpenho`` e ``codigoEmpresa`` do item:

    1. Ano e número válidos → atributo ``sk_empenho = chave_empenho(...)`` do membro e o empenho
       em ``membros`` com ``inferido=True``, com a empresa do **mesmo** ano.
    2. Ano ou número ausente → o item é rejeitado (``CHAVE_NATURAL_INVALIDA``). Decisão adotada:
       o empenho faz parte de ``nk_compromisso`` e ``d_compromisso_pagar.ano_empenho`` é
       ``NOT NULL``, então sem ele o compromisso não é identificável (diferente das liquidações,
       em que a linha sobrevive com ``sk_empenho = -1``).
    3. Valor presente e inválido (``numeroEmpenho <= 0``, ``anoEmpenho`` fora de 2000 a 2100) →
       o item é rejeitado (``CHAVE_NATURAL_INVALIDA``), não vai para -1.

    ``dataVencimento`` anterior a ``dataEmissao`` viola ``chk_comp_vencimento``, mas o dado é
    suspeito (a fonte repete o início do exercício) e o compromisso tem valores pagos: o item é
    **aceito** com ``data_vencimento = NULL`` e um aviso ``AVISO_QUALIDADE`` em ``avisos``.

    Membros: ``d_compromisso_pagar``, real, com os atributos do compromisso e as ``sk_*`` do
    membro (empenho, empresa e órgão de ``codigoOrgao``, no ano de ``anoEmpenho``; a unidade não
    vem na fonte), e o empenho, a empresa e o órgão inferidos. ``cpfCnpjCredor`` chega como
    inteiro, que ``parsers.documento`` recusa (perde os zeros à esquerda): ``sk_credor`` fica
    ``None`` até essa pendência ser resolvida.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.COMPROMISSOS_PAGAR
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"f_compromisso_pagar_snapshot"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (
        FCompromissoPagarSnapshot,
    )
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset(
        {
            Dimensao.EMPRESA,
            Dimensao.ORGAO,
            Dimensao.UNIDADE,
            Dimensao.EMPENHO,
            Dimensao.COMPROMISSO_PAGAR,
        }
    )
    TABELA_REJEICAO: ClassVar[str] = "f_compromisso_pagar_snapshot"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = (
        "anoEmpenho",
        "numeroEmpenho",
        "numeroDocumento",
        "anoNLP",
        "nrNLP",
    )
    ORDINAL_POR_CARGA: ClassVar[bool] = True

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        return _pagina_basica(contexto)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[FCompromissoPagarSnapshot]:
        r = _validar_registro(RegistroCompromissoPagarSof, registro)
        ano = _inteiro_chave_obrigatorio(r.ano_empenho, "anoEmpenho")
        numero_empenho = _inteiro_chave_obrigatorio(r.numero_empenho, "numeroEmpenho")
        try:
            numero_documento = _texto(r.numero_documento, 80, "numeroDocumento")
        except _Rejeicao as exc:
            raise _Rejeicao(CategoriaErro.CHAVE_NATURAL_INVALIDA, exc.motivo) from exc
        ano_nlp_bruto = _inteiro_chave(r.ano_nlp, "anoNLP")
        nr_nlp_bruto = _inteiro_chave(r.nr_nlp, "nrNLP")
        ano_nlp = None if ano_nlp_bruto is None or ano_nlp_bruto <= 0 else ano_nlp_bruto
        nr_nlp = None if nr_nlp_bruto is None or nr_nlp_bruto <= 0 else nr_nlp_bruto
        empresa = _codigo(r.codigo_empresa, TipoCodigo.EMPRESA, "codigoEmpresa") or pagina.empresa
        k_empenho = _chave(chave_empenho, ano, empresa, numero_empenho)
        k_compromisso = _chave(
            chave_compromisso_pagar,
            ano,
            empresa,
            numero_empenho,
            numero_documento=numero_documento,
            ano_nlp=ano_nlp,
            nr_nlp=nr_nlp,
        )
        k_empresa = _chave(chave_empresa, ano, empresa)
        orgao = _codigo(r.codigo_orgao, TipoCodigo.ORGAO, "codigoOrgao")
        k_orgao = None if orgao is None else _chave(chave_orgao, ano, empresa, orgao)
        data_emissao = _data(r.data_emissao, "dataEmissao")
        data_vencimento = _data(r.data_vencimento, "dataVencimento")
        avisos: list[str] = []
        if (
            data_emissao is not None
            and data_vencimento is not None
            and data_vencimento < data_emissao
        ):
            # Vencimento antes da emissão é dado suspeito da fonte (em geral o início do
            # exercício, como padrão): o compromisso e seus valores são mantidos, sem a data.
            avisos.append(
                f"dataVencimento {data_vencimento.isoformat()} anterior a dataEmissao "
                f"{data_emissao.isoformat()} (chk_comp_vencimento): gravada como NULL."
            )
            data_vencimento = None

        compromisso = _real(
            k_compromisso,
            {
                "ano_empenho": ano,
                "identificador_empenho": _inteiro(r.identificador_empenho, "identificadorEmpenho"),
                "numero_documento": numero_documento,
                "processo_empenho": _texto(r.processo_empenho, 80, "processoEmpenho"),
                "ano_nlp": ano_nlp,
                "nr_nlp": nr_nlp,
                "data_emissao": None if data_emissao is None else data_emissao.isoformat(),
                "data_vencimento": None if data_vencimento is None else data_vencimento.isoformat(),
                "tipo_documento": _texto(r.tipo_documento, 120, "tipoDocumento"),
                "tipo_pagamento": _texto(r.tipo_pagamento, 120, "tipoPagamento"),
                "sk_empenho": k_empenho,
                "sk_empresa": k_empresa,
                "sk_orgao": k_orgao,
            },
        )
        linha = FCompromissoPagarSnapshot(
            sk_compromisso=k_compromisso,
            ordinal_registro=ordinal,
            val_documento=_monetario_compromisso(r.valor_documento, "valorDocumento"),
            val_cancelado=_monetario_compromisso(r.valor_cancelado, "valorCancelado"),
            val_pago=_monetario_compromisso(r.valor_pago, "valorPago"),
            hash_registro=hash_registro(dict(registro)),
        )
        return _Saida(
            linhas=[linha],
            membros=[*_inferidos(k_empenho, k_empresa, k_orgao), compromisso],
            avisos=avisos,
        )


# ---------------------------------------------------------------------------------------------
# API-SOF: catálogos (só membros de dimensão; ``linhas`` é sempre vazia)
# ---------------------------------------------------------------------------------------------


class TransformadorCredoresSof(_TransformadorCatalogo):
    """``credores`` → membros de ``d_credor`` (SCD2).

    Entrada: ``RegistroCredorSof``. Membro real por item: ``chave_credor(parsers.documento(
    numCpfCnpj))`` com ``txt_razao_social``, ``txt_nome_fantasia`` e ``txt_tipo_natureza`` (que
    tem de ser coerente com o tamanho do documento, ``chk_credor_tipo_documento``). A versão
    corrente é resolvida pelo repositório (mudança de atributos abre nova versão). Documento
    ausente ou inválido rejeita o item. O plano consulta só CNPJ, nunca CPF. O endpoint não tem
    exercício: o ano da página não é usado.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CREDORES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_credor"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CREDOR})
    TABELA_REJEICAO: ClassVar[str] = "d_credor"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("numCpfCnpj",)

    def _preparar(self, contexto: ContextoTransformacao) -> _Pagina:
        return _pagina_basica(contexto)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroCredorSof, registro)
        documento = _documento(r.num_cpf_cnpj, "numCpfCnpj")
        if documento is None:
            raise _ausente("numCpfCnpj")
        return self._membro(
            _chave(chave_credor, documento),
            {
                "txt_razao_social": _texto(r.txt_razao_social, 255, "txtRazaoSocial"),
                "txt_nome_fantasia": _texto(r.txt_nome_fantasia, 255, "txtNomeFantasia"),
                "txt_tipo_natureza": _tipo_natureza(
                    r.txt_tipo_natureza, documento, "txtTipoNatureza"
                ),
            },
        )


class TransformadorModalidadesSof(_TransformadorCatalogo):
    """``modalidades`` → membros de ``d_modalidade``.

    Entrada: ``RegistroModalidadeSof`` (``codModalidade`` e ``txtDescricaoModalidade``). Ano:
    parâmetro ``anoExercicio``. O item não traz o grupo nem a categoria, que vêm dos parâmetros
    eletivos ``codGrupo`` e ``codCategoria`` (``contexto.parametros``), pedidos pelo planejador.
    Membro real: ``chave_modalidade(ano, codCategoria, codGrupo, codModalidade)`` com
    ``desc_modalidade``. Sem os dois parâmetros o pai não é determinável e os itens são
    rejeitados (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.MODALIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_modalidade"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.MODALIDADE})
    TABELA_REJEICAO: ClassVar[str] = "d_modalidade"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codModalidade",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return {
            "categoria": _parametro_obrigatorio(contexto, "codCategoria", TipoCodigo.CATEGORIA),
            "grupo": _parametro_obrigatorio(contexto, "codGrupo", TipoCodigo.GRUPO),
        }

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroModalidadeSof, registro)
        codigo = _codigo_obrigatorio(r.cod_modalidade, TipoCodigo.MODALIDADE, "codModalidade")
        chave = _chave(
            chave_modalidade,
            self._ano(pagina),
            pagina.textos["categoria"] or "",
            pagina.textos["grupo"] or "",
            codigo,
        )
        desc = _texto(r.txt_descricao_modalidade, 255, "txtDescricaoModalidade")
        return self._membro(chave, {"desc_modalidade": desc})


class TransformadorContasReceitaSof(_TransformadorCatalogo):
    """``contasReceita`` → membros de ``d_conta_receita``.

    Entrada: ``RegistroContaReceitaSof`` (``codReceita`` e ``txtDescricaoReceita``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_conta_receita(ano, codReceita)`` com
    ``desc_receita``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CONTAS_RECEITA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_conta_receita"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CONTA_RECEITA})
    TABELA_REJEICAO: ClassVar[str] = "d_conta_receita"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codReceita",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroContaReceitaSof, registro)
        codigo = _texto(r.cod_receita, 30, "codReceita")
        if codigo is None:
            raise _ausente("codReceita")
        desc = _texto(r.txt_descricao_receita, 255, "txtDescricaoReceita")
        return self._membro(
            _chave(chave_conta_receita, self._ano(pagina), codigo), {"desc_receita": desc}
        )


class TransformadorFuncoesSof(_TransformadorCatalogo):
    """``funcoes`` → membros de ``d_funcao``.

    Entrada: ``RegistroFuncaoSof`` (``codFuncao`` e ``txtDescricaoFuncao``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_funcao(ano, codFuncao)`` com ``desc_funcao``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.FUNCOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_funcao"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.FUNCAO})
    TABELA_REJEICAO: ClassVar[str] = "d_funcao"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codFuncao",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroFuncaoSof, registro)
        codigo = _codigo_obrigatorio(r.cod_funcao, TipoCodigo.FUNCAO, "codFuncao")
        desc = _texto(r.txt_descricao_funcao, 255, "txtDescricaoFuncao")
        return self._membro(_chave(chave_funcao, self._ano(pagina), codigo), {"desc_funcao": desc})


class TransformadorElementosSof(_TransformadorCatalogo):
    """``elementos`` → membros de ``d_elemento``.

    Entrada: ``RegistroElementoSof`` (``codElemento`` e ``txtDescricaoElemento``). Ano: parâmetro
    ``anoExercicio``. O item não traz a modalidade, o grupo nem a categoria, que vêm dos parâmetros
    eletivos ``codModalidade``, ``codGrupo`` e ``codCategoria`` (``contexto.parametros``), pedidos
    pelo planejador. Membro real: ``chave_elemento(ano, codCategoria, codGrupo, codModalidade,
    codElemento)`` com ``desc_elemento``. Sem os três parâmetros o pai não é determinável e os
    itens são rejeitados (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ELEMENTOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_elemento"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ELEMENTO})
    TABELA_REJEICAO: ClassVar[str] = "d_elemento"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codElemento",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return {
            "categoria": _parametro_obrigatorio(contexto, "codCategoria", TipoCodigo.CATEGORIA),
            "grupo": _parametro_obrigatorio(contexto, "codGrupo", TipoCodigo.GRUPO),
            "modalidade": _parametro_obrigatorio(contexto, "codModalidade", TipoCodigo.MODALIDADE),
        }

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroElementoSof, registro)
        codigo = _codigo_obrigatorio(r.cod_elemento, TipoCodigo.ELEMENTO, "codElemento")
        caminho = pagina.textos
        chave = _chave(
            chave_elemento,
            self._ano(pagina),
            caminho["categoria"] or "",
            caminho["grupo"] or "",
            caminho["modalidade"] or "",
            codigo,
        )
        desc = _texto(r.txt_descricao_elemento, 255, "txtDescricaoElemento")
        return self._membro(chave, {"desc_elemento": desc})


class TransformadorGruposSof(_TransformadorCatalogo):
    """``grupos`` → membros de ``d_grupo_despesa``.

    Entrada: ``RegistroGrupoSof`` (``codGrupo`` e ``txtDescricaoGrupo``). Ano: parâmetro
    ``anoExercicio``. O item não traz a categoria, que vem do parâmetro eletivo ``codCategoria``
    (``contexto.parametros``), pedido pelo planejador. Membro real:
    ``chave_grupo_despesa(ano, codCategoria, codGrupo)`` com ``desc_grupo``. Sem ``codCategoria`` o
    pai não é determinável e os itens são rejeitados (``CHAVE_NATURAL_INVALIDA``).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.GRUPOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_grupo_despesa"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.GRUPO_DESPESA})
    TABELA_REJEICAO: ClassVar[str] = "d_grupo_despesa"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codGrupo",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return {"categoria": _parametro_obrigatorio(contexto, "codCategoria", TipoCodigo.CATEGORIA)}

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroGrupoSof, registro)
        codigo = _codigo_obrigatorio(r.cod_grupo, TipoCodigo.GRUPO, "codGrupo")
        chave = _chave(
            chave_grupo_despesa, self._ano(pagina), pagina.textos["categoria"] or "", codigo
        )
        desc = _texto(r.txt_descricao_grupo, 255, "txtDescricaoGrupo")
        return self._membro(chave, {"desc_grupo": desc})


class TransformadorCategoriasSof(_TransformadorCatalogo):
    """``categorias`` → membros de ``d_categoria_despesa``.

    Entrada: ``RegistroCategoriaSof`` (``codCategoria`` e ``txtDescricaoCategoria``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_categoria_despesa(ano, codCategoria)`` com
    ``desc_categoria``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CATEGORIAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_categoria_despesa"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CATEGORIA_DESPESA})
    TABELA_REJEICAO: ClassVar[str] = "d_categoria_despesa"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codCategoria",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroCategoriaSof, registro)
        codigo = _codigo_obrigatorio(r.cod_categoria, TipoCodigo.CATEGORIA, "codCategoria")
        desc = _texto(r.txt_descricao_categoria, 255, "txtDescricaoCategoria")
        return self._membro(
            _chave(chave_categoria_despesa, self._ano(pagina), codigo), {"desc_categoria": desc}
        )


@dataclass(frozen=True)
class _PaginaContrato:
    """Página de ``credoresDeContrato``: o contrato dos parâmetros."""

    contrato: ChaveNatural


class TransformadorCredoresDeContratoSof(_TransformadorBase[BContratoCredor, _PaginaContrato]):
    """``credoresDeContrato`` → membros de ``d_credor`` e linhas de ``b_contrato_credor``.

    Entrada: ``RegistroCredorContratoSof`` (``numCpfCnpj``, ``txtRazaoSocial`` e
    ``txtTipoNatureza``). O contrato vem dos parâmetros (``anoExercicio``, ``codEmpresa`` e
    ``codContrato``), porque o item não o traz:
    ``sk_contrato = chave_contrato(anoExercicio, codEmpresa, codContrato)``.

    Linhas: uma ``BContratoCredor`` por item, com ``sk_contrato`` e
    ``sk_credor = chave_credor(parsers.documento(numCpfCnpj))``, ambas obrigatórias (o grão da
    ponte): documento ausente ou inválido rejeita o item. A vigência é do repositório
    (``RepositorioFatos.sincronizar_ponte``).

    Membros: ``d_credor`` e ``d_contrato``, ambos **inferidos** (só a chave). O endpoint traz só
    parte dos atributos do credor (razão social e tipo, sem nome fantasia), e gravá-los como membro
    real misturaria fontes na mesma versão SCD2; quem completa o credor é ``credores`` (última
    fase), e quem completa o contrato é ``contratos``. Parâmetro inválido ou ausente rejeita todos
    os itens da página.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.CREDORES_DE_CONTRATO
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_credor", "b_contrato_credor"})
    MODELOS_LINHA: ClassVar[tuple[type[LinhaFato] | type[LinhaPonte], ...]] = (BContratoCredor,)
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.CREDOR, Dimensao.CONTRATO})
    TABELA_REJEICAO: ClassVar[str] = "b_contrato_credor"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("numCpfCnpj",)

    def _preparar(self, contexto: ContextoTransformacao) -> _PaginaContrato:
        ano = _parametro_inteiro(contexto, "anoExercicio")
        empresa = _parametro_codigo(contexto, "codEmpresa", TipoCodigo.EMPRESA)
        codigo = _parametro_inteiro(contexto, "codContrato")
        if ano is None or empresa is None or codigo is None:
            raise _Rejeicao(
                CategoriaErro.CHAVE_NATURAL_INVALIDA,
                "parâmetros anoExercicio, codEmpresa e codContrato são exigidos para identificar "
                "o contrato.",
            )
        return _PaginaContrato(contrato=_chave(chave_contrato, ano, empresa, codigo))

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _PaginaContrato,
        ordinal: int,
    ) -> _Saida[BContratoCredor]:
        r = _validar_registro(RegistroCredorContratoSof, registro)
        documento = _documento(r.num_cpf_cnpj, "numCpfCnpj")
        if documento is None:
            raise _ausente("numCpfCnpj")
        k_credor = _chave(chave_credor, documento)
        linha = BContratoCredor(sk_contrato=pagina.contrato, sk_credor=k_credor)
        return _Saida(linhas=[linha], membros=_inferidos(pagina.contrato, k_credor))


class TransformadorSubElementosSof(_TransformadorCatalogo):
    """``subElementos`` → membros de ``d_subelemento``.

    Entrada: ``RegistroSubElementoSof`` (``SubElemento`` e ``txtDescricaoSubElemento``). Ano e
    caminho vêm dos parâmetros obrigatórios (``anoExercicio``, ``codCategoria``, ``codGrupo``,
    ``codModalidade`` e ``codElemento``). Membro real:
    ``chave_subelemento(ano, codCategoria, codGrupo, codModalidade, codElemento, SubElemento)`` com
    ``desc_subelemento``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.SUB_ELEMENTOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_subelemento"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.SUBELEMENTO})
    TABELA_REJEICAO: ClassVar[str] = "d_subelemento"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("SubElemento",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return _caminho_natureza(contexto, ate_subelemento=False)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroSubElementoSof, registro)
        bruto_cod = str(r.sub_elemento).strip() if r.sub_elemento is not None else None
        bruto_desc = (
            str(r.txt_descricao_sub_elemento).strip()
            if r.txt_descricao_sub_elemento is not None
            else None
        )
        if (
            bruto_desc is not None
            and bruto_desc.isdigit()
            and (bruto_cod is None or not bruto_cod.isdigit())
        ):
            bruto_cod, bruto_desc = bruto_desc, bruto_cod
        codigo = _codigo_obrigatorio(bruto_cod, TipoCodigo.SUBELEMENTO, "SubElemento")
        c = pagina.textos
        chave = _chave(
            chave_subelemento,
            self._ano(pagina),
            c["categoria"] or "",
            c["grupo"] or "",
            c["modalidade"] or "",
            c["elemento"] or "",
            codigo,
        )
        desc = _texto(bruto_desc, 255, "txtDescricaoSubElemento")
        return self._membro(chave, {"desc_subelemento": desc})


class TransformadorProgramasSof(_TransformadorCatalogo):
    """``programas`` → membros de ``d_programa``.

    Entrada: ``RegistroProgramaSof`` (``codPrograma`` e ``txtDescricaoPrograma``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_programa(ano, codPrograma)`` com ``desc_programa``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PROGRAMAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_programa"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.PROGRAMA})
    TABELA_REJEICAO: ClassVar[str] = "d_programa"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codPrograma",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroProgramaSof, registro)
        codigo = _codigo_obrigatorio(r.cod_programa, TipoCodigo.PROGRAMA, "codPrograma")
        desc = _texto(r.txt_descricao_programa, 255, "txtDescricaoPrograma")
        return self._membro(
            _chave(chave_programa, self._ano(pagina), codigo), {"desc_programa": desc}
        )


class TransformadorFonteRecursosSof(_TransformadorCatalogo):
    """``fonteRecursos`` → membros de ``d_fonte_recurso``.

    Entrada: ``RegistroFonteRecursoSof`` (``codFonteRecurso``, String(2), e
    ``txtDescricaoFonteRecurso``). Ano: parâmetro ``anoExercicio``. Membro real:
    ``chave_fonte_recurso(ano, parsers.fonte_recurso(codFonteRecurso))`` com
    ``desc_fonte_recurso``, e os seis componentes opcionais da chave ausentes (``""`` na chave,
    ``NULL`` no banco). Pendência (Ajuste 1): a decomposição da fonte estruturada em exercício,
    destinação e vinculação não está decidida.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.FONTE_RECURSOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_fonte_recurso"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.FONTE_RECURSO})
    TABELA_REJEICAO: ClassVar[str] = "d_fonte_recurso"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codFonteRecurso",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroFonteRecursoSof, registro)
        fonte = _fonte(r.cod_fonte_recurso, "codFonteRecurso")
        if fonte is None:
            raise _ausente("codFonteRecurso")
        desc = _texto(r.txt_descricao_fonte_recurso, 255, "txtDescricaoFonteRecurso")
        return self._membro(
            _chave(chave_fonte_recurso, self._ano(pagina), fonte), {"desc_fonte_recurso": desc}
        )


class TransformadorProjetosAtividadesSof(_TransformadorCatalogo):
    """``projetosAtividades`` → membros de ``d_projeto_atividade``.

    Entrada: ``RegistroProjetoAtividadeSof`` (``codProjetoAtividade`` e
    ``txtDescricaoProjetoAtividade``). Ano: parâmetro ``anoExercicio``. Membro real:
    ``chave_projeto_atividade(ano, codProjetoAtividade)`` com ``desc_projeto_atividade``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.PROJETOS_ATIVIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_projeto_atividade"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.PROJETO_ATIVIDADE})
    TABELA_REJEICAO: ClassVar[str] = "d_projeto_atividade"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codProjetoAtividade",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroProjetoAtividadeSof, registro)
        codigo = _codigo_obrigatorio(
            r.cod_projeto_atividade, TipoCodigo.PROJETO_ATIVIDADE, "codProjetoAtividade"
        )
        desc = _texto(r.txt_descricao_projeto_atividade, 500, "txtDescricaoProjetoAtividade")
        return self._membro(
            _chave(chave_projeto_atividade, self._ano(pagina), codigo),
            {"desc_projeto_atividade": desc},
        )


class TransformadorEmpresasSof(_TransformadorCatalogo):
    """``empresas`` → membros de ``d_empresa``.

    Entrada: ``RegistroEmpresaSof`` (``codEmpresa`` e ``nomEmpresa``). Ano: parâmetro
    ``anoExercicio``. Membro real: ``chave_empresa(ano, codEmpresa)`` com ``nom_empresa``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.EMPRESAS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_empresa"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.EMPRESA})
    TABELA_REJEICAO: ClassVar[str] = "d_empresa"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codEmpresa",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroEmpresaSof, registro)
        codigo = _codigo_obrigatorio(r.cod_empresa, TipoCodigo.EMPRESA, "codEmpresa")
        nome = _texto(r.nom_empresa, 255, "nomEmpresa")
        return self._membro(_chave(chave_empresa, self._ano(pagina), codigo), {"nom_empresa": nome})


class TransformadorSubFuncoesSof(_TransformadorCatalogo):
    """``subFuncoes`` → membros de ``d_subfuncao``.

    Entrada: ``RegistroSubFuncaoSof`` (``codSubFuncao`` e ``txtDescricaoSubFuncao``). Ano:
    parâmetro ``anoExercicio``. Membro real: ``chave_subfuncao(ano, codSubFuncao)`` com
    ``desc_subfuncao``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.SUB_FUNCOES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_subfuncao"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.SUBFUNCAO})
    TABELA_REJEICAO: ClassVar[str] = "d_subfuncao"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codSubFuncao",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroSubFuncaoSof, registro)
        codigo = _codigo_obrigatorio(r.cod_sub_funcao, TipoCodigo.SUBFUNCAO, "codSubFuncao")
        desc = _texto(r.txt_descricao_sub_funcao, 255, "txtDescricaoSubFuncao")
        return self._membro(
            _chave(chave_subfuncao, self._ano(pagina), codigo), {"desc_subfuncao": desc}
        )


class TransformadorOrgaosSof(_TransformadorCatalogo):
    """``orgaos`` → membros de ``d_orgao``.

    Entrada: ``RegistroOrgaoSof`` (``codOrgao`` e ``txtDescricaoOrgao``). Ano: parâmetro
    ``anoExercicio`` e ``codEmpresa``. Membro real: ``chave_orgao(ano,
    contexto.cod_empresa_escopo, codOrgao)`` com ``desc_orgao`` (a sigla não vem da fonte).
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ORGAOS
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_orgao"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ORGAO})
    TABELA_REJEICAO: ClassVar[str] = "d_orgao"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codOrgao",)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroOrgaoSof, registro)
        codigo = _codigo_obrigatorio(r.cod_orgao, TipoCodigo.ORGAO, "codOrgao")
        desc = _texto(r.txt_descricao_orgao, 255, "txtDescricaoOrgao")
        return self._membro(
            _chave(chave_orgao, self._ano(pagina), pagina.empresa, codigo), {"desc_orgao": desc}
        )


class TransformadorItensDespesaSof(_TransformadorCatalogo):
    """``itensDespesa`` → membros de ``d_item_despesa``.

    Entrada: ``RegistroItemDespesaSof`` (``codItemDespesa``, inteiro, e
    ``txtDescricaoItemDespesa``). Ano e caminho vêm dos parâmetros obrigatórios (``anoExercicio``,
    ``codCategoria``, ``codGrupo``, ``codModalidade``, ``codElemento`` e ``codSubElemento``).
    Membro real: ``chave_item_despesa(ano, codCategoria, codGrupo, codModalidade, codElemento,
    codSubElemento, codItemDespesa)`` com ``desc_item_despesa``. Pendência: a forma canônica do
    código (``parsers.item_despesa``, hoje sem preenchimento) depende das respostas reais da API.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.ITENS_DESPESA
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_item_despesa"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.ITEM_DESPESA})
    TABELA_REJEICAO: ClassVar[str] = "d_item_despesa"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codItemDespesa",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return _caminho_natureza(contexto, ate_subelemento=True)

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroItemDespesaSof, registro)
        codigo = _normalizar(parsers.item_despesa, r.cod_item_despesa, "codItemDespesa")
        if codigo is None:
            raise _ausente("codItemDespesa")
        c = pagina.textos
        chave = _chave(
            chave_item_despesa,
            self._ano(pagina),
            c["categoria"] or "",
            c["grupo"] or "",
            c["modalidade"] or "",
            c["elemento"] or "",
            c["subelemento"] or "",
            codigo,
        )
        desc = _texto(r.txt_descricao_item_despesa, 255, "txtDescricaoItemDespesa")
        return self._membro(chave, {"desc_item_despesa": desc})


class TransformadorUnidadesSof(_TransformadorCatalogo):
    """``unidades`` → membros de ``d_unidade``.

    Entrada: ``RegistroUnidadeSof`` (``codUnidade`` e ``txtDescricaoUnidade``). Ano e órgão vêm
    dos parâmetros ``anoExercicio`` e ``codOrgao``. A empresa vem do parâmetro eletivo
    ``codEmpresa`` e, se ele faltar, de ``contexto.cod_empresa_escopo``. Membro real:
    ``chave_unidade(ano, empresa, codOrgao, codUnidade)`` com ``desc_unidade``.
    """

    ENDPOINT: ClassVar[Endpoint] = Endpoint.UNIDADES
    TABELAS_SAIDA: ClassVar[frozenset[str]] = frozenset({"d_unidade"})
    DIMENSOES_SAIDA: ClassVar[frozenset[Dimensao]] = frozenset({Dimensao.UNIDADE})
    TABELA_REJEICAO: ClassVar[str] = "d_unidade"
    CAMPOS_CHAVE_REGISTRO: ClassVar[tuple[str, ...]] = ("codUnidade",)

    def _caminho(self, contexto: ContextoTransformacao) -> dict[str, str | None]:
        return {
            "orgao": _parametro_obrigatorio(contexto, "codOrgao", TipoCodigo.ORGAO),
            "empresa": _parametro_codigo(contexto, "codEmpresa", TipoCodigo.EMPRESA),
        }

    def _transformar_registro(
        self,
        registro: Mapping[str, ValorJson],
        contexto: ContextoTransformacao,
        pagina: _Pagina,
        ordinal: int,
    ) -> _Saida[SemLinhas]:
        r = _validar_registro(RegistroUnidadeSof, registro)
        codigo = _codigo_obrigatorio(r.cod_unidade, TipoCodigo.UNIDADE, "codUnidade")
        empresa = pagina.textos["empresa"] or pagina.empresa
        chave = _chave(
            chave_unidade, self._ano(pagina), empresa, pagina.textos["orgao"] or "", codigo
        )
        desc = _texto(r.txt_descricao_unidade, 255, "txtDescricaoUnidade")
        return self._membro(chave, {"desc_unidade": desc})


def _caminho_natureza(
    contexto: ContextoTransformacao, *, ate_subelemento: bool
) -> dict[str, str | None]:
    """Caminho da hierarquia da natureza nos parâmetros (``codCategoria`` a ``codElemento``)."""
    caminho: dict[str, str | None] = {
        "categoria": _parametro_obrigatorio(contexto, "codCategoria", TipoCodigo.CATEGORIA),
        "grupo": _parametro_obrigatorio(contexto, "codGrupo", TipoCodigo.GRUPO),
        "modalidade": _parametro_obrigatorio(contexto, "codModalidade", TipoCodigo.MODALIDADE),
        "elemento": _parametro_obrigatorio(contexto, "codElemento", TipoCodigo.ELEMENTO),
    }
    if ate_subelemento:
        caminho["subelemento"] = _parametro_obrigatorio(
            contexto, "codSubElemento", TipoCodigo.SUBELEMENTO
        )
    return caminho


_CLASSES: Final[tuple[type[_TransformadorBase[Any, Any]], ...]] = (
    TransformadorDotacoesPainel,
    TransformadorReservasPainel,
    TransformadorEmpenhosPainel,
    TransformadorLiquidacoesPainel,
    TransformadorDespesasSof,
    TransformadorEmpenhosSof,
    TransformadorContratosSof,
    TransformadorDespesasCredorSof,
    TransformadorLiquidacoesSof,
    TransformadorMovimentosReceitaSof,
    TransformadorCredoresSof,
    TransformadorModalidadesSof,
    TransformadorContasReceitaSof,
    TransformadorFuncoesSof,
    TransformadorElementosSof,
    TransformadorGruposSof,
    TransformadorCategoriasSof,
    TransformadorCredoresDeContratoSof,
    TransformadorSubElementosSof,
    TransformadorProgramasSof,
    TransformadorFonteRecursosSof,
    TransformadorProjetosAtividadesSof,
    TransformadorEmpresasSof,
    TransformadorSubFuncoesSof,
    TransformadorOrgaosSof,
    TransformadorItensDespesaSof,
    TransformadorUnidadesSof,
    TransformadorCompromissosPagarSof,
)

TRANSFORMADORES: Final[Mapping[Endpoint, type[Transformador[Any]]]] = MappingProxyType(
    {classe.ENDPOINT: classe for classe in _CLASSES}
)
"""Transformador de cada endpoint em escopo, somente leitura, na ordem de ``cfg_endpoint``.

Tem exatamente os 28 endpoints com ``escopo_fase1=True``. Cada classe se constrói sem argumentos
(``TRANSFORMADORES[endpoint]()``); a empresa do escopo vem de ``contexto.cod_empresa_escopo``.
"""
