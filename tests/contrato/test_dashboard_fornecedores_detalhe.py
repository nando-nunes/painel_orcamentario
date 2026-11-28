"""Núcleo puro do detalhe do fornecedor e dos contratos, sem banco.

Cobre ``linhas_do_cnpj``, ``montar_cabecalho_fornecedor``, ``montar_resumo_fornecedor``,
``montar_por_orgao``, ``paginar_empenhos_fornecedor``, a vigência e o valor dos contratos
(``situacao_vigencia_contrato``, ``dias_restantes_contrato``, ``mapear_contratos_fornecedor``) e a
seção indisponível. As linhas de empenho são brutas, como saem de ``vw_empenho_atual``, e passam por
``construir_catalogo`` (via ``catalogo_de``), então a máscara de CPF da etapa 2B roda de verdade. Os
contratos vêm de ``RepositorioFornecedoresFalso``, com ``data_referencia`` fixa. Nenhum teste usa
banco ou a marca ``integracao``.

``_detalhe`` monta a ``RespostaDetalheFornecedor`` com as mesmas funções puras que o serviço usa
(passos do diagrama "Detalhe do fornecedor" do design), sem o cache nem o repositório, para os
testes olharem a resposta inteira e o JSON serializado.

Os valores esperados estão escritos à mão, a partir das linhas de ``_linhas_detalhe``, e não saem
de outra chamada ao código testado. A única comparação entre duas saídas do código é a do requisito
8.10 (``resumo`` do detalhe igual ao item da lista), que é o próprio assunto do teste.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Final

import pytest
from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    COD_PROCESSO,
    CPF_VALIDO,
    RepositorioFornecedoresFalso,
    catalogo_de,
    formatar_cpf,
    linha_empenho,
)

from smdhc_etl.db.repositorios.dashboard import consulta_contratos_por_cnpj
from smdhc_etl.services.dashboard_fornecedores import (
    CNPJ_FOLHA_PAGAMENTO,
    DESC_ORGAO_NAO_INFORMADO,
    LIMITE_CONTRATOS_FORNECEDOR,
    LIMITE_EMPENHOS_FORNECEDOR_PADRAO,
    LIMITE_LISTA_MAXIMO,
    LIMITE_VALOR_CONTRATO_PLAUSIVEL,
    MOTIVO_SECAO_INDISPONIVEL,
    CatalogoInfo,
    CatalogoProcessos,
    ContratoFornecedor,
    RespostaDetalheFornecedor,
    RespostaListaFornecedores,
    SecaoContratosFornecedor,
    SituacaoVigencia,
    dias_restantes_contrato,
    filtrar_por_ano,
    linhas_do_cnpj,
    mapear_contratos_fornecedor,
    montar_cabecalho_fornecedor,
    montar_lista_fornecedores,
    montar_por_orgao,
    montar_resumo_fornecedor,
    paginar_empenhos_fornecedor,
    secao_contratos_fornecedor_indisponivel,
    situacao_vigencia_contrato,
    todas_as_linhas,
)
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO
from smdhc_etl.utils.lgpd import CPF_PROTEGIDO

DATA_REFERENCIA: Final = date(2026, 11, 25)
TTL_S: Final = 300.0

CNPJ_A: Final = CNPJ_PADRAO  # 12345678000199
CNPJ_B: Final = "98765432000110"
CNPJ_C: Final = "11222333000181"

_ONZE_DIGITOS: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_PONTUADO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_DUAS_CASAS: Final = re.compile(r"^-?\d+\.\d{2}$")

type Orgao = tuple[str | None, str, str, str, str, int]
"""``(cod_orgao, desc_orgao, empenhado, liquidado, pago, quantidade_empenhos)``."""


# --- Linhas de empenho e montagem do detalhe --------------------------------------------------


def _linha(
    cod_empenho: int,
    *,
    ano: int = 2026,
    cnpj: str | None = CNPJ_A,
    nome: str | None = "Instituto Ação",
    empenhado: str = "100.00",
    anulado: str = "0.00",
    liquidado: str = "0.00",
    pago: str = "0.00",
    processo: str | None = COD_PROCESSO,
    **extras: Any,
) -> dict[str, Any]:
    """Linha bruta de ``vw_empenho_atual``; sem ``extras``, o empenhado líquido é total - anulado.

    A emissão padrão é 1º de março do ``ano``. ``extras`` sobrescreve qualquer coluna (órgão,
    emissão, restos, objeto).
    """
    linha = linha_empenho(
        ano_empenho=ano,
        cod_empenho=cod_empenho,
        data_emissao=date(ano, 3, 1),
        cod_processo=processo,
        cnpj_credor=cnpj,
        credor_exibicao=nome,
        val_total_empenhado=Decimal(empenhado),
        val_anulado_empenho=Decimal(anulado),
        val_liquidado=Decimal(liquidado),
        val_pago_exercicio=Decimal(pago),
    )
    linha.update(extras)
    return linha


def _linhas_detalhe() -> list[dict[str, Any]]:
    """Cinco empenhos de ``CNPJ_A`` (3 em 2026, 2 em 2025), mais ``CNPJ_B``, ``CNPJ_C`` e pessoa
    física.

    ``CNPJ_A``, todos os anos: empenhado 710.00, liquidado 295.00, pago 232.00, 5 empenhos. Em
    2026: 450.00, 145.00, 82.00, 3. Em 2025: 260.00, 150.00, 150.00, 2. Os pontos de atenção:

    - empenho 2: restos (liquidado 100 + 5, pago 50 + 2) e outro nome do credor, que passa a
      liderar o nome em 2026 (300.00 contra 150.00);
    - empenho 3: órgão nulo, anulação (80 - 30) e processo sentinela (``linhas_sem_processo``);
    - empenho 8: ``val_empenhado_liquido`` preenchido (60.00), que vale mais que total - anulado;
    - empenhos 7 e 8: mesma data de emissão, para o desempate por ``cod_empenho``;
    - órgãos "10" e "20" empatam em 300.00 no recorte de todos os anos.
    """
    return [
        _linha(1, empenhado="100.00", liquidado="40.00", pago="30.00"),
        _linha(
            2,
            nome="Instituto Ação Ltda",
            empenhado="300.00",
            liquidado="100.00",
            pago="50.00",
            cod_orgao="20",
            desc_orgao="Secretaria B",
            data_emissao=date(2026, 5, 10),
            objeto="Objeto do empenho 2",
            val_liquidado_restos=Decimal("5.00"),
            val_pago_restos=Decimal("2.00"),
        ),
        _linha(
            3,
            empenhado="80.00",
            anulado="30.00",
            cod_orgao=None,
            desc_orgao="Descrição sem código",
            data_emissao=None,
            processo=SEM_PROCESSO,
        ),
        _linha(
            7,
            ano=2025,
            empenhado="200.00",
            liquidado="150.00",
            pago="150.00",
            data_emissao=date(2025, 12, 20),
        ),
        _linha(
            8,
            ano=2025,
            empenhado="70.00",
            anulado="5.00",
            cod_orgao="30",
            desc_orgao="Fundação São José",
            data_emissao=date(2025, 12, 20),
            val_empenhado_liquido=Decimal("60.00"),
        ),
        _linha(10, cnpj=CNPJ_B, nome="Comércio Ágil ME", empenhado="70.00", pago="10.00"),
        _linha(
            11,
            cnpj=CNPJ_B,
            nome="Comércio Ágil ME",
            empenhado="30.00",
            processo=SEM_PROCESSO,
        ),
        _linha(20, ano=2025, cnpj=CNPJ_C, nome="GRANTERRA LTDA", empenhado="500.00"),
        _linha(30, cnpj=None, nome="Fulano", empenhado="10.00"),
        _linha(31, ano=2025, cnpj=CPF_VALIDO, nome="Beltrana", empenhado="20.00"),
    ]


def _catalogo_info(catalogo: CatalogoProcessos) -> CatalogoInfo:
    return CatalogoInfo(
        total_processos=catalogo.total_processos,
        total_empenhos=catalogo.total_empenhos,
        empenhos_sem_processo=catalogo.empenhos_sem_processo,
        carregado_em=catalogo.carregado_em,
        ttl_s=TTL_S,
    )


def _contratos_vazios() -> SecaoContratosFornecedor:
    return mapear_contratos_fornecedor([], data_referencia=DATA_REFERENCIA)


def _detalhe(
    catalogo: CatalogoProcessos,
    cnpj: str,
    *,
    ano_empenho: int | None = None,
    limite_empenhos: int = LIMITE_EMPENHOS_FORNECEDOR_PADRAO,
    deslocamento_empenhos: int = 0,
    contratos: SecaoContratosFornecedor | None = None,
) -> RespostaDetalheFornecedor:
    """Detalhe do ``cnpj`` pelas funções puras, na ordem do serviço (sem cache nem repositório)."""
    do_cnpj = linhas_do_cnpj(todas_as_linhas(catalogo), cnpj)
    recorte_ano = filtrar_por_ano(do_cnpj, ano_empenho)
    return RespostaDetalheFornecedor(
        cabecalho=montar_cabecalho_fornecedor(cnpj, do_cnpj, ano_empenho=ano_empenho),
        resumo=montar_resumo_fornecedor(cnpj, recorte_ano),
        por_orgao=montar_por_orgao(recorte_ano),
        contratos=contratos if contratos is not None else _contratos_vazios(),
        empenhos=paginar_empenhos_fornecedor(
            recorte_ano, limite=limite_empenhos, deslocamento=deslocamento_empenhos
        ),
        catalogo=_catalogo_info(catalogo),
    )


def _detalhe_de(
    linhas: Sequence[dict[str, Any]], cnpj: str = CNPJ_A, **opcoes: Any
) -> RespostaDetalheFornecedor:
    return _detalhe(catalogo_de(linhas), cnpj, **opcoes)


def _lista(
    catalogo: CatalogoProcessos, *, ano_empenho: int | None = None
) -> RespostaListaFornecedores:
    """Lista sem ``cod_elemento``, ``apenas_pagos`` nem ``q``, com ``limite`` alto."""
    return montar_lista_fornecedores(
        catalogo, ano_empenho=ano_empenho, limite=LIMITE_LISTA_MAXIMO, ttl_s=TTL_S
    )


def _orgaos(detalhe: RespostaDetalheFornecedor) -> list[Orgao]:
    return [
        (o.cod_orgao, o.desc_orgao, o.empenhado, o.liquidado, o.pago, o.quantidade_empenhos)
        for o in detalhe.por_orgao
    ]


def _chaves_empenhos(detalhe: RespostaDetalheFornecedor) -> list[tuple[int, int]]:
    return [(e.ano_empenho, e.cod_empenho) for e in detalhe.empenhos.itens]


# --- linhas_do_cnpj (requisitos 8.9 e 8.11) ---------------------------------------------------


def test_linhas_do_cnpj_separa_o_credor_no_cache_inteiro_com_as_linhas_sem_processo() -> None:
    catalogo = catalogo_de(_linhas_detalhe())
    assert catalogo.empenhos_sem_processo == 2  # empenho 3 de A e empenho 11 de B

    linhas = linhas_do_cnpj(todas_as_linhas(catalogo), CNPJ_A)

    assert sorted((linha.ano_empenho, linha.cod_empenho) for linha in linhas) == [
        (2025, 7),
        (2025, 8),
        (2026, 1),
        (2026, 2),
        (2026, 3),
    ]
    assert {linha.cnpj_credor for linha in linhas} == {CNPJ_A}


def test_linhas_do_cnpj_sem_linha_para_cnpj_ausente_ou_que_nao_e_credor() -> None:
    linhas = list(todas_as_linhas(catalogo_de(_linhas_detalhe())))

    assert linhas_do_cnpj(linhas, "00000000000191") == []
    # O 11 dígitos do empenho 31 é grupo de pessoa física na lista e nunca casa com um credor.
    assert linhas_do_cnpj(linhas, CPF_VALIDO) == []


# --- Cabeçalho (requisitos 7.5, 8.8 e 11.7; teste 12.9) ---------------------------------------


@pytest.mark.parametrize(
    ("ano_empenho", "nome_esperado"),
    [
        pytest.param(None, "Instituto Ação", id="todos_os_anos"),
        pytest.param(2026, "Instituto Ação Ltda", id="2026"),
        pytest.param(2025, "Instituto Ação", id="2025"),
    ],
)
def test_cabecalho_nome_segue_a_regra_da_lista_no_recorte_ano(
    ano_empenho: int | None, nome_esperado: str
) -> None:
    catalogo = catalogo_de(_linhas_detalhe())

    detalhe = _detalhe(catalogo, CNPJ_A, ano_empenho=ano_empenho)

    assert detalhe.cabecalho.cnpj == CNPJ_A
    assert detalhe.cabecalho.nome == nome_esperado
    assert detalhe.cabecalho.ano_empenho == ano_empenho
    assert detalhe.cabecalho.folha_pagamento is False


@pytest.mark.parametrize(
    "nome_bruto",
    [
        pytest.param(f"JOSE DA SILVA {CPF_VALIDO}", id="cpf_contiguo"),
        pytest.param(f"JOSE DA SILVA {formatar_cpf(CPF_VALIDO)}", id="cpf_pontuado"),
        pytest.param("JOSE DA SILVA 12345678901", id="cpf_sem_digito_verificador_valido"),
        pytest.param(f"JOSE DA SILVA - {CPF_VALIDO}", id="cpf_depois_de_hifen"),
    ],
)
def test_cabecalho_de_mei_com_cpf_no_fim_chega_sem_os_11_digitos(nome_bruto: str) -> None:
    linhas = [_linha(1, nome=nome_bruto, objeto=f"Reembolso do titular {CPF_VALIDO}")]
    # O dado bruto traz o CPF; é o catálogo (``construir_catalogo``) que o tira do nome.
    assert re.search(r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}", linhas[0]["credor_exibicao"])

    detalhe = _detalhe_de(linhas)

    assert detalhe.cabecalho.nome == "JOSE DA SILVA"
    texto = detalhe.model_dump_json()
    assert not _ONZE_DIGITOS.search(texto)
    assert not _CPF_PONTUADO.search(texto)


@pytest.mark.parametrize(
    ("cnpj", "nome", "folha"),
    [
        pytest.param(CNPJ_FOLHA_PAGAMENTO, "Prefeitura Pagadora", True, id="cnpj_da_folha"),
        pytest.param(CNPJ_A, "FOLHA DE PAGAMENTO _ EXECUTIVO", True, id="nome_em_maiusculas"),
        pytest.param(CNPJ_A, "Folha de Pagamento Executivo", True, id="nome_capitalizado"),
        pytest.param(CNPJ_A, "FÓLHA  DE  PAGAMENTO - AUTARQUIA", True, id="acento_e_espacos"),
        pytest.param(CNPJ_A, "Instituto Ação", False, id="credor_comum"),
        pytest.param(CNPJ_A, "Pagamento de Folha", False, id="palavras_invertidas"),
        pytest.param(
            CNPJ_A, "Comércio de Folha de Pagamento Ltda", False, id="contem_mas_nao_comeca"
        ),
        pytest.param("00000000999963", "Serviços Gerais ME", False, id="cnpj_vizinho_da_folha"),
    ],
)
def test_cabecalho_folha_pagamento_segue_as_regras_da_lista(
    cnpj: str, nome: str, folha: bool
) -> None:
    catalogo = catalogo_de([_linha(1, cnpj=cnpj, nome=nome, empenhado="300.00", pago="250.00")])

    detalhe = _detalhe(catalogo, cnpj)
    item_da_lista = _lista(catalogo).itens[0]

    assert detalhe.cabecalho.folha_pagamento is folha
    assert item_da_lista.folha_pagamento is folha
    # O selo é só apresentação: os valores do resumo são os mesmos de qualquer credor.
    assert detalhe.resumo.empenhado == "300.00"
    assert detalhe.resumo.pago == "250.00"


def test_cabecalho_sem_linha_no_ano_usa_o_nome_de_todos_os_anos() -> None:
    catalogo = catalogo_de(_linhas_detalhe())

    detalhe = _detalhe(catalogo, CNPJ_C, ano_empenho=2026)

    assert detalhe.cabecalho.nome == "GRANTERRA LTDA"
    assert detalhe.cabecalho.ano_empenho == 2026


# --- Resumo e consistência com a lista (requisitos 8.9, 8.10 e 8.11) --------------------------


@pytest.mark.parametrize(
    ("ano_empenho", "esperado"),
    [
        pytest.param(None, ("710.00", "295.00", "232.00", 5), id="todos_os_anos"),
        pytest.param(2026, ("450.00", "145.00", "82.00", 3), id="2026"),
        pytest.param(2025, ("260.00", "150.00", "150.00", 2), id="2025"),
    ],
)
def test_resumo_aplica_as_regras_de_dinheiro_sobre_as_linhas_do_cnpj_no_ano(
    ano_empenho: int | None, esperado: tuple[str, str, str, int]
) -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, ano_empenho=ano_empenho)

    resumo = detalhe.resumo
    assert (
        resumo.empenhado,
        resumo.liquidado,
        resumo.pago,
        resumo.quantidade_empenhos,
    ) == esperado


@pytest.mark.parametrize("ano_empenho", [None, 2026, 2025])
@pytest.mark.parametrize("cnpj", [CNPJ_A, CNPJ_B, CNPJ_C])
def test_resumo_do_detalhe_e_igual_ao_item_da_lista_sem_cod_elemento_nem_apenas_pagos(
    cnpj: str, ano_empenho: int | None
) -> None:
    catalogo = catalogo_de(_linhas_detalhe())
    itens = {item.cnpj: item for item in _lista(catalogo, ano_empenho=ano_empenho).itens}

    detalhe = _detalhe(catalogo, cnpj, ano_empenho=ano_empenho)

    item = itens.get(cnpj)
    if item is None:
        # CNPJ do cache sem linha no ano pedido (B só tem 2026, C só tem 2025): a lista não o traz
        # e o resumo zera.
        assert (cnpj, ano_empenho) in {(CNPJ_B, 2025), (CNPJ_C, 2026)}
        assert detalhe.resumo.model_dump() == {
            "empenhado": "0.00",
            "liquidado": "0.00",
            "pago": "0.00",
            "quantidade_empenhos": 0,
        }
        return
    assert detalhe.resumo.model_dump() == {
        "empenhado": item.empenhado,
        "liquidado": item.liquidado,
        "pago": item.pago,
        "quantidade_empenhos": item.quantidade_empenhos,
    }
    assert detalhe.cabecalho.nome == item.nome
    assert detalhe.cabecalho.folha_pagamento is item.folha_pagamento


def test_cnpj_sem_linha_no_ano_devolve_resumo_zerado_e_listas_vazias() -> None:
    catalogo = catalogo_de(_linhas_detalhe())

    detalhe = _detalhe(catalogo, CNPJ_A, ano_empenho=2020, limite_empenhos=10)

    assert detalhe.cabecalho.cnpj == CNPJ_A
    assert detalhe.cabecalho.nome == "Instituto Ação"
    assert detalhe.cabecalho.ano_empenho == 2020
    assert detalhe.resumo.model_dump() == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "quantidade_empenhos": 0,
    }
    assert detalhe.por_orgao == []
    assert detalhe.empenhos.model_dump() == {
        "itens": [],
        "total": 0,
        "limite": 10,
        "deslocamento": 0,
    }


def test_resposta_do_detalhe_tem_os_blocos_e_os_valores_com_duas_casas() -> None:
    catalogo = catalogo_de(_linhas_detalhe())
    contratos = mapear_contratos_fornecedor(
        [_contrato("C-1", valor_principal=Decimal("500"))], data_referencia=DATA_REFERENCIA
    )

    detalhe = _detalhe(catalogo, CNPJ_A, contratos=contratos)

    corpo = detalhe.model_dump()
    assert set(corpo) == {"cabecalho", "resumo", "por_orgao", "contratos", "empenhos", "catalogo"}
    assert corpo["catalogo"]["total_empenhos"] == catalogo.total_empenhos
    assert corpo["catalogo"]["empenhos_sem_processo"] == catalogo.empenhos_sem_processo
    valores = (
        [corpo["resumo"][campo] for campo in ("empenhado", "liquidado", "pago")]
        + [o[campo] for o in corpo["por_orgao"] for campo in ("empenhado", "liquidado", "pago")]
        + [e[campo] for e in corpo["empenhos"]["itens"] for campo in ("empenhado", "pago")]
        + [c["valor_atual"] for c in corpo["contratos"]["itens"]]
    )
    assert len(valores) == 3 + 3 * 4 + 2 * 5 + 1
    assert all(isinstance(v, str) and _DUAS_CASAS.match(v) for v in valores)


# --- por_orgao (requisitos 9.1 a 9.4; teste 12.13) --------------------------------------------


def test_por_orgao_agrupa_por_codigo_com_o_orgao_nulo_e_a_ordem_do_requisito() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A)

    # "10" e "20" empatam em 300.00 e saem por ``cod_orgao`` crescente; depois 60.00 e 50.00.
    assert _orgaos(detalhe) == [
        ("10", "Secretaria A", "300.00", "190.00", "180.00", 2),
        ("20", "Secretaria B", "300.00", "105.00", "52.00", 1),
        ("30", "Fundação São José", "60.00", "0.00", "0.00", 1),
        (None, DESC_ORGAO_NAO_INFORMADO, "50.00", "0.00", "0.00", 1),
    ]


@pytest.mark.parametrize("ano_empenho", [None, 2026, 2025])
def test_por_orgao_fecha_com_o_resumo(ano_empenho: int | None) -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, ano_empenho=ano_empenho)

    assert detalhe.por_orgao
    for campo in ("empenhado", "liquidado", "pago"):
        soma = sum(Decimal(getattr(o, campo)) for o in detalhe.por_orgao)
        assert soma == Decimal(getattr(detalhe.resumo, campo)), campo
    soma_quantidade = sum(o.quantidade_empenhos for o in detalhe.por_orgao)
    assert soma_quantidade == detalhe.resumo.quantidade_empenhos


def test_por_orgao_recorte_de_um_ano_usa_so_as_linhas_do_ano() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, ano_empenho=2026)

    assert _orgaos(detalhe) == [
        ("20", "Secretaria B", "300.00", "105.00", "52.00", 1),
        ("10", "Secretaria A", "100.00", "40.00", "30.00", 1),
        (None, DESC_ORGAO_NAO_INFORMADO, "50.00", "0.00", "0.00", 1),
    ]


def test_por_orgao_reune_as_linhas_sem_codigo_num_unico_elemento() -> None:
    linhas = [
        _linha(1, empenhado="40.00", cod_orgao=None, desc_orgao="Texto solto A"),
        _linha(2, empenhado="25.00", cod_orgao=None, desc_orgao=None),
        _linha(3, empenhado="10.00", cod_orgao="  ", desc_orgao="Texto solto B"),
        _linha(4, empenhado="100.00", cod_orgao="10", desc_orgao="Secretaria A"),
    ]

    detalhe = _detalhe_de(linhas)

    assert _orgaos(detalhe) == [
        ("10", "Secretaria A", "100.00", "0.00", "0.00", 1),
        (None, DESC_ORGAO_NAO_INFORMADO, "75.00", "0.00", "0.00", 3),
    ]
    assert Decimal(detalhe.resumo.empenhado) == Decimal("175.00")


def test_por_orgao_vazio_sem_linhas() -> None:
    assert montar_por_orgao([]) == []


# --- empenhos do fornecedor (requisitos 9.5, 9.6, 9.7 e 9.9) ----------------------------------


def test_empenhos_ordenados_por_data_decrescente_nulas_por_ultimo_e_desempate_por_codigo() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A)

    # 10/05/2026, 01/03/2026, 20/12/2025 (cod 8 antes de 7) e, por último, a emissão nula.
    assert _chaves_empenhos(detalhe) == [(2026, 2), (2026, 1), (2025, 8), (2025, 7), (2026, 3)]
    assert detalhe.empenhos.total == detalhe.resumo.quantidade_empenhos == 5


def test_empenhos_com_a_mesma_data_desempatam_por_ano_e_depois_por_codigo_decrescentes() -> None:
    emissao = date(2026, 1, 2)
    linhas = [
        _linha(4, ano=2026, data_emissao=emissao),
        _linha(99, ano=2025, data_emissao=emissao),
        _linha(5, ano=2026, data_emissao=emissao),
        _linha(6, ano=2026, data_emissao=None),
        _linha(50, ano=2025, data_emissao=None),
        _linha(60, ano=2026, data_emissao=None),
    ]

    detalhe = _detalhe_de(linhas)

    assert _chaves_empenhos(detalhe) == [
        (2026, 5),
        (2026, 4),
        (2025, 99),
        (2026, 60),
        (2026, 6),
        (2025, 50),
    ]


def test_empenhos_trazem_os_campos_do_requisito_9_6_pelas_regras_de_dinheiro() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, limite_empenhos=1)

    primeiro = detalhe.empenhos.itens[0].model_dump()
    assert primeiro == {
        "ano_empenho": 2026,
        "cod_empenho": 2,
        "data_emissao": date(2026, 5, 10),
        "cod_processo": COD_PROCESSO,
        "desc_orgao": "Secretaria B",
        "cod_elemento": "33903900",
        "desc_elemento": "Serviços",
        "cod_projeto_atividade": "2001",
        "desc_projeto_atividade": "Atividade",
        "objeto": "Objeto do empenho 2",
        "empenhado": "300.00",
        "liquidado": "105.00",
        "pago": "52.00",
    }


def test_empenho_de_linha_sem_processo_mantem_o_codigo_sentinela_e_a_data_nula() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A)

    sem_processo = detalhe.empenhos.itens[-1]
    assert (sem_processo.ano_empenho, sem_processo.cod_empenho) == (2026, 3)
    assert sem_processo.cod_processo == SEM_PROCESSO
    assert sem_processo.data_emissao is None
    assert (sem_processo.empenhado, sem_processo.liquidado, sem_processo.pago) == (
        "50.00",
        "0.00",
        "0.00",
    )


def test_empenhos_so_do_ano_pedido() -> None:
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, ano_empenho=2025)

    assert _chaves_empenhos(detalhe) == [(2025, 8), (2025, 7)]
    assert detalhe.empenhos.total == detalhe.resumo.quantidade_empenhos == 2


def _sete_empenhos() -> list[dict[str, Any]]:
    # Datas todas distintas: a ordem esperada é a da data decrescente, ou seja, cod 7 a 1.
    return [_linha(n, empenhado=f"{n}.00", data_emissao=date(2026, 1, n)) for n in range(1, 8)]


@pytest.mark.parametrize(
    ("limite", "deslocamento", "esperado"),
    [
        pytest.param(3, 0, [7, 6, 5], id="primeira_pagina"),
        pytest.param(3, 3, [4, 3, 2], id="segunda_pagina"),
        pytest.param(3, 6, [1], id="ultima_pagina_parcial"),
        pytest.param(3, 7, [], id="deslocamento_igual_ao_total"),
        pytest.param(3, 100, [], id="deslocamento_maior_que_o_total"),
        pytest.param(1, 4, [3], id="limite_1"),
        pytest.param(500, 0, [7, 6, 5, 4, 3, 2, 1], id="limite_maior_que_o_total"),
    ],
)
def test_empenhos_paginam_a_fatia_e_mantem_o_total(
    limite: int, deslocamento: int, esperado: list[int]
) -> None:
    detalhe = _detalhe_de(
        _sete_empenhos(), limite_empenhos=limite, deslocamento_empenhos=deslocamento
    )

    assert [e.cod_empenho for e in detalhe.empenhos.itens] == esperado
    assert detalhe.empenhos.total == detalhe.resumo.quantidade_empenhos == 7
    assert detalhe.empenhos.limite == limite
    assert detalhe.empenhos.deslocamento == deslocamento


def test_paginas_de_empenhos_percorridas_juntas_cobrem_todos_sem_repetir() -> None:
    catalogo = catalogo_de(_sete_empenhos())

    vistos: list[int] = []
    for deslocamento in range(0, 7, 2):
        pagina = _detalhe(
            catalogo, CNPJ_A, limite_empenhos=2, deslocamento_empenhos=deslocamento
        ).empenhos
        vistos.extend(e.cod_empenho for e in pagina.itens)

    assert vistos == [7, 6, 5, 4, 3, 2, 1]


def test_paginar_empenhos_sem_linhas_devolve_pagina_vazia() -> None:
    pagina = paginar_empenhos_fornecedor([], limite=50, deslocamento=0)

    assert pagina.model_dump() == {"itens": [], "total": 0, "limite": 50, "deslocamento": 0}


# --- Contratos: linhas de teste ---------------------------------------------------------------


def _contrato(nk_contrato: str, **sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``consulta_contratos_por_cnpj``: as 15 colunas que o SQL seleciona."""
    base: dict[str, Any] = {
        "nk_contrato": nk_contrato,
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
        "cod_processo": COD_PROCESSO,
        "desc_orgao": "Secretaria A",
        "objeto": "Serviço de teste",
        "data_assinatura": date(2026, 1, 10),
        "data_inicio_vigencia": date(2026, 1, 15),
        "data_fim_vigencia": date(2027, 1, 14),
        "valor_principal": Decimal("500.00"),
        "valor_aditamentos": Decimal("0.00"),
        "valor_reajustes": Decimal("0.00"),
        "valor_anulacao": Decimal("0.00"),
        "total": 1,
        "qtd_suspeitos": 0,
    }
    base.update(sobrescritas)
    return base


