"""Especificação de ``extractors.painel_json``: leitura, endpoint e data de extração."""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from smdhc_etl.config import Configuracao
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.enums import MetodoRequisicao, StatusSof
from smdhc_etl.domain.modelos import PedidoExtracao
from smdhc_etl.errors import ErroCarga, ErroConfiguracao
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


def test_extrair_arquivo_produz_uma_pagina_file(arquivo_dotacoes: Path) -> None:
    cfg = Configuracao(_env_file=None, painel_diretorio=arquivo_dotacoes.parent)

    paginas = list(LeitorArquivoPainel(cfg).extrair(_pedido_dotacoes(arquivo_dotacoes)))

    assert len(paginas) == 1
    assert paginas[0].pedido == _pedido_dotacoes(arquivo_dotacoes)
    assert paginas[0].num_pagina == 1
    assert paginas[0].metodo is MetodoRequisicao.FILE
    assert paginas[0].status_sof is StatusSof.OK
    assert paginas[0].payload == [{"codDotacao": "123"}]
    assert paginas[0].registros == [{"codDotacao": "123"}]


def test_inferir_endpoint_aceita_sufixo_de_copia_do_navegador() -> None:
    assert (
        inferir_endpoint(Path("gestao_orcamentaria_dotacoes (6).json")) is Endpoint.PAINEL_DOTACOES
    )


def test_data_extracao_usa_mtime_no_fuso_configurado(arquivo_dotacoes: Path) -> None:
    assert data_extracao(arquivo_dotacoes, "America/Sao_Paulo") == date(2026, 5, 8)


@pytest.mark.parametrize(
    ("nome_arquivo", "esperado"),
    [
        ("dotacoes.json", Endpoint.PAINEL_DOTACOES),
        ("gestao_orcamentaria_reservas (12).json", Endpoint.PAINEL_RESERVAS),
        ("gestao_orcamentaria_empenhos.json", Endpoint.PAINEL_EMPENHOS),
        ("gestao_orcamentaria_liquidacoes (1).json", Endpoint.PAINEL_LIQUIDACOES),
    ],
)
def test_inferir_endpoint_mapeia_os_quatro_arquivos_e_rejeita_desconhecido(
    nome_arquivo: str, esperado: Endpoint
) -> None:
    assert inferir_endpoint(Path(nome_arquivo)) is esperado
    with pytest.raises(ErroCarga):
        inferir_endpoint(Path("arquivo_desconhecido.json"))


def test_data_extracao_converte_mtime_perto_da_meia_noite_utc(tmp_path: Path) -> None:
    caminho = tmp_path / "dotacoes.json"
    caminho.write_text("[]", encoding="utf-8")
    # 2026-05-01 01:30 UTC corresponde a 2026-04-30 22:30 em America/Sao_Paulo (-03:00).
    instante = datetime(2026, 5, 1, 1, 30, tzinfo=UTC)
    os.utime(caminho, (instante.timestamp(), instante.timestamp()))

    assert data_extracao(caminho, "America/Sao_Paulo") == date(2026, 4, 30)
    with pytest.raises(ErroConfiguracao):
        data_extracao(caminho, "Fuso/Inexistente")


def test_extrair_arquivo_converte_numeros_decimais_para_decimal(tmp_path: Path) -> None:
    caminho = tmp_path / "gestao_orcamentaria_liquidacoes.json"
    caminho.write_text('[{"ORGAOUNIDADE": 78.1}]', encoding="utf-8")
    cfg = Configuracao(_env_file=None, painel_diretorio=tmp_path)
    pedido = PedidoExtracao(
        endpoint=Endpoint.PAINEL_LIQUIDACOES,
        parametros={"anoReferencia": "2026"},
        arquivo=caminho,
    )

    (pagina,) = list(LeitorArquivoPainel(cfg).extrair(pedido))

    assert pagina.registros == [{"ORGAOUNIDADE": Decimal("78.1")}]
    assert type(pagina.registros[0]["ORGAOUNIDADE"]) is Decimal
