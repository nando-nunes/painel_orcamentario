"""Especificação de ``extractors.painel_json``: leitura, endpoint e data de extração."""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.extractors.painel_json import LeitorArquivoPainel, data_extracao, inferir_endpoint


@pytest.fixture
def arquivo_dotacoes(tmp_path: Path) -> Path:
    """Cria um JSON mínimo do PAINEL com mtime conhecido, sem depender da máquina local."""
    caminho = tmp_path / "gestao_orcamentaria_dotacoes (6).json"
    caminho.write_text(json.dumps([{"codDotacao": "123"}]), encoding="utf-8")
    instante = datetime(2026, 5, 8, 15, 30, tzinfo=UTC)
    os.utime(caminho, (instante.timestamp(), instante.timestamp()))
    return caminho


def _pedido_dotacoes(arquivo: Path) -> PedidoExtracao:
    return PedidoExtracao(
        endpoint=Endpoint.PAINEL_DOTACOES,
        parametros={"anoReferencia": "2026", "mesReferencia": "5"},
        arquivo=arquivo,
    )


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="extrair ainda é stub")
def test_extrair_arquivo_produz_uma_pagina_file(arquivo_dotacoes: Path) -> None:
    cfg = Configuracao(_env_file=None, painel_diretorio=arquivo_dotacoes.parent)

    paginas = list(LeitorArquivoPainel(cfg).extrair(_pedido_dotacoes(arquivo_dotacoes)))

    assert len(paginas) == 1
    assert paginas[0].pedido == _pedido_dotacoes(arquivo_dotacoes)
    assert paginas[0].num_pagina == 1
    assert paginas[0].payload == [{"codDotacao": "123"}]
    assert paginas[0].registros == [{"codDotacao": "123"}]


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="inferir_endpoint ainda é stub")
def test_inferir_endpoint_aceita_sufixo_de_copia_do_navegador() -> None:
    assert (
        inferir_endpoint(Path("gestao_orcamentaria_dotacoes (6).json")) is Endpoint.PAINEL_DOTACOES
    )


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="data_extracao ainda é stub")
def test_data_extracao_usa_mtime_no_fuso_configurado(arquivo_dotacoes: Path) -> None:
    assert data_extracao(arquivo_dotacoes, "America/Sao_Paulo") == date(2026, 5, 8)