def _secao_de(
    linhas: list[dict[str, Any]], *, cnpj: str = CNPJ_A
) -> tuple[SecaoContratosFornecedor, RepositorioFornecedoresFalso]:
    """Seção montada como o serviço faz: o repositório falso, com o teto, e o mapeamento."""
    repositorio = RepositorioFornecedoresFalso(contratos=linhas)
    recebidas = repositorio.contratos_do_cnpj(cnpj, limite=LIMITE_CONTRATOS_FORNECEDOR)
    secao = mapear_contratos_fornecedor(recebidas, data_referencia=DATA_REFERENCIA)
    return secao, repositorio


def _por_nk(secao: SecaoContratosFornecedor) -> dict[str, ContratoFornecedor]:
    return {contrato.nk_contrato: contrato for contrato in secao.itens}


def test_linha_de_contrato_de_teste_tem_as_colunas_da_consulta() -> None:
    colunas = set(consulta_contratos_por_cnpj(CNPJ_A, limite=1).selected_columns.keys())

    assert set(_contrato("C-1")) == colunas
    assert not {"cnpjs_credores", "credores_pessoa_juridica", "status"} & colunas


# --- situacao_vigencia e dias_restantes (requisitos 10.6 a 10.10, 10.13) ----------------------


@pytest.mark.parametrize(
    ("data_fim", "situacao", "dias"),
    [
        pytest.param(DATA_REFERENCIA, "vigente", 0, id="termina_na_data_de_referencia"),
        pytest.param(DATA_REFERENCIA + timedelta(days=1), "vigente", 1, id="termina_amanha"),
        pytest.param(DATA_REFERENCIA - timedelta(days=1), "encerrado", -1, id="terminou_ontem"),
        pytest.param(date(2027, 11, 25), "vigente", 365, id="daqui_a_um_ano"),
        pytest.param(date(2025, 11, 25), "encerrado", -365, id="um_ano_atras"),
        pytest.param(None, "sem_data", None, id="sem_data_fim"),
    ],
)
def test_vigencia_e_dias_restantes_pela_data_de_referencia(
    data_fim: date | None, situacao: SituacaoVigencia, dias: int | None
) -> None:
    assert situacao_vigencia_contrato(data_fim, DATA_REFERENCIA) == situacao
    assert dias_restantes_contrato(data_fim, DATA_REFERENCIA) == dias

    secao, _ = _secao_de([_contrato("C-1", data_fim_vigencia=data_fim)])

    contrato = secao.itens[0]
    assert contrato.situacao_vigencia == situacao
    assert contrato.dias_restantes == dias
    assert contrato.data_fim_vigencia == data_fim
    assert secao.data_referencia == DATA_REFERENCIA


