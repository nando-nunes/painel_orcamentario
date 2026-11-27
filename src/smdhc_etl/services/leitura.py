"""``ServicoLeitura``: lista e descreve as 22 views públicas de ``api_smdhc``.

Este módulo compõe o caminho de leitura da API HTTP e **não** importa ``smdhc_etl.db.schema_dw``
(contrato ``caminho de leitura sem schema_dw`` do ``import-linter``). O conhecimento das views vem
exclusivamente de ``EspecView`` e ``VIEWS_API`` em ``smdhc_etl.db.schema_api``.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Final, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Integer, SmallInteger
from sqlalchemy.types import TypeEngine

from smdhc_etl.db.repositorios.leitura import RepositorioLeitura
from smdhc_etl.db.schema_api import VIEWS_API, EspecView
from smdhc_etl.errors import ErroIntegridadeInterna, ErroSmdhc
from smdhc_etl.utils.lgpd import mascarar_nome_credor, mascarar_texto

__all__ = [
    "COLUNAS_DESCRICAO_PROPONENTE",
    "COLUNAS_NOME_CREDOR",
    "VIEWS_POR_RECURSO",
    "ConsultaView",
    "DescricaoView",
    "ErroConsultaView",
    "PaginaView",
    "ServicoLeitura",
    "ServicoLeituraPadrao",
    "descrever_views_catalogo",
]

_RE_INTEIRO: Final = re.compile(r"^[+-]?[0-9]+$")
_VERDADEIROS: Final = frozenset({"true", "1", "t", "sim", "s"})
_FALSOS: Final = frozenset({"false", "0", "f", "nao", "não", "n"})


class ErroConsultaView(ErroSmdhc):
    """Consulta inválida para a view (a API responde 422).

    ``erros`` segue o formato dos erros de validação da API: ``loc``, ``msg`` e ``type``.
    """

    def __init__(self, detalhe: str, erros: list[dict[str, Any]]) -> None:
        super().__init__(detalhe)
        self.detalhe = detalhe
        self.erros = erros


def _converter_filtro(tipo: TypeEngine[Any], texto: str) -> object:
    """Converte o texto da query string para o tipo Python da coluna (``ValueError`` se não der)."""
    if isinstance(tipo, (BigInteger, Integer, SmallInteger)):
        if not _RE_INTEIRO.fullmatch(texto.strip()):
            raise ValueError("esperado um número inteiro")
        return int(texto)
    if isinstance(tipo, Boolean):
        normalizado = texto.strip().lower()
        if normalizado in _VERDADEIROS:
            return True
        if normalizado in _FALSOS:
            return False
        raise ValueError("esperado true ou false")
    if isinstance(tipo, DateTime):
        return datetime.fromisoformat(texto.strip())
    if isinstance(tipo, Date):
        return date.fromisoformat(texto.strip())
    return texto


VIEWS_POR_RECURSO: dict[str, EspecView] = {espec.recurso: espec for espec in VIEWS_API.values()}
"""Mapeamento ``recurso`` (sem ``vw_``) -> ``EspecView`` para as 22 views de ``api_smdhc``."""

COLUNAS_NOME_CREDOR: Final[frozenset[str]] = frozenset(
    {"credor_exibicao", "credores_pessoa_juridica", "nome_fantasia_publico"}
)
"""Colunas com nome de credor que passam por ``mascarar_nome_credor`` antes de sair da API.

``exibir_nome_credor_publico`` esconde o nome de quem não tem CNPJ, mas o MEI tem CNPJ e o nome
dele termina com o CPF do titular. Só estas colunas são tocadas: números de 11 dígitos em outras
colunas de texto (``numero_documento``, ``nk_compromisso``, ``objeto``) são fatura e processo, e
mascará-los estragaria o dado.
"""


COLUNAS_DESCRICAO_PROPONENTE: Final[frozenset[str]] = frozenset(
    {
        "desc_projeto_atividade",
        "desc_projeto_atividade_origem",
        "proj_ativ_descricao",
        "pa_nome",
        "descricao",
        "desc_emenda",
        "entidade_beneficiada",
    }
)
"""Colunas de descrição de PA, de ação ou de emenda que passam por ``mascarar_texto``.

