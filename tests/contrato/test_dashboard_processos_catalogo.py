"""Catálogo em memória de processos (``construir_catalogo``): máscara, separação e índice."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from smdhc_etl.db.repositorios.dashboard import COLUNAS_CATALOGO_EMPENHO
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    LinhaEmpenho,
    construir_catalogo,
    empenhado_liquido_da_linha,
)

CARREGADO_EM = datetime(2026, 11, 25, tzinfo=UTC)
CPF = "52998224725"  # dígitos verificadores válidos


def _linha(**sobrescritas: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "ano_empenho": 2026,
        "cod_empenho": 1,
        "data_emissao": date(2026, 3, 1),
        "num_reserva": None,
        "cod_processo": "6074202600047317",
        "cod_origem_dado": "PAINEL",
        "cod_orgao": "10",
        "desc_orgao": "Secretaria A",
        "desc_unidade": "Unidade A",
        "cod_projeto_atividade": "2001",
        "desc_projeto_atividade": "Atividade",
        "cod_elemento": "33903900",
        "desc_elemento": "Serviços",
        "desc_politica": "Política",
        "is_emenda_parlamentar": False,
        "cnpj_credor": "12345678000199",
        "credor_exibicao": "Instituto Ação",
        "objeto": None,
        "val_total_empenhado": Decimal("100.00"),
        "val_anulado_empenho": Decimal("10.00"),
        "val_empenhado_liquido": None,
        "val_liquidado": Decimal("50.00"),
        "val_liquidado_restos": None,
        "val_pago_exercicio": Decimal("20.00"),
        "val_pago_restos": None,
    }
    base.update(sobrescritas)
    assert set(base) == set(COLUNAS_CATALOGO_EMPENHO)
    return base


def test_campos_de_linha_empenho_coincidem_com_as_colunas_do_repositorio() -> None:
    assert LinhaEmpenho._fields == COLUNAS_CATALOGO_EMPENHO


def test_separa_sentinela_sem_descartar_linhas() -> None:
    linhas = [
        _linha(cod_empenho=1),
        _linha(cod_empenho=2, cod_processo="6074.2026/0004731-7"),
        _linha(cod_empenho=3, cod_processo=SEM_PROCESSO, is_emenda_parlamentar=True),
        _linha(cod_empenho=4, cod_processo=None),
    ]
    catalogo = construir_catalogo(linhas, carregado_em=CARREGADO_EM)

    assert catalogo.total_empenhos == 2
    assert len(catalogo.linhas_sem_processo) == 2
    assert catalogo.total_empenhos + len(catalogo.linhas_sem_processo) == len(linhas)
    assert list(catalogo.linhas_por_processo) == ["6074202600047317"]
    assert [p.cod_processo for p in catalogo.indice] == ["6074202600047317"]
    assert catalogo.total_processos == 1
    assert catalogo.linhas_sem_processo[0].cod_processo == SEM_PROCESSO
    assert catalogo.linhas_sem_processo[0].is_emenda_parlamentar is True
    assert catalogo.carregado_em == CARREGADO_EM
    with pytest.raises(TypeError):
        catalogo.linhas_por_processo["x"] = ()  # type: ignore[index]


def test_mascara_cpf_em_credor_textos_e_texto_de_busca() -> None:
    catalogo = construir_catalogo(
        [
            _linha(
                cnpj_credor=None,
                credor_exibicao=f"JOSE DA SILVA {CPF}",
                objeto=f"Reembolso do titular {CPF}",
                desc_projeto_atividade=f"Emenda de {CPF}",
            ),
            _linha(cod_empenho=2, cod_processo=SEM_PROCESSO, credor_exibicao=f"MARIA {CPF}"),
        ],
        carregado_em=CARREGADO_EM,
    )
    (linha,) = catalogo.linhas_por_processo["6074202600047317"]
    assert CPF not in (linha.credor_exibicao or "")
    assert CPF not in (linha.objeto or "")
    assert CPF not in (linha.desc_projeto_atividade or "")
    assert CPF not in (catalogo.linhas_sem_processo[0].credor_exibicao or "")
    (item,) = catalogo.indice
    assert CPF not in item.texto_credor
    assert CPF not in item.texto_objeto
    assert "jose da silva" in item.texto_credor


def test_indice_resume_o_processo() -> None:
    catalogo = construir_catalogo(
        [
            _linha(cod_empenho=1, ano_empenho=2025, data_emissao=date(2025, 5, 1)),
            _linha(
                cod_empenho=2,
                cod_orgao="20",
                desc_orgao="Secretaria B",
                cnpj_credor="99999999000199",
                credor_exibicao="Outra Empresa",
                val_total_empenhado=Decimal("500.00"),
                val_empenhado_liquido=Decimal("480.00"),
                objeto="Compra de Água",
                data_emissao=date(2026, 7, 1),
            ),
            _linha(cod_empenho=3, objeto="Objeto antigo", data_emissao=date(2026, 1, 1)),
        ],
        carregado_em=CARREGADO_EM,
    )
    (item,) = catalogo.indice
    assert item.anos_empenho == (2026, 2025)
    assert item.quantidade_empenhos == 3
    assert item.empenhado_liquido == Decimal("90.00") + Decimal("480.00") + Decimal("90.00")
    assert item.ultima_emissao == date(2026, 7, 1)
    assert (item.desc_orgao, item.quantidade_orgaos) == ("Secretaria B", 2)
    assert (item.credor_exibicao, item.cnpj_credor, item.quantidade_credores) == (
        "Outra Empresa",
        "99999999000199",
        2,
    )
    assert item.objeto == "Compra de Água"
    assert "outra empresa" in item.texto_credor
    assert "compra de agua" in item.texto_objeto
    assert "objeto antigo" in item.texto_objeto


def test_empenhado_liquido_usa_coluna_da_view_ou_total_menos_anulado() -> None:
    catalogo = construir_catalogo(
        [_linha(cod_empenho=1), _linha(cod_empenho=2, val_empenhado_liquido=Decimal("7.00"))],
        carregado_em=CARREGADO_EM,
    )
    linhas = catalogo.linhas_por_processo["6074202600047317"]
    liquidos = [empenhado_liquido_da_linha(x) for x in linhas]
    assert liquidos == [Decimal("90.00"), Decimal("7.00")]