@pytest.mark.parametrize(
    ("status", "data_fim", "situacao"),
    [
        pytest.param(
            "ENCERRADO", DATA_REFERENCIA + timedelta(days=30), "vigente", id="status_ruim"
        ),
        pytest.param("VIGENTE", DATA_REFERENCIA - timedelta(days=30), "encerrado", id="status_bom"),
        pytest.param("VIGENTE", None, "sem_data", id="status_sem_data_fim"),
    ],
)
def test_a_coluna_status_da_view_nao_entra_na_situacao_de_vigencia(
    status: str | None, data_fim: date | None, situacao: SituacaoVigencia
) -> None:
    secao, _ = _secao_de([_contrato("C-1", status=status, data_fim_vigencia=data_fim)])

    assert secao.itens[0].situacao_vigencia == situacao
    assert "status" not in secao.itens[0].model_dump()
    assert "status" not in secao.model_dump_json()


# --- valor_atual, valor_suspeito e quantidade_suspeitos (requisitos 10.4 e 10.5) --------------


def test_valor_atual_soma_principal_aditamentos_e_reajustes_e_tira_a_anulacao() -> None:
    contrato = _contrato(
        "C-1",
        valor_principal=Decimal("1000.00"),
        valor_aditamentos=Decimal("250.50"),
        valor_reajustes=Decimal("49.50"),
        valor_anulacao=Decimal("300.00"),
    )

    secao, _ = _secao_de([contrato])

    assert secao.itens[0].valor_atual == "1000.00"
    assert secao.itens[0].valor_suspeito is False