A descrição de um PA de emenda traz o proponente (``E2884 - Realização do Projeto ...
Organização: Fulano 12345678901``), e o CPF vem no meio do texto. Aqui o CPF vira
``[CPF protegido]`` e o resto do texto fica. Só CPF com pontuação ou com os dois dígitos
verificadores corretos é trocado, então números de processo e de fatura não são tocados.
``descricao`` existe em ``vw_catalogo_programatico`` (onde está o PA) e em ``vw_contrato_evento``.
``objeto`` fica de fora de propósito: tem Renavam e número de processo de 11 dígitos, e um
Renavam já passa na conta do CPF.
"""


def _proteger_itens(view: EspecView, itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Devolve ``itens`` com o CPF fora das colunas de nome de credor e de descrição de PA."""
    nomes = COLUNAS_NOME_CREDOR.intersection(view.colunas)
    descricoes = COLUNAS_DESCRICAO_PROPONENTE.intersection(view.colunas)
    if not nomes and not descricoes:
        return itens
    protegidos: list[dict[str, Any]] = []
    for item in itens:
        copia = dict(item)
        for coluna in nomes:
            valor = copia.get(coluna)
            if isinstance(valor, str):
                copia[coluna] = mascarar_nome_credor(valor)
        for coluna in descricoes:
            valor = copia.get(coluna)
            if isinstance(valor, str):
                copia[coluna] = mascarar_texto(valor)
        protegidos.append(copia)
    return protegidos


class ConsultaView(BaseModel):
    """Parâmetros já validados de uma consulta paginada sobre uma view de ``api_smdhc``.

    Attributes:
        filtros: pares ``coluna -> valor`` de igualdade; só colunas de ``colunas_filtraveis``.
        ordenar_por: colunas de ordenação (prefixo ``-`` indica ordem decrescente).
        limite: máximo de linhas retornadas na página (1 a 1000).
        deslocamento: quantidade de linhas iniciais a pular (>= 0).
        incluir_total: quando ``True``, inclui a contagem total de linhas em ``PaginaView.total``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    filtros: dict[str, str] = Field(default_factory=dict)
    ordenar_por: list[str] = Field(default_factory=list)
    limite: int = Field(default=100, ge=1, le=1000)
    deslocamento: int = Field(default=0, ge=0)
    incluir_total: bool = False


class DescricaoView(BaseModel):
    """Metadados públicos de uma view expostos em ``GET /v1/views``.

    Attributes:
        nome: nome da view no schema ``api_smdhc`` (ex.: ``vw_dotacao_atual``).
        recurso: nome do recurso HTTP em ``/v1/<recurso>`` (ex.: ``dotacao_atual``).
        colunas: nomes das colunas na ordem exata do DDL.
        colunas_filtraveis: colunas não ``Numeric`` que aceitam filtro de igualdade.
        ordenacao_padrao: colunas usadas na ordenação quando ``ordenar_por`` não é informado.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    nome: str = Field(min_length=1)
    recurso: str = Field(min_length=1)
    colunas: tuple[str, ...]
    colunas_filtraveis: tuple[str, ...]
    ordenacao_padrao: tuple[str, ...]


class PaginaView(BaseModel):
    """Página de resultados devolvida por ``ServicoLeitura.listar``.

    Attributes:
        recurso: identificador do recurso consultado (sem o prefixo ``vw_``).
        itens: linhas da página atual como dicionários ``coluna -> valor``.
        limite: limite aplicado na consulta (1 a 1000).
        deslocamento: deslocamento aplicado na consulta (>= 0).
        total: total de linhas que atendem aos filtros quando ``incluir_total=True``, ou ``None``.
    """

    model_config = ConfigDict(extra="forbid")

    recurso: str = Field(min_length=1)
    itens: list[dict[str, Any]] = Field(default_factory=list)
    limite: int = Field(ge=1, le=1000)
    deslocamento: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)


def descrever_views_catalogo() -> list[DescricaoView]:
    """Monta a descrição das 22 views de ``api_smdhc`` a partir de ``VIEWS_API``."""
    return [
        DescricaoView(
            nome=espec.nome,
            recurso=espec.recurso,
            colunas=espec.colunas,
            colunas_filtraveis=espec.colunas_filtraveis,
            ordenacao_padrao=espec.ordenacao_padrao,
        )
        for espec in VIEWS_API.values()
    ]


