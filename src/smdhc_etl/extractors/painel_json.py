"""Leitura dos JSONs do PAINEL como uma única ``PaginaBruta`` de método ``FILE``."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import PaginaBruta, PedidoExtracao


class LeitorArquivoPainel:
    """Extrator estrutural que retém a configuração para a leitura dos arquivos do PAINEL."""

    def __init__(self, cfg: Configuracao) -> None:
        """Armazena a configuração que define o diretório e o fuso da fonte PAINEL."""
        self.cfg = cfg

    def extrair(self, pedido: PedidoExtracao) -> Iterator[PaginaBruta]:
        """Lê o JSON indicado por ``pedido``; a lógica ainda será implementada.

        A implementação validará que o pedido usa método ``FILE``, abrirá o arquivo JSON e
        produzirá exatamente uma ``PaginaBruta`` com ``num_pagina=1`` e método ``FILE``. O
        endpoint será inferido a partir do nome do arquivo e a data de extração será a data de
        modificação do arquivo convertida para ``cfg.fuso``. Essa data determina a competência,
        salvo substituição explícita pela camada de orquestração.

        Raises:
            NotImplementedError: enquanto a abertura, a conversão do JSON e a criação da página
                não forem implementadas.
        """
        raise NotImplementedError


def inferir_endpoint(caminho: Path) -> Endpoint:
    """Infere o ``Endpoint`` PAINEL pelo nome de ``caminho``; a lógica ainda será implementada.

    A implementação normalizará o nome-base do JSON antes de consultar os endpoints de arquivo.
    Ela aceitará o sufixo de cópia que navegadores acrescentam, como em
    ``gestao_orcamentaria_dotacoes (6).json``, que identifica ``Endpoint.PAINEL_DOTACOES``.
    Nomes não mapeáveis deverão gerar um erro explícito, sem escolher outro endpoint por
    aproximação.

    Raises:
        NotImplementedError: enquanto a normalização e o mapeamento não forem implementados.
    """
    raise NotImplementedError


def data_extracao(caminho: Path, fuso: str) -> date:
    """Obtém a data de extração de ``caminho`` no fuso IANA informado; ainda é um stub.

    A implementação lerá a data de modificação do arquivo e a converterá para ``fuso`` antes de
    extrair a parte de data. Assim, a competência do JSON corresponde ao mês da extração no
    horário local, inclusive quando a modificação estiver perto da meia-noite UTC.

    Raises:
        NotImplementedError: enquanto a leitura de metadados e a conversão de fuso não forem
            implementadas.
    """
    raise NotImplementedError