def test_valor_atual_conta_parcela_nula_como_zero() -> None:
    nulos = _contrato(
        "C-1",
        valor_principal=None,
        valor_aditamentos=None,
        valor_reajustes=None,
        valor_anulacao=None,
    )
    so_principal = _contrato(
        "C-2",
        valor_principal=Decimal("80.00"),
        valor_aditamentos=None,
        valor_reajustes=None,
        valor_anulacao=Decimal("5.25"),
    )

    secao, _ = _secao_de([nulos, so_principal])

    por_nk = _por_nk(secao)
    assert por_nk["C-1"].valor_atual == "0.00"
    assert por_nk["C-1"].valor_suspeito is False
    assert por_nk["C-2"].valor_atual == "74.75"


@pytest.mark.parametrize(
    ("principal", "suspeito"),
    [
        pytest.param(LIMITE_VALOR_CONTRATO_PLAUSIVEL, False, id="exatamente_no_teto"),
        pytest.param(
            LIMITE_VALOR_CONTRATO_PLAUSIVEL + Decimal("0.01"), True, id="um_centavo_acima"
        ),
        pytest.param(
            LIMITE_VALOR_CONTRATO_PLAUSIVEL - Decimal("0.01"), False, id="um_centavo_abaixo"
        ),
        pytest.param(Decimal("99999999999.99"), True, id="muito_acima"),
    ],
)
def test_valor_suspeito_so_acima_do_teto_de_plausibilidade(
    principal: Decimal, suspeito: bool
) -> None:
    secao, _ = _secao_de([_contrato("C-1", valor_principal=principal, qtd_suspeitos=None)])

    contrato = secao.itens[0]
    assert contrato.valor_suspeito is suspeito
    assert secao.quantidade_suspeitos == (1 if suspeito else 0)


