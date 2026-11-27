"""Núcleo puro de ``services/dashboard_processos``: consulta, busca, resumo e situação da nota.

O catálogo (máscara, separação da sentinela, índice) tem testes próprios em
``test_dashboard_processos_catalogo.py``; aqui o catálogo só alimenta a busca.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from test_dashboard_processos_catalogo import CPF, _linha

from smdhc_etl.services.dashboard import ErroConsultaDashboard
from smdhc_etl.services.dashboard_processos import (
    MIN_CARACTERES_BUSCA,
    SEM_PROCESSO,
    CatalogoProcessos,
    ConsultaClassificada,
    LinhaEmpenho,
    buscar,
    classificar_consulta,
    construir_catalogo,
    formatar_numero_sei,
    mapear_contratos,
    montar_avisos,
    normalizar_busca,
    normalizar_processo,
    paginar_empenhos,
    resumir_financeiro,
    secao_compromissos_indisponivel,
    secao_contratos_indisponivel,
    secao_liquidacoes_indisponivel,
    situacao_empenho,
    variantes_processo,
)

CARREGADO_EM = datetime(2026, 11, 25, tzinfo=UTC)
COD = "6074202600047317"


def _catalogo(*linhas: dict[str, Any]) -> CatalogoProcessos:
    return construir_catalogo(list(linhas), carregado_em=CARREGADO_EM)


def _empenho(**sobrescritas: Any) -> LinhaEmpenho:
    catalogo = _catalogo(_linha(**sobrescritas))
    (linha,) = catalogo.linhas_por_processo[COD]
    return linha


def _linhas(*linhas: dict[str, Any]) -> list[LinhaEmpenho]:
    catalogo = _catalogo(*linhas)
    return list(catalogo.linhas_por_processo[COD])


def _contrato(**sobrescritas: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nk_contrato": "C1",
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
        "desc_orgao": "Secretaria A",
        "objeto": "Serviços",
        "data_assinatura": date(2026, 1, 5),
        "data_inicio_vigencia": date(2026, 1, 6),
        "data_fim_vigencia": date(2027, 1, 5),
        "valor_principal": Decimal("1000.00"),
        "valor_aditamentos": None,
        "valor_reajustes": None,
        "valor_anulacao": None,
    }
    base.update(sobrescritas)
    return base


# --- Normalização e formatação ---------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "6074.2026/0004731-7",  # formatado
        "6074202600047317",  # só dígitos
        " 6074 2026 0004731 7 ",  # com espaços
        "6074-2026.0004731/7",  # separadores fora do lugar
    ],
)
def test_normalizar_processo_aceita_16_digitos_com_ou_sem_separadores(texto: str) -> None:
    assert normalizar_processo(texto) == COD


@pytest.mark.parametrize(
    "texto",
    [
        "607420260004",  # 12 dígitos
        "60742026000473178",  # 17 dígitos
        "",
        "instituto",
        "607420260004731A",  # 16 caracteres, um deles letra
        "".join(chr(0xFF10 + int(d)) for d in COD),  # 16 dígitos largos (não ASCII)
    ],
)
def test_normalizar_processo_rejeita_o_que_nao_tem_16_digitos(texto: str) -> None:
    assert normalizar_processo(texto) is None


def test_formatar_numero_sei_e_variantes() -> None:
    assert formatar_numero_sei(COD) == "6074.2026/0004731-7"
    assert variantes_processo(COD) == (COD, "6074.2026/0004731-7")
    assert normalizar_processo(formatar_numero_sei(COD)) == COD


@pytest.mark.parametrize("invalido", ["", "123", "607420260004", "6074202600047A17"])
def test_formatar_numero_sei_exige_16_digitos(invalido: str) -> None:
    with pytest.raises(ValueError, match="16 dígitos"):
        formatar_numero_sei(invalido)


def test_normalizar_busca_tira_acento_caixa_e_espacos_repetidos() -> None:
    assert normalizar_busca("  Ação \t DA   Água\n") == "acao da agua"


# --- Classificação da consulta ---------------------------------------------------------------


@pytest.mark.parametrize("q", [None, "", "   ", "\t\n"])
def test_consulta_vazia(q: str | None) -> None:
    assert classificar_consulta(q) == ConsultaClassificada("vazia")


@pytest.mark.parametrize(
    ("q", "digitos"),
    [
        ("6074.2026/0004731-7", COD),
        ("6074202600047317", COD),
        (" 6074 2026 ", "60742026"),
        ("123", "123"),
        ("1-2/3", "123"),
    ],
)
def test_consulta_numerica(q: str, digitos: str) -> None:
    assert classificar_consulta(q) == ConsultaClassificada("numero", digitos=digitos)


@pytest.mark.parametrize(
    ("q", "normalizado"),
    [
        ("Instituto", "instituto"),
        ("  AÇÃO   social ", "acao social"),
        ("12a", "12a"),  # letra no meio: texto, não número
        ("a b", "a b"),  # 3 caracteres contando o espaço
    ],
)
def test_consulta_de_texto(q: str, normalizado: str) -> None:
    assert classificar_consulta(q) == ConsultaClassificada("texto", texto_normalizado=normalizado)


@pytest.mark.parametrize("q", ["12", "1 . 2", "--/9"])
def test_consulta_numerica_curta_levanta_422(q: str) -> None:
    with pytest.raises(ErroConsultaDashboard) as excinfo:
        classificar_consulta(q)
    (erro,) = excinfo.value.erros
    assert erro["loc"] == ["query", "q"]
    assert erro["type"] == "value_error.consulta_numero_curta"
    assert str(MIN_CARACTERES_BUSCA) in excinfo.value.detalhe


@pytest.mark.parametrize("q", ["ab", "çã", " a ", "é  "])
def test_consulta_de_texto_curta_levanta_422(q: str) -> None:
    with pytest.raises(ErroConsultaDashboard) as excinfo:
        classificar_consulta(q)
    (erro,) = excinfo.value.erros
    assert erro["loc"] == ["query", "q"]
    assert erro["type"] == "value_error.consulta_texto_curta"


# --- Busca: camadas de correspondência -------------------------------------------------------

COD_A = "6074202600047317"
COD_B = "6074202600047318"
COD_C = "6074202500000001"
COD_D = "1111222233334444"


def _catalogo_de_busca() -> CatalogoProcessos:
    return _catalogo(
        # A: credor "Instituto Ação", sem objeto.
        _linha(
            cod_processo=COD_A, credor_exibicao="Instituto Ação", data_emissao=date(2026, 1, 10)
        ),
        # B: o termo só aparece no objeto; é o processo com emissão mais recente.
        _linha(
            cod_processo=COD_B,
            cod_empenho=2,
            credor_exibicao="Alfa Ltda",
            objeto="Compra para o INSTITUTO de pesquisa",
            data_emissao=date(2026, 6, 10),
        ),
        # C: termo no credor e no objeto; entra uma vez só, na camada do credor.
        _linha(
            cod_processo=COD_C,
            cod_empenho=3,
            ano_empenho=2025,
            credor_exibicao="Beta Instituto",
            objeto="Serviço instituto",
            data_emissao=date(2025, 2, 1),
        ),
        # D: sem data de emissão.
        _linha(
            cod_processo=COD_D,
            cod_empenho=4,
            ano_empenho=2021,
            credor_exibicao="Gama",
            data_emissao=None,
        ),
        # Sentinela: guardada no catálogo, mas fora do índice.
        _linha(cod_processo=SEM_PROCESSO, cod_empenho=5, credor_exibicao="Pessoa Fisica"),
    )


def _cods(itens: list[Any]) -> list[str]:
    return [i.cod_processo for i in itens]


def test_busca_numero_exato_aceita_formatado_e_so_digitos() -> None:
    catalogo = _catalogo_de_busca()
    for q in ("6074.2026/0004731-8", COD_B):
        itens, total = buscar(catalogo, classificar_consulta(q), 8)
        assert _cods(itens) == [COD_B]
        assert total == 1
        assert itens[0].correspondencia == "numero_exato"
        assert itens[0].numero_sei == "6074.2026/0004731-8"


def test_busca_numero_parcial_ordena_por_emissao_mais_recente() -> None:
    itens, total = buscar(_catalogo_de_busca(), classificar_consulta("60742026"), 8)
    assert _cods(itens) == [COD_B, COD_A]
    assert {i.correspondencia for i in itens} == {"numero_parcial"}
    assert total == 2


def test_busca_numero_parcial_acha_os_digitos_em_qualquer_posicao() -> None:
    itens, _ = buscar(_catalogo_de_busca(), classificar_consulta("33334444"), 8)
    assert _cods(itens) == [COD_D]
    assert itens[0].correspondencia == "numero_parcial"


def test_busca_texto_separa_camadas_credor_e_objeto() -> None:
    itens, total = buscar(_catalogo_de_busca(), classificar_consulta("instituto"), 8)
    # B é o mais recente, mas só casa pelo objeto: vem depois dos dois que casam pelo credor.
    assert _cods(itens) == [COD_A, COD_C, COD_B]
    assert [i.correspondencia for i in itens] == ["credor", "credor", "objeto"]
    assert total == 3


def test_busca_texto_ignora_acento_e_caixa() -> None:
    itens, _ = buscar(_catalogo_de_busca(), classificar_consulta("ACAO"), 8)
    assert _cods(itens) == [COD_A]


def test_busca_texto_nao_casa_atraves_de_dois_credores() -> None:
    catalogo = _catalogo(
        _linha(credor_exibicao="Alfa", cnpj_credor="11111111000111"),
        _linha(cod_empenho=2, credor_exibicao="Beta", cnpj_credor="22222222000122"),
    )
    assert buscar(catalogo, classificar_consulta("alfa"), 8)[1] == 1
    assert buscar(catalogo, classificar_consulta("alfa beta"), 8) == ([], 0)


def test_busca_vazia_devolve_recentes_com_sem_data_por_ultimo() -> None:
    itens, total = buscar(_catalogo_de_busca(), classificar_consulta(None), 8)
    assert _cods(itens) == [COD_B, COD_A, COD_C, COD_D]
    assert {i.correspondencia for i in itens} == {"recentes"}
    assert total == 4


def test_busca_limite_corta_os_itens_mas_total_conta_tudo() -> None:
    itens, total = buscar(_catalogo_de_busca(), classificar_consulta(None), 2)
    assert _cods(itens) == [COD_B, COD_A]
    assert total == 4


def test_busca_sem_resultado_e_limite_invalido() -> None:
    catalogo = _catalogo_de_busca()
    assert buscar(catalogo, classificar_consulta("zzzzzz"), 8) == ([], 0)
    with pytest.raises(ValueError, match="limite"):
        buscar(catalogo, classificar_consulta(None), 0)


def test_busca_traz_o_cabecalho_do_processo() -> None:
    itens, _ = buscar(_catalogo_de_busca(), classificar_consulta(COD_C), 8)
    (item,) = itens
    assert item.credor_exibicao == "Beta Instituto"
    assert item.objeto == "Serviço instituto"
    assert item.anos_empenho == [2025]
    assert item.quantidade_empenhos == 1
    assert item.empenhado_liquido == "90.00"


def test_busca_nao_alcanca_a_sentinela() -> None:
    catalogo = _catalogo_de_busca()
    assert buscar(catalogo, classificar_consulta(SEM_PROCESSO), 8) == ([], 0)
    assert buscar(catalogo, classificar_consulta("pessoa fisica"), 8) == ([], 0)
    assert len(catalogo.linhas_sem_processo) == 1
    assert SEM_PROCESSO not in {p.cod_processo for p in catalogo.indice}


def test_busca_nao_encontra_cpf_porque_o_texto_de_busca_nasce_mascarado() -> None:
    catalogo = _catalogo(
        _linha(cnpj_credor=None, credor_exibicao=f"JOSE DA SILVA {CPF}", objeto=f"Titular {CPF}")
    )
    assert buscar(catalogo, classificar_consulta("jose da silva"), 8)[1] == 1
    assert buscar(catalogo, classificar_consulta(f"jose da silva {CPF}"), 8) == ([], 0)
    assert buscar(catalogo, classificar_consulta(f"titular {CPF}"), 8) == ([], 0)
    assert buscar(catalogo, classificar_consulta(CPF), 8) == ([], 0)  # vira busca por número


# --- Resumo financeiro -----------------------------------------------------------------------


def test_resumo_soma_todas_as_colunas_em_decimal() -> None:
    resumo = resumir_financeiro(
        _linhas(
            _linha(cod_empenho=1),
            _linha(
                cod_empenho=2,
                val_total_empenhado=Decimal("50.50"),
                val_anulado_empenho=Decimal("0.25"),
                val_liquidado=Decimal("10.10"),
                val_pago_exercicio=Decimal("5.05"),
            ),
        ),
        secao_contratos_indisponivel(),
    )
    assert resumo.total_empenhado == "150.50"
    assert resumo.anulado == "10.25"
    assert resumo.empenhado_liquido == "140.25"  # 90.00 + 50.25
    assert resumo.liquidado == "60.10"
    assert resumo.pago == "25.05"
    assert resumo.saldo_a_pagar == "115.20"
    assert resumo.percentual_pago == "17.86"  # 25.05 / 140.25
    assert resumo.percentual_liquidado_empenhado == "42.85"
    assert resumo.percentual_anulado == "6.81"  # 10.25 / 150.50
    assert set(resumo.regras) >= {"empenhado_liquido", "valor_contrato", "saldo_a_pagar"}


def test_resumo_empenhado_liquido_com_coluna_nula_e_com_coluna_diferente_da_conta() -> None:
    resumo = resumir_financeiro(
        _linhas(
            _linha(cod_empenho=1, val_empenhado_liquido=None),  # 100 - 10
            _linha(cod_empenho=2, val_empenhado_liquido=Decimal("7.00")),  # a conta daria 90
        ),
        secao_contratos_indisponivel(),
    )
    assert resumo.total_empenhado == "200.00"
    assert resumo.anulado == "20.00"
    assert resumo.empenhado_liquido == "97.00"


def test_resumo_trata_restos_nulos_como_zero_e_soma_os_preenchidos() -> None:
    sem_restos = resumir_financeiro(_linhas(_linha()), secao_contratos_indisponivel())
    assert (sem_restos.liquidado, sem_restos.pago) == ("50.00", "20.00")

    com_restos = resumir_financeiro(
        _linhas(
            _linha(cod_empenho=1),
            _linha(
                cod_empenho=2,
                val_liquidado_restos=Decimal("5.00"),
                val_pago_restos=Decimal("3.00"),
            ),
        ),
        secao_contratos_indisponivel(),
    )
    assert (com_restos.liquidado, com_restos.pago) == ("105.00", "43.00")


def test_resumo_sem_contrato_deixa_valor_pressao_e_percentual_vazios() -> None:
    linhas = _linhas(_linha())
    for secao in (secao_contratos_indisponivel(), mapear_contratos([])):
        resumo = resumir_financeiro(linhas, secao)
        assert resumo.valor_contrato is None
        assert resumo.pressao is None
        assert resumo.percentual_empenhado_contrato is None
        assert resumo.empenhado_liquido == "90.00"


def test_resumo_com_contrato_calcula_valor_atual_pressao_e_percentual() -> None:
    contratos = mapear_contratos(
        [
            _contrato(
                valor_principal=Decimal("1000.00"),
                valor_aditamentos=Decimal("100.00"),
                valor_reajustes=Decimal("50.00"),
                valor_anulacao=Decimal("20.00"),
            ),
            _contrato(nk_contrato="C2", valor_principal=Decimal("70.00")),
        ]
    )
    assert [c.valor_atual for c in contratos.itens] == ["1130.00", "70.00"]
    resumo = resumir_financeiro(_linhas(_linha()), contratos)
    assert resumo.valor_contrato == "1200.00"
    assert resumo.pressao == "1110.00"  # 1200 - 90
    assert resumo.percentual_empenhado_contrato == "7.50"  # 90 / 1200


def test_resumo_saldo_negativo_mantem_o_sinal_e_gera_aviso() -> None:
    linhas = _linhas(_linha(val_pago_exercicio=Decimal("120.00")))
    resumo = resumir_financeiro(linhas, secao_contratos_indisponivel())
    assert resumo.saldo_a_pagar == "-30.00"
    assert resumo.percentual_pago == "133.33"

    def avisos(r: Any) -> list[str]:
        return montar_avisos(
            linhas=linhas,
            ano_selecionado=2026,
            resumo=r,
            empenhos=paginar_empenhos(linhas, ano_empenho=2026, limite=200, deslocamento=0),
            liquidacoes=secao_liquidacoes_indisponivel(),
            compromissos=secao_compromissos_indisponivel(),
            contratos=secao_contratos_indisponivel(),
        )

    (aviso,) = avisos(resumo)
    assert "saldo a pagar é negativo" in aviso

    positivo = resumir_financeiro(_linhas(_linha()), secao_contratos_indisponivel())
    assert positivo.saldo_a_pagar == "70.00"
    assert avisos(positivo) == []


def test_resumo_sem_denominador_devolve_percentuais_vazios_e_zero_sem_sinal() -> None:
    zerado = _linha(
        val_total_empenhado=Decimal("0"),
        val_anulado_empenho=Decimal("0"),
        val_liquidado=Decimal("0"),
        val_pago_exercicio=Decimal("0"),
    )
    resumo = resumir_financeiro(_linhas(zerado), secao_contratos_indisponivel())
    assert resumo.saldo_a_pagar == "0.00"
    assert resumo.percentual_pago is None
    assert resumo.percentual_liquidado_empenhado is None
    assert resumo.percentual_anulado is None


def test_resumo_exige_ao_menos_um_empenho() -> None:
    with pytest.raises(ValueError, match="ao menos um empenho"):
        resumir_financeiro([], secao_contratos_indisponivel())


# --- Situação da nota ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("valores", "esperada"),
    [
        # anulado: líquido zero com total positivo
        ({"val_anulado_empenho": Decimal("100.00")}, "anulado"),
        # anulado: a coluna da view vale mais que a conta total - anulado
        ({"val_empenhado_liquido": Decimal("0")}, "anulado"),
        # anulado mesmo com pago, quando o líquido é zero
        ({"val_anulado_empenho": Decimal("100.00"), "val_pago_exercicio": Decimal("5")}, "anulado"),
        # pago: pago igual ao líquido (90)
        ({"val_pago_exercicio": Decimal("90.00")}, "pago"),
        # pago: pago acima do líquido
        ({"val_pago_exercicio": Decimal("120.00")}, "pago"),
        # pago: só restos a pagar pagos
        ({"val_pago_exercicio": Decimal("0"), "val_pago_restos": Decimal("90.00")}, "pago"),
        # pago parcial
        ({"val_pago_exercicio": Decimal("20.00")}, "pago_parcial"),
        # liquidado: nada pago e algo liquidado
        ({"val_pago_exercicio": Decimal("0"), "val_liquidado": Decimal("50.00")}, "liquidado"),
        # liquidado: só restos liquidados
        (
            {
                "val_pago_exercicio": Decimal("0"),
                "val_liquidado": Decimal("0"),
                "val_liquidado_restos": Decimal("10.00"),
            },
            "liquidado",
        ),
        # empenhado: nada liquidado nem pago
        ({"val_pago_exercicio": Decimal("0"), "val_liquidado": Decimal("0")}, "empenhado"),
        # empenhado: total zero não é anulação
        (
            {
                "val_total_empenhado": Decimal("0"),
                "val_anulado_empenho": Decimal("0"),
                "val_pago_exercicio": Decimal("0"),
                "val_liquidado": Decimal("0"),
            },
            "empenhado",
        ),
    ],
)
def test_situacao_empenho(valores: dict[str, Decimal], esperada: str) -> None:
    assert situacao_empenho(_empenho(**valores)) == esperada
