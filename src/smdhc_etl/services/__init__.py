"""Serviços de leitura e de cadastro, independentes dos pipelines."""

from smdhc_etl.services.cadastro_contratos import (
    ComandoCadastroContrato,
    Operador,
    ResultadoMutacao,
    ServicoCadastroContratos,
    ServicoCadastroContratosPadrao,
)
from smdhc_etl.services.leitura import (
    VIEWS_POR_RECURSO,
    ConsultaView,
    DescricaoView,
    PaginaView,
    ServicoLeitura,
    ServicoLeituraPadrao,
    descrever_views_catalogo,
)

__all__ = [
    "VIEWS_POR_RECURSO",
    "ComandoCadastroContrato",
    "ConsultaView",
    "DescricaoView",
    "Operador",
    "PaginaView",
    "ResultadoMutacao",
    "ServicoCadastroContratos",
    "ServicoCadastroContratosPadrao",
    "ServicoLeitura",
    "ServicoLeituraPadrao",
    "descrever_views_catalogo",
]
