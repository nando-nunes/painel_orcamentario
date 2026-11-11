"""Rotas ``GET /saude`` e ``GET /saude/banco``."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from smdhc_etl import __version__
from smdhc_etl.api.dependencias import obter_servico_leitura
from smdhc_etl.api.esquemas import (
    ProblemaDetalhe,
    StatusSaude,
    StatusSaudeBanco,
    resposta_problema,
)
from smdhc_etl.services.leitura import ServicoLeitura

__all__ = ["router"]

router = APIRouter(tags=["saude"])


@router.get(
    "/saude",
    response_model=StatusSaude,
    summary="Verifica se o processo da API está vivo",
)
def verificar_saude() -> StatusSaude:
    """Responde 200 imediatamente sem consultar o banco de dados."""
    return StatusSaude(versao=__version__)


@router.get(
    "/saude/banco",
    response_model=StatusSaudeBanco,
    responses={
        503: {
            "model": ProblemaDetalhe,
            "content": {"application/problem+json": {}},
            "description": "Banco de dados inacessível pelo pool de leitura.",
        }
    },
    summary="Verifica se o banco de dados responde pelo pool de leitura",
)
def verificar_saude_banco(
    request: Request,
    servico: Annotated[ServicoLeitura, Depends(obter_servico_leitura)],
) -> StatusSaudeBanco | JSONResponse:
    """Executa a verificação somente leitura no banco; devolve 200 ou 503 problem+json."""
    try:
        servico.verificar_conexao()
    except Exception as exc:
        detalhe = (
            "Verificação de conexão com o banco ainda não implementada nesta fase."
            if isinstance(exc, NotImplementedError)
            else f"Não foi possível conectar ao banco de dados ({type(exc).__name__})."
        )
        return resposta_problema(
            status=503,
            title="Banco de dados indisponível",
            detail=detalhe,
            instance=str(request.url.path),
        )
    return StatusSaudeBanco()