def test_valor_suspeito_considera_o_valor_atual_e_nao_so_o_principal() -> None:
    # Principal abaixo do teto, mas com aditamento o valor atual passa; a anulação o traz de volta.
    acima = _contrato(
        "C-1",
        valor_principal=Decimal("9999999999.00"),
        valor_aditamentos=Decimal("5.00"),
        qtd_suspeitos=None,
    )
    anulado = _contrato(
        "C-2",
        valor_principal=Decimal("10000000005.00"),
        valor_anulacao=Decimal("5.00"),
        qtd_suspeitos=None,
    )

    secao, _ = _secao_de([acima, anulado])

    por_nk = _por_nk(secao)
    assert por_nk["C-1"].valor_suspeito is True
    assert por_nk["C-2"].valor_suspeito is False
    assert secao.quantidade_suspeitos == 1


def test_quantidade_suspeitos_vem_da_janela_e_cobre_os_contratos_nao_devolvidos() -> None:
    # A consulta devolve 2 de 5 contratos; a coluna de janela conta 3 suspeitos no conjunto todo.
    linhas = [
        _contrato("C-1", valor_principal=Decimal("100.00"), total=5, qtd_suspeitos=3),
        _contrato("C-2", valor_principal=Decimal("200.00"), total=5, qtd_suspeitos=3),
    ]

    secao = mapear_contratos_fornecedor(linhas, data_referencia=DATA_REFERENCIA)

    assert secao.quantidade_suspeitos == 3
    assert secao.total == 5
    assert secao.truncado is True
    assert len(secao.itens) == 2


