"""Testes de contrato da CLI ``smdhc-etl`` (Task 12)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from smdhc_etl.bootstrap import criar_contexto_etl
from smdhc_etl.cli import (
    CODIGO_ERRO,
    CODIGO_PARCIAL,
    CODIGO_SUCESSO,
    CODIGO_USO_INVALIDO,
    FACTORY_APP,
    main,
)
from smdhc_etl.config import Configuracao
from smdhc_etl.domain.enums import StatusCarga
from smdhc_etl.domain.modelos import ContagensCarga, ResumoCarga
from smdhc_etl.pipelines.base import PedidoCarga


@pytest.mark.parametrize(
    "argv",
    [
        ["--help"],
        ["carregar", "--help"],
        ["carregar", "painel", "--help"],
        ["carregar", "sof", "--help"],
        ["carregar", "competencia", "--help"],
        ["status", "--help"],
        ["verificar-banco", "--help"],
        ["api", "--help"],
        ["api", "servir", "--help"],
    ],
)
def test_help_de_todos_os_subcomandos_sai_com_zero(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = main(argv)
    capturado = capsys.readouterr()
    assert codigo == CODIGO_SUCESSO
    assert "usage: smdhc-etl" in capturado.out


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["carregar"],
        ["carregar", "sof", "--endpoint", "empenhos", "--ano", "2026", "--mes", "13"],
        ["carregar", "sof", "--endpoint", "empenhos", "--ano", "2026", "--mes", "0"],
        ["carregar", "sof", "--endpoint", "empenhos", "--ano", "2002", "--mes", "1"],
        ["carregar", "sof", "--endpoint", "empenhos", "--ano", "2026"],  # falta --mes obrigatório
        ["carregar", "sof", "--endpoint", "PAINEL_DOTACOES", "--ano", "2026", "--mes", "1"],
        ["carregar", "painel", "arq.csv", "--endpoint", "empenhos"],
        ["carregar", "painel", "arq.csv", "--data-extracao", "2026-13-01"],
        ["carregar", "painel", "arq.csv", "--data-extracao", "2002-12-31"],
        ["carregar", "painel", "arq.csv", "--finalidade", "INVALIDA"],
        ["carregar", "competencia", "--ano", "2026", "--mes", "13"],
        ["status", "--ultimas", "0"],
        ["status", "--id-carga", "-1"],
        ["api", "servir", "--porta", "70000"],
    ],
)
def test_argumentos_invalidos_saem_com_codigo_2(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = main(argv)
    _ = capsys.readouterr()
    assert codigo == CODIGO_USO_INVALIDO


@pytest.mark.parametrize(
    "argv",
    [
        [
            "carregar",
            "painel",
            "/home/ubuntu/gestao_orcamentaria_reservas.csv",
            "--data-extracao",
            "2026-10-31",
        ],
        [
            "carregar",
            "painel",
            "dotacoes.csv",
            "--endpoint",
            "PAINEL_DOTACOES",
        ],
        [
            "carregar",
            "sof",
            "--endpoint",
            "empenhos",
            "--ano",
            "2026",
            "--mes",
            "10",
        ],
        [
            "carregar",
            "sof",
            "--endpoint",
            "empresas",
            "--ano",
            "2026",
        ],
        [
            "carregar",
            "competencia",
            "--ano",
            "2026",
            "--mes",
            "10",
        ],
        ["status"],
        ["verificar-banco"],
    ],
)
def test_execucao_sem_credencial_ou_sem_arquivo_sai_com_1_e_mensagem_de_erro(
    argv: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem ``SMDHC_DB_ESCRITA_SENHA`` (ou sem o arquivo do PAINEL), nada conecta e sai com 1."""
    monkeypatch.delenv("SMDHC_DB_ESCRITA_SENHA", raising=False)
    codigo = main(
        argv,
        fabrica_contexto=lambda: criar_contexto_etl(Configuracao(_env_file=None)),
    )
    capturado = capsys.readouterr()
    assert codigo == CODIGO_ERRO
    assert "smdhc-etl: erro:" in capturado.err
    assert "SMDHC_DB_ESCRITA_SENHA" in capturado.err or "dotacoes.csv" in capturado.err


def test_arquivo_do_painel_sem_endpoint_reconhecivel_sai_com_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    codigo = main(
        ["carregar", "painel", "planilha_qualquer.csv"],
        fabrica_contexto=lambda: criar_contexto_etl(Configuracao(_env_file=None)),
    )
    assert codigo == CODIGO_USO_INVALIDO
    assert "--endpoint" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("status_carga", "codigo_esperado"),
    [
        (StatusCarga.SUCESSO, CODIGO_SUCESSO),
        (StatusCarga.PARCIAL, CODIGO_PARCIAL),
        (StatusCarga.ERRO, CODIGO_ERRO),
    ],
)
def test_codigos_de_saida_refletem_status_do_resumo_de_carga(
    status_carga: StatusCarga, codigo_esperado: int
) -> None:
    resumo = ResumoCarga(
        id_carga=1,
        codigos_execucao=["PAINEL:PAINEL_RESERVAS:2026-10:12345678"],
        status=status_carga,
        contagens=ContagensCarga(),
        mensagens=[],
    )
    pedidos: list[PedidoCarga] = []
    ctx = criar_contexto_etl(Configuracao(_env_file=None))

    def _executar_falso(pedido: PedidoCarga) -> ResumoCarga:
        pedidos.append(pedido)
        return resumo

    with patch.object(ctx, "executar_pedido", side_effect=_executar_falso):
        codigo = main(
            [
                "carregar",
                "painel",
                "gestao_orcamentaria_reservas.csv",
                "--data-extracao",
                "2026-10-31",
            ],
            fabrica_contexto=lambda: ctx,
        )
    assert codigo == codigo_esperado
    assert len(pedidos) == 1
    assert pedidos[0].arquivo == Path("gestao_orcamentaria_reservas.csv")


def test_api_servir_chama_uvicorn_pela_string_da_factory() -> None:
    chamadas: list[dict[str, Any]] = []

    def _uvicorn_falso(app: str, **kwargs: Any) -> None:
        chamadas.append({"app": app, **kwargs})

    with patch("smdhc_etl.cli.uvicorn.run", side_effect=_uvicorn_falso):
        codigo = main(["api", "servir", "--host", "127.0.0.1", "--porta", "8080"])

    assert codigo == CODIGO_SUCESSO
    assert chamadas == [
        {
            "app": FACTORY_APP,
            "host": "127.0.0.1",
            "port": 8080,
            "factory": True,
        }
    ]
