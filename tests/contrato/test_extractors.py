"""Contratos estruturais dos extratores e do envelope de respostas da API-SOF."""

from __future__ import annotations

from typing import Final

import pytest
from pydantic import ValidationError

from smdhc_etl.config import Configuracao
from smdhc_etl.extractors.base import Extrator
from smdhc_etl.extractors.painel_json import LeitorArquivoPainel
from smdhc_etl.extractors.sof_api import ClienteSofApi
from smdhc_etl.extractors.sof_api_modelos import EnvelopeSof

_TOKEN_DE_TESTE: Final = "token-de-teste-nao-vaza-6a35f1"  # noqa: S105


def _exigir_extrator(extrator: Extrator) -> None:
    """Recebe apenas implementações compatíveis estruturalmente com ``Extrator``."""
    assert callable(extrator.extrair)


@pytest.mark.parametrize("classe", [ClienteSofApi, LeitorArquivoPainel])
def test_classes_satisfazem_estruturalmente_o_protocolo_extrator(
    classe: type[ClienteSofApi] | type[LeitorArquivoPainel],
) -> None:
    cfg = Configuracao(_env_file=None)
    extrator = classe(cfg)

    _exigir_extrator(extrator)


@pytest.mark.parametrize("chave_metadados", ["metadados", "metaDados", "METADADOS", "MetaDAdOs"])
def test_envelope_aceita_metadados_sem_distinguir_grafia(
    chave_metadados: str,
) -> None:
    envelope = EnvelopeSof.model_validate(
        {
            chave_metadados: {
                "txtStatus": "OK",
                "txtMensagemErro": None,
                "qtdPaginas": 2,
            },
            "lstDespesas": [{"codDespesa": "123"}],
            "correlacao": "resposta-1",
        }
    )

    assert envelope.metadados.status == "OK"
    assert envelope.metadados.mensagem_erro is None
    assert envelope.metadados.qtd_paginas == 2
    assert envelope.model_extra == {
        "lstDespesas": [{"codDespesa": "123"}],
        "correlacao": "resposta-1",
    }


def test_envelope_rejeita_ausencia_de_metadados() -> None:
    with pytest.raises(ValidationError):
        EnvelopeSof.model_validate({"lstDespesas": []})


def test_representacoes_do_cliente_nao_vazam_token_sof() -> None:
    cfg = Configuracao(_env_file=None, sof_api_token=_TOKEN_DE_TESTE)
    cliente = ClienteSofApi(cfg)

    assert _TOKEN_DE_TESTE not in repr(cliente)
    assert _TOKEN_DE_TESTE not in str(cliente)