# --- Ordem e teto de contratos (requisitos 10.11 e 10.12; teste 12.13) ------------------------


def test_contratos_ordenados_por_fim_de_vigencia_decrescente_nulas_por_ultimo_e_por_nk() -> None:
    linhas = [
        _contrato("C-3", data_fim_vigencia=None),
        _contrato("C-2", data_fim_vigencia=date(2027, 1, 1)),
        _contrato("C-9", data_fim_vigencia=date(2028, 5, 5)),
        _contrato("C-1", data_fim_vigencia=date(2027, 1, 1)),
        _contrato("C-0", data_fim_vigencia=None),
    ]

    secao = mapear_contratos_fornecedor(linhas, data_referencia=DATA_REFERENCIA)

    assert [c.nk_contrato for c in secao.itens] == ["C-9", "C-1", "C-2", "C-0", "C-3"]


def _contratos_ordenados(quantidade: int) -> list[dict[str, Any]]:
    """``quantidade`` contratos já na ordem do SQL (fim de vigência decrescente), com ``total``."""
    return [
        _contrato(
            f"C-{n:03d}",
            data_fim_vigencia=DATA_REFERENCIA + timedelta(days=quantidade - n),
            total=quantidade,
        )
        for n in range(quantidade)
    ]


def test_teto_de_contratos_corta_em_100_e_marca_truncado() -> None:
    secao, repositorio = _secao_de(_contratos_ordenados(150))

    assert LIMITE_CONTRATOS_FORNECEDOR == 100
    assert repositorio.limites_pedidos == [LIMITE_CONTRATOS_FORNECEDOR]
    assert repositorio.cnpjs_pedidos == [CNPJ_A]
    assert len(secao.itens) == 100
    assert secao.total == 150
    assert secao.truncado is True
    assert secao.disponivel is True
    # Ficam os 100 de vigência mais longa, na ordem do SQL.
    assert secao.itens[0].nk_contrato == "C-000"
    assert secao.itens[-1].nk_contrato == "C-099"


