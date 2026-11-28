"""Esquemas HTTP: erros ``application/problem+json`` (RFC 9457) e ``NUMERIC`` como string.

Também gera dinamicamente os modelos Pydantic de linha e de página para cada uma das 22 views de
``api_smdhc`` a partir de ``EspecView`` (em ``smdhc_etl.db.schema_api``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Any, Final

from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, WithJsonSchema, create_model
from sqlalchemy import BigInteger, Boolean, Column, Date, DateTime, Integer, Numeric, SmallInteger

from smdhc_etl.db.schema_api import VIEWS_API, EspecView
from smdhc_etl.errors import ErroIntegridadeInterna
from smdhc_etl.utils.lgpd import mascarar_caminho

__all__ = [
    "ESQUEMAS_VIEWS",
    "MEDIA_TYPE_PROBLEMA",
    "MODELOS_LINHA_VIEW",
    "MODELOS_PAGINA_VIEW",
    "ErroParametroConsulta",
    "EsquemaRecursoView",
    "ProblemaDetalhe",
    "StatusSaude",
    "StatusSaudeBanco",
    "gerar_modelo_linha",
    "gerar_modelo_pagina",
    "resposta_problema",
]

MEDIA_TYPE_PROBLEMA: Final = "application/problem+json"
"""Media type padrão de respostas de erro conforme RFC 9457."""


class ProblemaDetalhe(BaseModel):
    """Representação RFC 9457 (``application/problem+json``) para respostas de erro HTTP."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: str = Field(default="about:blank", description="URI que identifica o tipo do problema.")
    title: str = Field(description="Resumo curto e legível do tipo do problema.")
    status: int = Field(ge=100, le=599, description="Código de status HTTP.")
    detail: str | None = Field(
        default=None, description="Explicação específica desta ocorrência do problema."
    )
    instance: str | None = Field(
        default=None, description="URI de referência da requisição que originou o problema."
    )
    erros: list[dict[str, Any]] | None = Field(
        default=None, description="Detalhes estruturados de erros de validação (422)."
    )


class ErroParametroConsulta(Exception):
    """Erro de validação nos parâmetros de consulta de uma view (traduzido em HTTP 422)."""

    def __init__(self, detalhe: str, *, erros: list[dict[str, Any]] | None = None) -> None:
        super().__init__(detalhe)
        self.detalhe = detalhe
        self.erros = erros


class StatusSaude(BaseModel):
    """Resposta de ``GET /saude`` indicando que o processo HTTP está ativo."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    status: str = "ok"
    servico: str = "smdhc-etl"
    versao: str


class StatusSaudeBanco(BaseModel):
    """Resposta de ``GET /saude/banco`` quando o pool de leitura responde com sucesso."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    status: str = "ok"
    banco: str = "conectado"


