"""Rotas ``GET /v1/views`` e ``GET /v1/{recurso}``, uma por view de ``api_smdhc``.

Cada rota valida os parâmetros (422 ``application/problem+json``), consulta o ``ServicoLeitura``
e devolve a página no modelo gerado da view (``NUMERIC`` como texto).

Não importa ``smdhc_etl.db``, ``psycopg`` nem ``sqlalchemy`` diretamente (contrato do
``import-linter``).
"""

from collections.abc import Callable
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from smdhc_etl.api.dependencias import obter_operador, obter_servico_leitura
from smdhc_etl.api.esquemas import (
    ESQUEMAS_VIEWS,
    ErroParametroConsulta,
    EsquemaRecursoView,
    ProblemaDetalhe,
)
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.leitura import (
    ConsultaView,
    DescricaoView,
    ErroConsultaView,
    ServicoLeitura,
)

__all__ = ["router"]

_PARAMETROS_RESERVADOS: Final[frozenset[str]] = frozenset(
    {"limite", "deslocamento", "incluir_total", "ordenar_por"}
)

router = APIRouter(
    prefix="/v1",
    tags=["views"],
    dependencies=[Depends(obter_operador)],
)


@router.get(
    "/views",
    response_model=list[DescricaoView],
    summary="Lista o catálogo das 22 views disponíveis em api_smdhc",
)
def listar_views(
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoLeitura, Depends(obter_servico_leitura)],
) -> list[DescricaoView]:
    """Devolve os metadados (nome, recurso, colunas, filtros e ordenação) das 22 views."""
    return servico.descrever()


def _extrair_consulta(
    request: Request,
    esquema: EsquemaRecursoView,
    *,
    limite: int,
    deslocamento: int,
    incluir_total: bool,
    ordenar_por: list[str] | None,
) -> ConsultaView:
    """Valida filtros de igualdade e colunas de ordenação para ``esquema`` ou levanta 422."""
    filtros: dict[str, str] = {}
    erros: list[dict[str, Any]] = []
    filtraveis = frozenset(esquema.colunas_filtraveis)
    colunas = frozenset(esquema.colunas)

    for chave, valor in request.query_params.multi_items():
        if chave in _PARAMETROS_RESERVADOS:
            continue
        if chave not in filtraveis:
            motivo = (
                f"A coluna {chave!r} é numérica (NUMERIC) e não aceita filtro de igualdade."
                if chave in colunas
                else f"O filtro {chave!r} não existe nas colunas filtráveis de {esquema.nome!r}."
            )
            erros.append(
                {
                    "loc": ["query", chave],
                    "msg": motivo,
                    "type": "value_error.invalid_filter",
                }
            )
        else:
            filtros[chave] = valor

    lista_ordenacao: list[str] = []
    if ordenar_por:
        for item_bruto in ordenar_por:
            for parte in item_bruto.split(","):
                termo = parte.strip()
                nome_coluna = termo.removeprefix("-")
                if not nome_coluna or nome_coluna not in colunas:
                    erros.append(
                        {
                            "loc": ["query", "ordenar_por"],
                            "msg": (
                                f"Coluna de ordenação inválida {termo!r} para a view "
                                f"{esquema.nome!r}."
                            ),
                            "type": "value_error.invalid_sort",
                        }
                    )
                else:
                    lista_ordenacao.append(termo)

    if erros:
        raise ErroParametroConsulta(
            f"Parâmetros de consulta inválidos para o recurso {esquema.recurso!r}.",
            erros=erros,
        )

    return ConsultaView(
        filtros=filtros,
        ordenar_por=lista_ordenacao,
        limite=limite,
        deslocamento=deslocamento,
        incluir_total=incluir_total,
    )


def _criar_endpoint_view(esquema: EsquemaRecursoView) -> Callable[..., BaseModel]:
    """Cria a função handler tipada para ``GET /v1/<recurso>``."""

    def consultar_view(
        request: Request,
        _operador: Annotated[Operador, Depends(obter_operador)],
        servico: Annotated[ServicoLeitura, Depends(obter_servico_leitura)],
        limite: Annotated[
            int,
            Query(
                ge=1,
                le=1000,
                description="Quantidade máxima de registros retornados (1 a 1000).",
            ),
        ] = 100,
        deslocamento: Annotated[
            int,
            Query(
                ge=0,
                description="Quantidade de registros iniciais a pular (>= 0).",
            ),
        ] = 0,
        incluir_total: Annotated[
            bool,
            Query(description="Se verdadeiro, calcula e devolve o total de linhas."),
        ] = False,
        ordenar_por: Annotated[
            list[str] | None,
            Query(
                description=(
                    "Colunas para ordenação (use prefixo '-' para ordem decrescente). "
                    f"Padrão: {', '.join(esquema.ordenacao_padrao)}."
                ),
            ),
        ] = None,
    ) -> BaseModel:
        consulta = _extrair_consulta(
            request,
            esquema,
            limite=limite,
            deslocamento=deslocamento,
            incluir_total=incluir_total,
            ordenar_por=ordenar_por,
        )
        try:
            pagina = servico.listar(esquema.recurso, consulta)
        except ErroConsultaView as exc:
            raise ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc
        return esquema.modelo_pagina.model_validate(pagina.model_dump())

    consultar_view.__name__ = f"consultar_{esquema.recurso}"
    consultar_view.__qualname__ = f"consultar_{esquema.recurso}"
    consultar_view.__doc__ = (
        f"Consulta paginada somente leitura da view ``api_smdhc.{esquema.nome}``.\n\n"
        f"Colunas filtráveis por igualdade na query string: "
        f"``{', '.join(esquema.colunas_filtraveis)}``."
    )
    return consultar_view


def _registrar_rotas_views() -> None:
    for esquema in ESQUEMAS_VIEWS.values():
        router.add_api_route(
            path=f"/{esquema.recurso}",
            endpoint=_criar_endpoint_view(esquema),
            methods=["GET"],
            response_model=esquema.modelo_pagina,
            name=f"consultar_{esquema.recurso}",
            summary=f"Consulta a view {esquema.nome}",
            responses={
                422: {
                    "model": ProblemaDetalhe,
                    "content": {"application/problem+json": {}},
                    "description": "Filtro inexistente, coluna não filtrável ou limite inválido.",
                },
                503: {
                    "model": ProblemaDetalhe,
                    "content": {"application/problem+json": {}},
                    "description": "Banco de dados indisponível ou sem credencial de leitura.",
                },
            },
        )


_registrar_rotas_views()