@pytest.mark.parametrize(
    ("quantidade", "truncado"),
    [
        pytest.param(99, False, id="um_abaixo_do_teto"),
        pytest.param(100, False, id="exatamente_no_teto"),
        pytest.param(101, True, id="um_acima_do_teto"),
    ],
)
def test_truncado_so_quando_o_total_passa_dos_contratos_devolvidos(
    quantidade: int, truncado: bool
) -> None:
    secao, _ = _secao_de(_contratos_ordenados(quantidade))

    assert secao.total == quantidade
    assert len(secao.itens) == min(quantidade, LIMITE_CONTRATOS_FORNECEDOR)
    assert secao.truncado is truncado


def test_mapeamento_aplica_o_teto_mesmo_com_linhas_fora_de_ordem_e_sem_coluna_de_janela() -> None:
    linhas = list(reversed(_contratos_ordenados(105)))
    for linha in linhas:
        del linha["total"]
        del linha["qtd_suspeitos"]

    secao = mapear_contratos_fornecedor(linhas, data_referencia=DATA_REFERENCIA)

    assert [c.nk_contrato for c in secao.itens] == [f"C-{n:03d}" for n in range(100)]
    assert secao.total == 105
    assert secao.truncado is True
    assert secao.quantidade_suspeitos == 0


# --- Seção indisponível e CNPJ sem contrato (requisitos 10.15 e 10.16) ------------------------