def resposta_problema(
    *,
    status: int,
    title: str,
    detail: str | None = None,
    instance: str | None = None,
    type_uri: str = "about:blank",
    erros: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Cria uma ``JSONResponse`` serializada como ``application/problem+json`` (RFC 9457).

    ``instance`` passa por ``mascarar_caminho``: um CPF (pontuado ou de 11 dígitos) que chegou no
    caminho da requisição não volta no corpo do erro.
    """
    problema = ProblemaDetalhe(
        type=type_uri,
        title=title,
        status=status,
        detail=detail,
        instance=None if instance is None else mascarar_caminho(instance),
        erros=erros,
    )
    return JSONResponse(
        status_code=status,
        content=problema.model_dump(exclude_none=True),
        media_type=MEDIA_TYPE_PROBLEMA,
    )


def _criar_validador_numeric(escala: int) -> Callable[[object], str]:
    """Cria um validador que formata ``Decimal`` com ``escala`` casas e rejeita ``float``/NaN."""

    def _validar(valor: object) -> str:
        if isinstance(valor, Decimal):
            if not valor.is_finite():
                raise ValueError("Valor Decimal não finito (NaN ou Infinity) não é permitido.")
            return f"{valor:.{escala}f}"
        if isinstance(valor, str):
            return valor
        if isinstance(valor, float) or (isinstance(valor, int) and not isinstance(valor, bool)):
            if isinstance(valor, float) and not math.isfinite(valor):
                raise ValueError("Valor numérico não finito não é permitido.")
            raise ValueError("Coluna NUMERIC deve ser fornecida como Decimal ou string.")
        raise ValueError(f"Tipo inválido para coluna NUMERIC: {type(valor).__name__}")

    return _validar


def _tipo_pydantic_coluna(coluna: Column[Any]) -> Any:
    """Mapeia o tipo SQLAlchemy de ``coluna`` para a anotação Pydantic do modelo de resposta."""
    tipo_sa = coluna.type
    if isinstance(tipo_sa, Numeric):
        escala = tipo_sa.scale if tipo_sa.scale is not None else 2
        tipo_numeric_str = Annotated[
            str,
            BeforeValidator(_criar_validador_numeric(escala)),
            WithJsonSchema(
                {
                    "type": "string",
                    "description": f"Valor decimal serializado como texto ({escala} casas).",
                    "examples": [f"0.{'0' * escala}"],
                }
            ),
        ]
        return tipo_numeric_str | None
    if isinstance(tipo_sa, Boolean):
        return bool | None
    if isinstance(tipo_sa, (BigInteger, Integer, SmallInteger)):
        return int | None
    if isinstance(tipo_sa, DateTime):
        return datetime | None
    if isinstance(tipo_sa, Date):
        return date | None
    return str | None


def _nome_pascal(recurso: str) -> str:
    """Converte ``dotacao_atual`` em ``DotacaoAtual`` para nomear os modelos gerados."""
    return "".join(parte.capitalize() for parte in recurso.split("_") if parte)


def gerar_modelo_linha(view: EspecView) -> type[BaseModel]:
    """Gera o modelo Pydantic de uma linha de ``view`` com ``NUMERIC`` serializado como ``str``."""
    if not view.colunas:
        raise ErroIntegridadeInterna(f"A view {view.nome!r} não possui colunas declaradas.")
    campos: dict[str, Any] = {}
    for coluna in view.tabela_sa.columns:
        anotacao = _tipo_pydantic_coluna(coluna)
        campos[coluna.name] = (anotacao, Field(default=None))
    nome_modelo = f"Linha{_nome_pascal(view.recurso)}"
    return create_model(
        nome_modelo,
        __config__=ConfigDict(extra="forbid"),
        **campos,
    )


def gerar_modelo_pagina(
    view: EspecView, modelo_linha: type[BaseModel] | None = None
) -> type[BaseModel]:
    """Gera o modelo Pydantic paginado de resposta para ``GET /v1/<recurso>``."""
    linha = modelo_linha if modelo_linha is not None else gerar_modelo_linha(view)
    nome_modelo = f"Pagina{_nome_pascal(view.recurso)}"
    tipo_lista_linhas: Any = list[linha]  # type: ignore[valid-type]
    return create_model(
        nome_modelo,
        __config__=ConfigDict(extra="forbid"),
        recurso=(str, Field(default=view.recurso, description="Nome do recurso da view.")),
        itens=(
            tipo_lista_linhas,
            Field(default_factory=list, description=f"Registros da view {view.nome}."),
        ),
        limite=(int, Field(ge=1, le=1000, description="Limite aplicado na página.")),
        deslocamento=(int, Field(ge=0, description="Deslocamento aplicado na página.")),
        total=(
            int | None,
            Field(default=None, ge=0, description="Total de registros quando solicitado."),
        ),
    )


@dataclass(frozen=True, slots=True)
class EsquemaRecursoView:
    """Metadados e modelos Pydantic prontos para registrar a rota ``GET /v1/<recurso>``."""

    nome: str
    recurso: str
    colunas: tuple[str, ...]
    colunas_filtraveis: tuple[str, ...]
    colunas_numeric: tuple[str, ...]
    ordenacao_padrao: tuple[str, ...]
    modelo_linha: type[BaseModel]
    modelo_pagina: type[BaseModel]


def _construir_esquemas() -> Mapping[str, EsquemaRecursoView]:
    mapa: dict[str, EsquemaRecursoView] = {}
    for view in VIEWS_API.values():
        modelo_linha = gerar_modelo_linha(view)
        modelo_pagina = gerar_modelo_pagina(view, modelo_linha)
        colunas_numeric = tuple(
            col.name for col in view.tabela_sa.columns if isinstance(col.type, Numeric)
        )
        mapa[view.recurso] = EsquemaRecursoView(
            nome=view.nome,
            recurso=view.recurso,
            colunas=view.colunas,
            colunas_filtraveis=view.colunas_filtraveis,
            colunas_numeric=colunas_numeric,
            ordenacao_padrao=view.ordenacao_padrao,
            modelo_linha=modelo_linha,
            modelo_pagina=modelo_pagina,
        )
    return MappingProxyType(mapa)


ESQUEMAS_VIEWS: Final[Mapping[str, EsquemaRecursoView]] = _construir_esquemas()
"""Esquemas das 22 views de ``api_smdhc`` indexados por ``recurso`` (sem prefixo ``vw_``)."""

MODELOS_LINHA_VIEW: Final[Mapping[str, type[BaseModel]]] = MappingProxyType(
    {recurso: esq.modelo_linha for recurso, esq in ESQUEMAS_VIEWS.items()}
)
"""Modelos Pydantic de item por ``recurso``."""

MODELOS_PAGINA_VIEW: Final[Mapping[str, type[BaseModel]]] = MappingProxyType(
    {recurso: esq.modelo_pagina for recurso, esq in ESQUEMAS_VIEWS.items()}
)
"""Modelos Pydantic de página por ``recurso``."""