@runtime_checkable
class ServicoLeitura(Protocol):
    """Contrato do serviço de leitura consumido pelas rotas HTTP da API."""

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        """Lista uma página de ``recurso`` aplicando filtros, ordenação e paginação."""
        ...

    def descrever(self) -> list[DescricaoView]:
        """Devolve o catálogo das views disponíveis em ``api_smdhc``."""
        ...

    def verificar_conexao(self) -> None:
        """Verifica se o banco de dados responde pelo pool de leitura."""
        ...


class ServicoLeituraPadrao:
    """Implementação padrão de ``ServicoLeitura`` sobre ``RepositorioLeitura``.

    O construtor apenas armazena o repositório de leitura, sem abrir conexões. ``listar`` valida
    a consulta contra a ``EspecView`` do recurso, converte os filtros para o tipo de cada coluna e
    lê a página (e, se pedido, o total) no repositório; ``descrever`` devolve os metadados
    declarativos de ``VIEWS_API``; ``verificar_conexao`` delega ao repositório.
    """

    def __init__(self, repositorio: RepositorioLeitura) -> None:
        """Guarda o repositório de leitura, sem realizar I/O."""
        self._repositorio = repositorio

    def __repr__(self) -> str:
        return f"{type(self).__name__}(repositorio={self._repositorio!r})"

    def listar(self, recurso: str, consulta: ConsultaView) -> PaginaView:
        """Consulta uma página da view correspondente a ``recurso``.

        1. Resolve ``recurso`` em ``VIEWS_POR_RECURSO``.
        2. Confere que cada filtro é coluna de ``view.colunas_filtraveis`` e converte o texto para
           o tipo da coluna (inteiro, booleano, data, instante ou texto), e que cada coluna de
           ``consulta.ordenar_por`` (sem o prefixo ``-``) existe em ``view.colunas``.
        3. Lê a página com ``RepositorioLeitura.listar`` e, se ``consulta.incluir_total``, o
           total com ``RepositorioLeitura.contar``.
        4. Tira o CPF do titular de MEI das colunas de ``COLUNAS_NOME_CREDOR`` (LGPD).

        Raises:
            ErroIntegridadeInterna: se ``recurso`` não é uma view de ``api_smdhc`` (as rotas são
                tipadas, então é erro de programação).
            ErroConsultaView: se um filtro, um valor de filtro ou uma ordenação é inválido.
        """
        view = VIEWS_POR_RECURSO.get(recurso)
        if view is None:
            raise ErroIntegridadeInterna(f"Recurso desconhecido em api_smdhc: {recurso!r}.")
        filtros: dict[str, object] = {}
        erros: list[dict[str, Any]] = []
        filtraveis = set(view.colunas_filtraveis)
        for coluna, texto in consulta.filtros.items():
            if coluna not in filtraveis:
                erros.append(
                    {
                        "loc": ["query", coluna],
                        "msg": f"A coluna {coluna!r} não aceita filtro em {view.nome!r}.",
                        "type": "value_error.invalid_filter",
                    }
                )
                continue
            try:
                filtros[coluna] = _converter_filtro(view.tabela_sa.c[coluna].type, texto)
            except ValueError as exc:
                erros.append(
                    {
                        "loc": ["query", coluna],
                        "msg": f"Valor inválido para {coluna!r}: {exc}.",
                        "type": "value_error.invalid_value",
                    }
                )
        colunas = set(view.colunas)
        for termo in consulta.ordenar_por:
            if termo.removeprefix("-") not in colunas:
                erros.append(
                    {
                        "loc": ["query", "ordenar_por"],
                        "msg": f"Coluna de ordenação inválida {termo!r} em {view.nome!r}.",
                        "type": "value_error.invalid_sort",
                    }
                )
        if erros:
            raise ErroConsultaView(
                f"Parâmetros de consulta inválidos para o recurso {recurso!r}.", erros
            )

        itens = self._repositorio.listar(
            view, filtros, list(consulta.ordenar_por), consulta.limite, consulta.deslocamento
        )
        total = self._repositorio.contar(view, filtros) if consulta.incluir_total else None
        return PaginaView(
            recurso=recurso,
            itens=_proteger_itens(view, itens),
            limite=consulta.limite,
            deslocamento=consulta.deslocamento,
            total=total,
        )

    def descrever(self) -> list[DescricaoView]:
        """Devolve o catálogo declarativo das 22 views de ``api_smdhc``."""
        return descrever_views_catalogo()

    def verificar_conexao(self) -> None:
        """Delega a verificação de conectividade ao ``RepositorioLeitura``."""
        self._repositorio.verificar_conexao()