def test_secao_indisponivel_tem_texto_fixo_e_nenhum_contrato() -> None:
    secao = secao_contratos_fornecedor_indisponivel(DATA_REFERENCIA)

    assert secao.model_dump() == {
        "disponivel": False,
        "motivo_indisponivel": MOTIVO_SECAO_INDISPONIVEL,
        "total": 0,
        "truncado": False,
        "data_referencia": DATA_REFERENCIA,
        "quantidade_suspeitos": 0,
        "itens": [],
    }
    assert MOTIVO_SECAO_INDISPONIVEL == "Seção indisponível no momento. Tente novamente."


def test_secao_indisponivel_nao_traz_a_causa_da_falha_e_o_detalhe_segue_com_200() -> None:
    falha = RuntimeError("SELECT nk_contrato FROM api_smdhc.vw_contrato_atual: senha=segredo")
    repositorio = RepositorioFornecedoresFalso(falha=falha)
    with pytest.raises(RuntimeError):
        repositorio.contratos_do_cnpj(CNPJ_A, limite=LIMITE_CONTRATOS_FORNECEDOR)
    assert repositorio.chamadas == 1

    secao = secao_contratos_fornecedor_indisponivel(DATA_REFERENCIA)
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, contratos=secao)

    texto = detalhe.model_dump_json()
    assert "SELECT" not in texto
    assert "vw_contrato_atual" not in texto
    assert "segredo" not in texto
    assert detalhe.contratos.disponivel is False
    # Os demais blocos saem normais.
    assert detalhe.resumo.quantidade_empenhos == 5
    assert detalhe.empenhos.total == 5
    assert len(detalhe.por_orgao) == 4


def test_cnpj_sem_contrato_devolve_secao_disponivel_vazia() -> None:
    secao, repositorio = _secao_de([])

    assert repositorio.chamadas == 1
    assert secao.model_dump() == {
        "disponivel": True,
        "motivo_indisponivel": None,
        "total": 0,
        "truncado": False,
        "data_referencia": DATA_REFERENCIA,
        "quantidade_suspeitos": 0,
        "itens": [],
    }


# --- Campos e máscara dos contratos (requisitos 10.3, 10.14 e 11.8) ---------------------------

CAMPOS_DO_CONTRATO: Final = {
    "nk_contrato",
    "numero_original_contrato",
    "ano_contrato",
    "cod_processo",
    "desc_orgao",
    "objeto",
    "data_assinatura",
    "data_inicio_vigencia",
    "data_fim_vigencia",
    "valor_atual",
    "valor_suspeito",
    "situacao_vigencia",
    "dias_restantes",
}


def test_contrato_traz_so_os_campos_do_requisito_10_3() -> None:
    secao, _ = _secao_de([_contrato("C-1")])

    assert set(secao.itens[0].model_dump()) == CAMPOS_DO_CONTRATO
    assert secao.itens[0].model_dump() == {
        "nk_contrato": "C-1",
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
        "cod_processo": COD_PROCESSO,
        "desc_orgao": "Secretaria A",
        "objeto": "Serviço de teste",
        "data_assinatura": date(2026, 1, 10),
        "data_inicio_vigencia": date(2026, 1, 15),
        "data_fim_vigencia": date(2027, 1, 14),
        "valor_atual": "500.00",
        "valor_suspeito": False,
        "situacao_vigencia": "vigente",
        "dias_restantes": 50,  # 5 dias até 30/11, mais 31 de dezembro, mais 14 de janeiro
    }


def test_contrato_com_colunas_opcionais_nulas() -> None:
    nulo = _contrato(
        "C-1",
        numero_original_contrato=None,
        ano_contrato=None,
        cod_processo=None,
        desc_orgao=None,
        objeto=None,
        data_assinatura=None,
        data_inicio_vigencia=None,
        data_fim_vigencia=None,
    )

    secao, _ = _secao_de([nulo])

    contrato = secao.itens[0]
    assert contrato.numero_original_contrato is None
    assert contrato.ano_contrato is None
    assert contrato.cod_processo is None
    assert contrato.desc_orgao is None
    assert contrato.objeto is None
    assert (contrato.situacao_vigencia, contrato.dias_restantes) == ("sem_data", None)


@pytest.mark.parametrize(
    "desc_orgao_bruto",
    [
        pytest.param(f"Secretaria {CPF_VALIDO}", id="cpf_contiguo"),
        pytest.param(f"Secretaria {formatar_cpf(CPF_VALIDO)}", id="cpf_pontuado"),
    ],
)
def test_desc_orgao_do_contrato_e_mascarado_e_o_objeto_fica_sem_mascara(
    desc_orgao_bruto: str,
) -> None:
    # 11 dígitos que passam na conta do CPF, como o Renavam que aparece no objeto de contratos.
    objeto_bruto = f"Aquisição de veículo, Renavam {CPF_VALIDO}"

    secao, _ = _secao_de([_contrato("C-1", desc_orgao=desc_orgao_bruto, objeto=objeto_bruto)])

    contrato = secao.itens[0]
    assert contrato.desc_orgao == f"Secretaria {CPF_PROTEGIDO}"
    assert contrato.objeto == objeto_bruto


def test_colunas_cnpjs_credores_e_credores_pessoa_juridica_nao_saem_na_resposta() -> None:
    linha = _contrato(
        "C-1",
        cnpjs_credores=f"{CNPJ_A}; {CNPJ_B}",
        credores_pessoa_juridica="Instituto Ação; Comércio Ágil ME",
    )

    secao, _ = _secao_de([linha])
    detalhe = _detalhe(catalogo_de(_linhas_detalhe()), CNPJ_A, contratos=secao)

    assert not {"cnpjs_credores", "credores_pessoa_juridica"} & set(ContratoFornecedor.model_fields)
    assert set(secao.itens[0].model_dump()) == CAMPOS_DO_CONTRATO
    for texto in (secao.model_dump_json(), detalhe.model_dump_json()):
        assert "cnpjs_credores" not in texto
        assert "credores_pessoa_juridica" not in texto
        assert CNPJ_B not in texto
        assert "Comércio Ágil ME" not in texto
