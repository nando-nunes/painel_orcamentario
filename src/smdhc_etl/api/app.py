"""``create_app``: factory da aplicação FastAPI; o ``lifespan`` abre o pool de leitura."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from smdhc_etl import __version__
from smdhc_etl.api.esquemas import ErroParametroConsulta, resposta_problema
from smdhc_etl.api.rotas import dashboard, painel, saude, views
from smdhc_etl.bootstrap import ContextoApi, criar_contexto_api
from smdhc_etl.config import Configuracao
from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.dashboard import (
    ErroCatalogoProcessosIndisponivel,
    ErroDadosDashboard,
    ErroFornecedorNaoEncontrado,
    ErroProcessoNaoEncontrado,
)

__all__ = ["create_app"]


def create_app(
    cfg: Configuracao | None = None,
    contexto: ContextoApi | None = None,
) -> FastAPI:
    """Cria e configura a aplicação FastAPI de leitura do dashboard.

    - Abre o pool de leitura no ``lifespan`` com ``wait=False`` e o fecha no encerramento.
    - Registra as rotas ``/saude``, ``/saude/banco``, ``/v1/views``, as 22 rotas tipadas
      ``/v1/{recurso}`` e as três rotas ``/v1/dashboard/*`` (somente ``GET``).
    - Traduz ``ErroProcessoNaoEncontrado`` e ``ErroFornecedorNaoEncontrado`` em 404 e
      ``ErroCatalogoProcessosIndisponivel`` em 503.
    - Padroniza todas as respostas de erro em ``application/problem+json`` (RFC 9457).
    """
    ctx = contexto if contexto is not None else criar_contexto_api(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.contexto = ctx
        ctx.abrir()
        try:
            yield
        finally:
            ctx.fechar()

    app = FastAPI(
        title="SMDHC Orçamento API",
        description="API pública somente leitura sobre as 22 views de api_smdhc (DW SMDHC v5.1.0).",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.contexto = ctx

    if ctx.cfg.api_cors_origens:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(ctx.cfg.api_cors_origens),
            allow_credentials=False,
            allow_methods=["GET"],
            allow_headers=["Authorization", "Accept", "Content-Type"],
        )

    @app.exception_handler(ErroParametroConsulta)
    async def _tratar_erro_parametro_consulta(
        request: Request, exc: ErroParametroConsulta
    ) -> JSONResponse:
        return resposta_problema(
            status=422,
            title="Parâmetros de consulta inválidos",
            detail=exc.detalhe,
            instance=str(request.url.path),
            erros=exc.erros,
        )

    @app.exception_handler(RequestValidationError)
    async def _tratar_erro_validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
        erros_limpos = [
            {
                "loc": list(erro.get("loc", ())),
                "msg": str(erro.get("msg", "")),
                "type": str(erro.get("type", "")),
            }
            for erro in exc.errors()
        ]
        return resposta_problema(
            status=422,
            title="Parâmetros de consulta inválidos",
            detail="A requisição contém parâmetros inválidos.",
            instance=str(request.url.path),
            erros=erros_limpos,
        )

    @app.exception_handler(ErroConfiguracao)
    async def _tratar_erro_configuracao(request: Request, exc: ErroConfiguracao) -> JSONResponse:
        return resposta_problema(
            status=503,
            title="Banco de dados indisponível",
            detail=str(exc),
            instance=str(request.url.path),
        )

    @app.exception_handler(ErroDadosDashboard)
    async def _tratar_erro_dados_dashboard(
        request: Request, exc: ErroDadosDashboard
    ) -> JSONResponse:
        return resposta_problema(
            status=500,
            title="Dados inconsistentes na fonte",
            detail=str(exc),
            instance=str(request.url.path),
        )

    @app.exception_handler(ErroProcessoNaoEncontrado)
    async def _tratar_erro_processo_nao_encontrado(
        request: Request, exc: ErroProcessoNaoEncontrado
    ) -> JSONResponse:
        return resposta_problema(
            status=404,
            title="Processo não encontrado",
            detail=str(exc),
            instance=str(request.url.path),
        )

    @app.exception_handler(ErroFornecedorNaoEncontrado)
    async def _tratar_erro_fornecedor_nao_encontrado(
        request: Request, exc: ErroFornecedorNaoEncontrado
    ) -> JSONResponse:
        # Texto fixo: o documento pedido não é ecoado em ``detail`` (``str(exc)`` o traria).
        return resposta_problema(
            status=404,
            title="Fornecedor não encontrado",
            detail="O fornecedor informado não consta nos empenhos.",
            instance=str(request.url.path),
        )

    @app.exception_handler(ErroCatalogoProcessosIndisponivel)
    async def _tratar_erro_catalogo_processos_indisponivel(
        request: Request, exc: ErroCatalogoProcessosIndisponivel
    ) -> JSONResponse:
        # Texto fixo: a exceção original (que pode trazer SQL) não vai para o cliente.
        return resposta_problema(
            status=503,
            title="Catálogo de processos indisponível",
            detail="O catálogo de processos não pôde ser carregado. Tente novamente em instantes.",
            instance=str(request.url.path),
        )

    @app.exception_handler(Exception)
    async def _tratar_erro_interno(request: Request, exc: Exception) -> JSONResponse:
        return resposta_problema(
            status=500,
            title="Erro interno",
            detail=f"Falha ao processar a requisição ({type(exc).__name__}).",
            instance=str(request.url.path),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _tratar_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detalhe = exc.detail if isinstance(exc.detail, str) else "Erro ao processar a requisição."
        return resposta_problema(
            status=exc.status_code,
            title="Erro na requisição HTTP",
            detail=detalhe,
            instance=str(request.url.path),
        )

    app.include_router(painel.router_raiz)
    app.include_router(saude.router)
    app.include_router(painel.router)
    app.include_router(views.router)
    app.include_router(dashboard.router)
    return app
