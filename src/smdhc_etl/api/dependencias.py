"""Dependências do FastAPI, incluindo ``obter_operador``, o ponto único de autenticação."""

from typing import Annotated, cast

from fastapi import Depends, Request

from smdhc_etl.bootstrap import ContextoApi
from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.cadastro_contratos import Operador
from smdhc_etl.services.dashboard import ServicoDashboard
from smdhc_etl.services.leitura import ServicoLeitura
from smdhc_etl.services.painel_cargas import ServicoPainelCargas

__all__ = [
    "obter_contexto",
    "obter_operador",
    "obter_servico_dashboard",
    "obter_servico_leitura",
    "obter_servico_painel",
]


def obter_contexto(request: Request) -> ContextoApi:
    """Recupera o ``ContextoApi`` anexado ao estado da aplicação FastAPI."""
    return cast(ContextoApi, request.app.state.contexto)


def obter_operador(
    contexto: Annotated[ContextoApi, Depends(obter_contexto)],
) -> Operador:
    """Ponto único de autenticação das rotas ``/v1``.

    Nesta fase devolve o operador configurado em ``SMDHC_OPERADOR_LOCAL`` sem exigir login;
    futuramente validará o token Bearer do Microsoft Entra ID neste mesmo ponto.
    """
    return contexto.operador_local


def obter_servico_leitura(
    contexto: Annotated[ContextoApi, Depends(obter_contexto)],
) -> ServicoLeitura:
    """Fornece o ``ServicoLeitura`` configurado no contexto da aplicação."""
    return contexto.servico_leitura


def obter_servico_painel(
    contexto: Annotated[ContextoApi, Depends(obter_contexto)],
) -> ServicoPainelCargas:
    """Fornece o ``ServicoPainelCargas`` configurado no contexto da aplicação."""
    if contexto.servico_painel is None:
        contexto.cfg.credenciais_escrita()
        raise ErroConfiguracao("O serviço do painel de cargas não está configurado no contexto.")
    return contexto.servico_painel


def obter_servico_dashboard(
    contexto: Annotated[ContextoApi, Depends(obter_contexto)],
) -> ServicoDashboard:
    """Fornece o ``ServicoDashboard`` (Visão Executiva), que lê ``api_smdhc`` pelo pool de leitura.

    Sem a credencial de leitura, levanta ``ErroConfiguracao`` (a API responde 503).
    """
    if contexto.servico_dashboard is None:
        contexto.cfg.credenciais_leitura()
        raise ErroConfiguracao("O serviço do dashboard não está configurado no contexto.")
    return contexto.servico_dashboard
