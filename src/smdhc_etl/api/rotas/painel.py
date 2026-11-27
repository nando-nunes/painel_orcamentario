"""Rotas do Painel Gráfico de Cargas e Auditoria ETL (``/painel`` e ``/painel/api/*``).

Não importa ``smdhc_etl.db``, ``psycopg`` nem ``sqlalchemy`` diretamente (contrato do
``import-linter``).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from smdhc_etl.api.dependencias import obter_operador, obter_servico_painel
from smdhc_etl.api.painel_html import HTML_PAINEL
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.painel_cargas import (
    FormatoExportacao,
    ServicoPainelCargas,
    TipoExportacao,
)

__all__ = ["router", "router_raiz"]

router_raiz = APIRouter(include_in_schema=False)


@router_raiz.get("/")
def redirecionar_raiz() -> RedirectResponse:
    """Redireciona a raiz ``/`` para a interface gráfica ``/painel``."""
    return RedirectResponse(url="/painel", status_code=307)


router = APIRouter(
    prefix="/painel",
    tags=["painel"],
    dependencies=[Depends(obter_operador)],
)


@router.get(
    "",
    response_class=HTMLResponse,
    summary="Interface gráfica Web de resultados das cargas e explorador do DW",
)
def exibir_painel(
    _operador: Annotated[Operador, Depends(obter_operador)],
) -> HTMLResponse:
    """Entrega o painel gráfico HTML/JS autocontido das cargas de ETL."""
    return HTMLResponse(content=HTML_PAINEL)


@router.get(
    "/api/resumo",
    summary="Resumo consolidado das cargas, KPIs, cobertura de endpoints e contagens de dw_smdhc",
)
def obter_resumo_painel(
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoPainelCargas, Depends(obter_servico_painel)],
    ultimas: Annotated[
        int,
        Query(ge=1, le=1000, description="Quantidade máxima de cargas recentes a retornar."),
    ] = 200,
) -> dict[str, Any]:
    """Devolve KPIs, lista de cargas, matriz dos 28 endpoints e contagens das tabelas do DW."""
    return servico.obter_resumo(ultimas=ultimas)


@router.get(
    "/api/cargas/{id_carga}",
    summary="Detalhamento das requisições e dos registros rejeitados de uma carga",
)
def obter_detalhe_carga(
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoPainelCargas, Depends(obter_servico_painel)],
    id_carga: Annotated[int, Path(ge=1, description="Identificador da carga (id_carga).")],
    limite_itens: Annotated[
        int,
        Query(ge=1, le=2000, description="Limite de requisições e rejeições retornadas."),
    ] = 500,
) -> dict[str, Any]:
    """Devolve os metadados da carga, suas requisições e os registros rejeitados."""
    detalhe = servico.detalhar_carga(id_carga, limite_itens=limite_itens)
    if detalhe.get("carga") is None:
        raise HTTPException(status_code=404, detail=f"Carga {id_carga} não encontrada.")
    return detalhe


@router.get(
    "/api/exportar/{tipo}",
    summary="Exporta histórico de cargas, requisições ou erros de carga em JSON ou CSV",
)
def exportar_dados_painel(
    _operador: Annotated[Operador, Depends(obter_operador)],
    servico: Annotated[ServicoPainelCargas, Depends(obter_servico_painel)],
    tipo: Annotated[
        TipoExportacao,
        Path(description="Conjunto de dados a exportar: cargas, requisicoes ou erros."),
    ],
    formato: Annotated[
        FormatoExportacao,
        Query(description="Formato do arquivo exportado: json ou csv."),
    ] = "json",
    id_carga: Annotated[
        int | None,
        Query(ge=1, description="Filtra por uma carga específica (id_carga), quando informado."),
    ] = None,
    limite: Annotated[
        int | None,
        Query(
            ge=1,
            le=100000,
            description=(
                "Quantidade máxima de linhas (1 a 100000). Sem limite: com id_carga, exporta a "
                "carga inteira; sem id_carga, as 1000 linhas mais recentes."
            ),
        ),
    ] = None,
) -> Response:
    """Gera download em JSON ou CSV do histórico de cargas, das requisições ou dos erros."""
    conteudo, media_type, nome_arquivo = servico.exportar(
        tipo,
        formato=formato,
        id_carga=id_carga,
        limite=limite,
    )
    return Response(
        content=conteudo,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )
