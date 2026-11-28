"""Núcleo puro da lista de fornecedores (``montar_lista_fornecedores``), sem banco.

Cobre o Grupo_Pessoa_Fisica, o selo da folha de pagamento, o nome de MEI sem CPF, a busca ``q``,
as tags, os anos disponíveis e a combinação dos filtros. As linhas são brutas, como saem de
``vw_empenho_atual``, e passam por ``construir_catalogo`` (via ``catalogo_de``), então a máscara de
CPF da etapa 2B roda de verdade. Nenhum teste usa banco ou a marca ``integracao``.

Os valores esperados dos testes de filtro estão escritos à mão, a partir das linhas de
``_linhas_combinadas``, e não saem de outra chamada ao código testado.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal
from itertools import product
from typing import Any, Final

import pytest
from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    COD_PROCESSO,
    CPF_VALIDO,
    catalogo_de,
    formatar_cpf,
    linha_empenho,
)

from smdhc_etl.services.dashboard_fornecedores import (
    CNPJ_FOLHA_PAGAMENTO,
    LIMITE_LISTA_MAXIMO,
    NOME_GRUPO_PESSOA_FISICA,
    ErroConsultaDashboard,
    ItemFornecedor,
    RespostaListaFornecedores,
    TotaisLista,
    classificar_busca_fornecedor,
    montar_lista_fornecedores,
)
from smdhc_etl.services.dashboard_processos import SEM_PROCESSO
from smdhc_etl.utils.lgpd import CPF_PROTEGIDO, cpf_valido

TTL_S: Final = 300.0

CNPJ_A: Final = CNPJ_PADRAO  # 12345678000199
CNPJ_B: Final = "98765432000110"
CNPJ_C: Final = "11222333000181"

_ONZE_DIGITOS: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_PONTUADO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")

_DESC_ELEMENTO: Final[dict[str | None, str | None]] = {
    "33903900": "Serviços de Terceiros",
    "33903000": "Material de Consumo",
    "-1": "Nao Informado",
    None: None,
}

type Resumo = tuple[str | None, str, str, str, int]
"""``(cnpj, empenhado, liquidado, pago, quantidade_empenhos)`` de um item da lista."""

ZERADOS: Final = TotaisLista(
    empenhado="0.00",
    liquidado="0.00",
    pago="0.00",
    quantidade_empenhos=0,
    quantidade_credores=0,
)


def _linha(
    cod_empenho: int,
    *,
    ano: int = 2026,
    cnpj: str | None = CNPJ_A,
    nome: str | None = "Instituto Ação",
    elemento: str | None = "33903900",
    empenhado: str = "100.00",
    liquidado: str = "0.00",
    pago: str = "0.00",
    processo: str | None = COD_PROCESSO,
    **extras: Any,
) -> dict[str, Any]:
    """Linha bruta sem anulação nem restos: o empenhado líquido é o total empenhado."""
    linha = linha_empenho(
        ano_empenho=ano,
        cod_empenho=cod_empenho,
        cod_processo=processo,
        cnpj_credor=cnpj,
        credor_exibicao=nome,
        cod_elemento=elemento,
        desc_elemento=_DESC_ELEMENTO[elemento],
        val_total_empenhado=Decimal(empenhado),
        val_anulado_empenho=Decimal("0.00"),
        val_liquidado=Decimal(liquidado),
        val_pago_exercicio=Decimal(pago),
    )
    linha.update(extras)
    return linha


def _lista(
    linhas: Sequence[dict[str, Any]],
    *,
    q: str | None = None,
    cod_elemento: Sequence[str] = (),
    apenas_pagos: bool = False,
    ano_empenho: int | None = None,
    limite: int = LIMITE_LISTA_MAXIMO,
    deslocamento: int = 0,
) -> RespostaListaFornecedores:
    """Lista sobre o catálogo das ``linhas``; ``limite`` alto para ver todos os itens."""
    return montar_lista_fornecedores(
        catalogo_de(linhas),
        q=q,
        cod_elemento=cod_elemento,
        apenas_pagos=apenas_pagos,
        ano_empenho=ano_empenho,
        limite=limite,
        deslocamento=deslocamento,
        ttl_s=TTL_S,
    )


def _resumo(resposta: RespostaListaFornecedores) -> list[Resumo]:
    return [
        (i.cnpj, i.empenhado, i.liquidado, i.pago, i.quantidade_empenhos) for i in resposta.itens
    ]


def _financeiro(resposta: RespostaListaFornecedores) -> list[tuple[str, str, str, int]]:
    """Valores e contagens por posição, sem identificar o credor (para comparar com e sem selo)."""
    return [(i.empenhado, i.liquidado, i.pago, i.quantidade_empenhos) for i in resposta.itens]


def _por_cnpj(resposta: RespostaListaFornecedores) -> dict[str | None, ItemFornecedor]:
    return {i.cnpj: i for i in resposta.itens}


def _cpfs_na_resposta(resposta: RespostaListaFornecedores) -> list[str]:
    """CPFs válidos (contíguos) e pontuados que sobraram na resposta serializada."""
    texto = resposta.model_dump_json()
    contiguos = [achado for achado in _ONZE_DIGITOS.findall(texto) if cpf_valido(achado)]
    return contiguos + _CPF_PONTUADO.findall(texto)


# --- Grupo_Pessoa_Fisica (requisitos 3.1 a 3.6; teste 12.7) ----------------------------------

CNPJS_DE_PESSOA_FISICA: Final[list[tuple[str, str | None]]] = [
    ("nulo", None),
    ("vazio", ""),
    ("11_digitos", CPF_VALIDO),
    ("15_digitos", "123456789012345"),
]


@pytest.mark.parametrize(
    "cnpj_credor", [pytest.param(valor, id=nome) for nome, valor in CNPJS_DE_PESSOA_FISICA]
)
@pytest.mark.parametrize(
    "cod_processo",
    [
        pytest.param(COD_PROCESSO, id="processo_de_16_digitos"),
        pytest.param(SEM_PROCESSO, id="processo_sentinela"),
        pytest.param(None, id="processo_nulo"),
    ],
)
def test_linha_sem_credor_vai_para_o_grupo_pessoa_fisica(
    cnpj_credor: str | None, cod_processo: str | None
) -> None:
    linhas = [
        _linha(1, cnpj=CNPJ_A, empenhado="100.00", pago="20.00"),
        _linha(
            2,
            cnpj=cnpj_credor,
            nome="Fulano",
            empenhado="10.00",
            pago="5.00",
            processo=cod_processo,
        ),
    ]
    catalogo = catalogo_de(linhas)
    # Garante que o caso exercita o caminho de ``linhas_sem_processo`` quando o processo não é real.
    assert len(catalogo.linhas_sem_processo) == (0 if cod_processo == COD_PROCESSO else 1)

    resposta = _lista(linhas)

    assert _resumo(resposta) == [
        (CNPJ_A, "100.00", "0.00", "20.00", 1),
        (None, "10.00", "0.00", "5.00", 1),
    ]
    grupo = resposta.itens[1]
    assert grupo.nome == NOME_GRUPO_PESSOA_FISICA == "Pessoa física (CPF protegido)"
    assert grupo.pessoa_fisica is True
    assert grupo.folha_pagamento is False
    assert resposta.itens[0].pessoa_fisica is False
    assert resposta.total == 2
    assert resposta.totais.quantidade_credores == 2
    if cnpj_credor:
        assert cnpj_credor not in resposta.model_dump_json()


def test_todas_as_formas_de_pessoa_fisica_formam_um_unico_grupo_com_as_linhas_sem_processo() -> (
    None
):
    linhas = [
        _linha(1, cnpj=CNPJ_A, empenhado="100.00"),
        _linha(2, cnpj=None, empenhado="10.00"),
        _linha(3, cnpj="", empenhado="20.00", processo=SEM_PROCESSO),
        _linha(4, cnpj=CPF_VALIDO, empenhado="30.00", processo=SEM_PROCESSO),
        _linha(5, cnpj="123456789012345", empenhado="40.00", processo=None),
        _linha(6, cnpj=CNPJ_A, empenhado="5.00", processo=SEM_PROCESSO),
    ]
    catalogo = catalogo_de(linhas)
    assert catalogo.total_empenhos == 2
    assert catalogo.empenhos_sem_processo == 4

    resposta = montar_lista_fornecedores(catalogo, ttl_s=TTL_S, limite=LIMITE_LISTA_MAXIMO)

    # O credor soma a linha do processo real e a da sentinela; o grupo soma as quatro formas.
    assert _resumo(resposta) == [
        (CNPJ_A, "105.00", "0.00", "0.00", 2),
        (None, "100.00", "0.00", "0.00", 4),
    ]
    assert [item.cnpj for item in resposta.itens].count(None) == 1
    # Nenhuma linha se perde: a contagem fecha com o catálogo (requisito 2.4).
    assert resposta.totais.quantidade_empenhos == (
        catalogo.total_empenhos + catalogo.empenhos_sem_processo
    )
    assert resposta.totais.empenhado == "205.00"
    assert resposta.catalogo.total_empenhos == 2
    assert resposta.catalogo.empenhos_sem_processo == 4


def test_nome_de_mei_sem_credor_nao_vaza_no_grupo_pessoa_fisica() -> None:
    resposta = _lista([_linha(1, cnpj=None, nome=f"MARIA SOUZA {CPF_VALIDO}")])

    assert [i.nome for i in resposta.itens] == [NOME_GRUPO_PESSOA_FISICA]
    assert CPF_VALIDO not in resposta.model_dump_json()


def test_grupo_pessoa_fisica_ausente_quando_nao_ha_linha_sem_credor() -> None:
    linhas = [
        _linha(1, cnpj=CNPJ_A, empenhado="100.00"),
        _linha(2, cnpj=CNPJ_B, nome="Comércio Ágil ME", empenhado="50.00"),
    ]

    resposta = _lista(linhas)

    assert [i.cnpj for i in resposta.itens] == [CNPJ_A, CNPJ_B]
    assert not any(i.pessoa_fisica for i in resposta.itens)
    assert NOME_GRUPO_PESSOA_FISICA not in resposta.model_dump_json()


def test_grupo_pessoa_fisica_some_quando_o_recorte_exclui_as_linhas_sem_credor() -> None:
    linhas = [
        _linha(1, cnpj=CNPJ_A, ano=2026, elemento="33903900"),
        _linha(2, cnpj=None, ano=2025, elemento="33903000"),
    ]

    por_ano = _lista(linhas, ano_empenho=2026)
    por_elemento = _lista(linhas, cod_elemento=["33903900"])
    todos = _lista(linhas)

    assert [i.cnpj for i in por_ano.itens] == [CNPJ_A]
    assert [i.cnpj for i in por_elemento.itens] == [CNPJ_A]
    assert [i.cnpj for i in todos.itens] == [CNPJ_A, None]


def test_grupo_pessoa_fisica_obedece_as_mesmas_regras_de_ordem_e_de_filtro() -> None:
    linhas = [
        _linha(1, cnpj=CNPJ_A, empenhado="100.00", pago="10.00"),
        _linha(2, cnpj=None, empenhado="900.00", pago="0.00"),
        _linha(3, cnpj=CPF_VALIDO, empenhado="50.00", pago="0.00"),
    ]

    resposta = _lista(linhas)
    so_pagos = _lista(linhas, apenas_pagos=True)
    segunda_pagina = _lista(linhas, limite=1, deslocamento=1)

    # O grupo (950.00) lidera por valor, como qualquer credor.
    assert [(i.cnpj, i.empenhado) for i in resposta.itens] == [
        (None, "950.00"),
        (CNPJ_A, "100.00"),
    ]
    assert resposta.totais.empenhado == "1050.00"
    # ``pago`` do grupo é zero, então ``apenas_pagos`` o tira e os totais acompanham.
    assert [i.cnpj for i in so_pagos.itens] == [CNPJ_A]
    assert so_pagos.totais.empenhado == "100.00"
    assert so_pagos.totais.quantidade_credores == so_pagos.total == 1
    # Paginação: o grupo conta como um item.
    assert [i.cnpj for i in segunda_pagina.itens] == [CNPJ_A]
    assert segunda_pagina.total == 2


# --- Selo da folha de pagamento (requisito 7; teste 12.8) -------------------------------------


def test_selo_da_folha_por_cnpj_mesmo_com_nome_comum() -> None:
    resposta = _lista([_linha(1, cnpj=CNPJ_FOLHA_PAGAMENTO, nome="Prefeitura Pagadora")])

    assert resposta.itens[0].folha_pagamento is True
    assert resposta.itens[0].pessoa_fisica is False


@pytest.mark.parametrize(
    "nome",
    [
        "FOLHA DE PAGAMENTO _ EXECUTIVO",
        "Folha de Pagamento Executivo",
        "folha de pagamento",
        "FÓLHA  DE  PAGAMENTO - AUTARQUIA",
    ],
)
def test_selo_da_folha_por_nome_com_maiusculas_e_acento(nome: str) -> None:
    resposta = _lista([_linha(1, cnpj=CNPJ_A, nome=nome)])

    assert resposta.itens[0].folha_pagamento is True


@pytest.mark.parametrize(
    "nome",
    [
        "Instituto Ação",
        "Pagamento de Folha",
        "Comércio de Folha de Pagamento Ltda",
        "Folhas Gráficas ME",
    ],
)
def test_sem_selo_quando_nem_cnpj_nem_nome_coincidem(nome: str) -> None:
    resposta = _lista([_linha(1, cnpj=CNPJ_A, nome=nome)])

    assert resposta.itens[0].folha_pagamento is False


def test_selo_da_folha_so_marca_o_credor_da_folha() -> None:
    linhas = [
        _linha(1, cnpj=CNPJ_A, nome="Instituto Ação", empenhado="500.00"),
        _linha(
            2, cnpj=CNPJ_FOLHA_PAGAMENTO, nome="FOLHA DE PAGAMENTO _ EXECUTIVO", empenhado="300.00"
        ),
        _linha(3, cnpj=None, nome="Fulano", empenhado="100.00"),
    ]

    resposta = _lista(linhas)

    assert [(i.cnpj, i.folha_pagamento) for i in resposta.itens] == [
        (CNPJ_A, False),
        (CNPJ_FOLHA_PAGAMENTO, True),
        (None, False),
    ]


@pytest.mark.parametrize(
    ("cnpj_sem_selo", "nome_sem_selo"),
    [
        pytest.param("00000000999963", "Serviços Gerais ME", id="cnpj_e_nome_sem_selo"),
        pytest.param(CNPJ_FOLHA_PAGAMENTO, "Serviços Gerais ME", id="selo_so_pelo_cnpj"),
        pytest.param("00000000999963", "FOLHA DE PAGAMENTO _ EXECUTIVO", id="selo_so_pelo_nome"),
    ],
)
def test_selo_nao_altera_valores_ordem_nem_totais(cnpj_sem_selo: str, nome_sem_selo: str) -> None:
    def linhas(cnpj_folha: str, nome_folha: str) -> list[dict[str, Any]]:
        return [
            _linha(1, cnpj=CNPJ_A, nome="Instituto Ação", empenhado="500.00", pago="10.00"),
            _linha(
                2,
                cnpj=cnpj_folha,
                nome=nome_folha,
                empenhado="300.00",
                liquidado="300.00",
                pago="250.00",
            ),
            _linha(3, cnpj=CNPJ_B, nome="Comércio Ágil ME", empenhado="100.00"),
        ]

    com_selo = _lista(linhas(CNPJ_FOLHA_PAGAMENTO, "FOLHA DE PAGAMENTO _ EXECUTIVO"))
    outra_marcacao = _lista(linhas(cnpj_sem_selo, nome_sem_selo))

    # A folha continua na lista e nos totais, na segunda posição, com os mesmos valores.
    assert [i.folha_pagamento for i in com_selo.itens] == [False, True, False]
    assert _financeiro(com_selo) == [
        ("500.00", "0.00", "10.00", 1),
        ("300.00", "300.00", "250.00", 1),
        ("100.00", "0.00", "0.00", 1),
    ]
    assert com_selo.totais.empenhado == "900.00"
    assert com_selo.totais.quantidade_credores == com_selo.total == 3
    # O mesmo conjunto de linhas, com a folha marcada de outro jeito (ou sem selo), tem a mesma
    # ordem, os mesmos valores e os mesmos totais.
    assert _financeiro(outra_marcacao) == _financeiro(com_selo)
    assert outra_marcacao.totais == com_selo.totais
    assert outra_marcacao.total == com_selo.total


# --- Nome de MEI sem CPF (requisito 11.7; teste 12.9) -----------------------------------------


@pytest.mark.parametrize(
    "nome_bruto",
    [
        pytest.param(f"JOSE DA SILVA {CPF_VALIDO}", id="cpf_contiguo"),
        pytest.param(f"JOSE DA SILVA {formatar_cpf(CPF_VALIDO)}", id="cpf_pontuado"),
        pytest.param("JOSE DA SILVA 12345678901", id="cpf_sem_digito_verificador_valido"),
        pytest.param(f"JOSE DA SILVA - {CPF_VALIDO}", id="cpf_depois_de_hifen"),
    ],
)
def test_nome_de_mei_com_cpf_no_fim_chega_sem_os_11_digitos(nome_bruto: str) -> None:
    linhas = [_linha(1, cnpj=CNPJ_A, nome=nome_bruto)]
    # O dado bruto traz o CPF; é o catálogo (``construir_catalogo``) que o tira do nome.
    assert re.search(r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}", linhas[0]["credor_exibicao"])

    resposta = _lista(linhas)

    assert resposta.itens[0].nome == "JOSE DA SILVA"
    assert not _ONZE_DIGITOS.search(resposta.model_dump_json())
    assert not _CPF_PONTUADO.search(resposta.model_dump_json())


def test_textos_do_catalogo_chegam_sem_cpf_valido() -> None:
    linhas = [
        _linha(
            1,
            cnpj=CNPJ_A,
            nome=f"JOSE DA SILVA {CPF_VALIDO}",
            objeto=f"Reembolso do titular {CPF_VALIDO}",
            desc_projeto_atividade=f"Emenda de {formatar_cpf(CPF_VALIDO)}",
            desc_politica=f"Política de {CPF_VALIDO}",
            desc_orgao=f"Secretaria {CPF_VALIDO}",
        ),
        _linha(2, cnpj=None, nome=f"MARIA SOUZA {CPF_VALIDO}", empenhado="10.00"),
    ]

    resposta = _lista(linhas)

    item = _por_cnpj(resposta)[CNPJ_A]
    assert item.nome == "JOSE DA SILVA"
    assert item.objeto_principal == f"Reembolso do titular {CPF_PROTEGIDO}"
    assert item.projeto_atividade_principal == f"Emenda de {CPF_PROTEGIDO}"
    assert item.politica_principal == f"Política de {CPF_PROTEGIDO}"
    assert item.orgao_principal == f"Secretaria {CPF_PROTEGIDO}"
    assert _cpfs_na_resposta(resposta) == []
    assert CPF_VALIDO not in resposta.model_dump_json()


# --- Busca ``q`` (requisito 5; teste 12.10) ---------------------------------------------------


def _linhas_de_busca() -> list[dict[str, Any]]:
    return [
        _linha(1, cnpj=CNPJ_A, nome="Instituto Ação", empenhado="300.00"),
        _linha(2, cnpj=CNPJ_B, nome="Comércio Ágil ME", empenhado="200.00"),
        _linha(3, cnpj=CNPJ_C, nome="GRANTERRA LTDA", empenhado="100.00"),
        _linha(4, cnpj=None, nome="Fulano", empenhado="50.00"),
        # O nome tem dígitos, mas ``q`` numérica só procura no CNPJ.
        _linha(5, cnpj="55000000000102", nome="Posto 4242", empenhado="10.00"),
    ]


@pytest.mark.parametrize(
    ("q", "esperados"),
    [
        pytest.param("ação", [CNPJ_A], id="acento"),
        pytest.param("AÇÃO", [CNPJ_A], id="maiusculas_e_acento"),
        pytest.param("acao", [CNPJ_A], id="sem_acento"),
        pytest.param("  instituto    ACAO ", [CNPJ_A], id="espacos_colapsados"),
        pytest.param("comercio agil", [CNPJ_B], id="sem_acento_em_duas_palavras"),
        pytest.param("COMÉRCIO", [CNPJ_B], id="maiusculas_com_acento"),
        pytest.param("granterra", [CNPJ_C], id="minusculas"),
        pytest.param("ltd", [CNPJ_C], id="tres_caracteres"),
        pytest.param("naoexiste", [], id="sem_resultado"),
        pytest.param("pessoa fisica", [None], id="nome_do_grupo_pessoa_fisica"),
        pytest.param("CPF PROTEGIDO", [None], id="nome_do_grupo_em_maiusculas"),
    ],
)
def test_busca_por_nome_ignora_acento_e_maiusculas(q: str, esperados: list[str | None]) -> None:
    resposta = _lista(_linhas_de_busca(), q=q)

    assert [i.cnpj for i in resposta.itens] == esperados
    assert resposta.total == len(esperados)
    assert resposta.totais.quantidade_credores == len(esperados)


@pytest.mark.parametrize(
    ("q", "esperados"),
    [
        pytest.param("12345678000199", [CNPJ_A], id="cnpj_inteiro"),
        pytest.param("12.345.678/0001-99", [CNPJ_A], id="cnpj_pontuado"),
        pytest.param(" 12.345.678/0001-99 ", [CNPJ_A], id="cnpj_pontuado_com_espacos"),
        pytest.param("345678", [CNPJ_A], id="trecho_do_cnpj"),
        pytest.param("345.678", [CNPJ_A], id="trecho_pontuado"),
        pytest.param("987654", [CNPJ_B], id="trecho_de_outro_credor"),
        pytest.param("222333", [CNPJ_C], id="trecho_no_meio"),
        pytest.param("000110", [CNPJ_B], id="trecho_do_final_do_cnpj"),
        pytest.param(
            "0001", [CNPJ_A, CNPJ_B, CNPJ_C, "55000000000102"], id="trecho_em_varios_credores"
        ),
        pytest.param("4242", [], id="numero_do_nome_nao_conta"),
    ],
)
def test_busca_por_cnpj_com_e_sem_pontuacao(q: str, esperados: list[str]) -> None:
    resposta = _lista(_linhas_de_busca(), q=q)

    assert [i.cnpj for i in resposta.itens] == esperados
    # O grupo de pessoa física tem ``cnpj`` nulo e nunca casa com busca por CNPJ.
    assert None not in [i.cnpj for i in resposta.itens]


@pytest.mark.parametrize(
    "q",
    [
        pytest.param("12345678000", id="11_digitos_contidos_num_cnpj"),
        pytest.param("123.456.780-00", id="11_digitos_no_formato_de_cpf"),
        pytest.param(CPF_VALIDO, id="cpf_valido"),
    ],
)
def test_busca_de_11_digitos_devolve_itens_vazio_com_200(q: str) -> None:
    resposta = _lista(_linhas_de_busca(), q=q)

    assert resposta.itens == []
    assert resposta.total == 0
    assert resposta.totais == ZERADOS
    # Só a lista de itens some: tags e anos continuam descrevendo o Recorte_Ano.
    assert resposta.anos_disponiveis == [2026]
    assert sum(tag.quantidade_empenhos for tag in resposta.tags) == 5
    assert CPF_VALIDO not in resposta.model_dump_json()


@pytest.mark.parametrize(
    "q",
    [
        pytest.param("1234567800", id="10_digitos"),
        pytest.param("123456780001", id="12_digitos"),
        pytest.param("1234567800019", id="13_digitos"),
        pytest.param("12345678000199", id="14_digitos"),
    ],
)
def test_busca_de_10_a_14_digitos_exceto_11_nao_e_vazia_por_regra(q: str) -> None:
    resposta = _lista(_linhas_de_busca(), q=q)

    assert [i.cnpj for i in resposta.itens] == [CNPJ_A]


def test_busca_de_15_digitos_devolve_vazio_por_ser_maior_que_um_cnpj() -> None:
    # Requisito 5.3: "exatamente 11 dígitos ou mais de 14". 15 dígitos é mais de 14, e nenhum
    # CNPJ de 14 dígitos contém uma sequência de 15, então o resultado é vazio de qualquer jeito.
    q = "123456780001990"

    resposta = _lista(_linhas_de_busca(), q=q)

    assert resposta.itens == []
    assert resposta.total == 0
    assert resposta.totais == ZERADOS


@pytest.mark.parametrize(
    ("q", "tipo"),
    [
        pytest.param("123", "cnpj", id="3_digitos"),
        pytest.param("1234567800", "cnpj", id="10_digitos"),
        pytest.param("12345678000", "cnpj_vazio", id="11_digitos"),
        pytest.param("123456780001", "cnpj", id="12_digitos"),
        pytest.param("12345678000199", "cnpj", id="14_digitos"),
        pytest.param("123456780001990", "cnpj_vazio", id="15_digitos"),
        pytest.param("12.345.678/0001-99", "cnpj", id="14_digitos_pontuados"),
        pytest.param("abc", "nome", id="3_letras"),
        pytest.param("12345678000x", "nome", id="digitos_com_letra"),
        pytest.param(None, "nenhuma", id="sem_busca"),
    ],
)
def test_classificacao_da_busca_nas_bordas_de_digitos(q: str | None, tipo: str) -> None:
    assert classificar_busca_fornecedor(q).tipo == tipo


@pytest.mark.parametrize(
    "q",
    [
        pytest.param("ab", id="nome_de_2_letras"),
        pytest.param("a", id="nome_de_1_letra"),
        pytest.param(" ab ", id="nome_curto_com_espacos"),
        pytest.param("çã", id="nome_curto_com_acento"),
        pytest.param("12", id="cnpj_de_2_digitos"),
        pytest.param("1.2", id="cnpj_de_2_digitos_pontuados"),
        pytest.param("-/", id="so_pontuacao"),
    ],
)
def test_q_curta_levanta_erro_de_consulta_sem_ler_o_catalogo(q: str) -> None:
    # A classificação roda sem catálogo: o serviço a usa antes de acionar a carga (requisito 5.4).
    with pytest.raises(ErroConsultaDashboard) as excecao:
        classificar_busca_fornecedor(q)
    assert excecao.value.erros[0]["loc"] == ["query", "q"]

    with pytest.raises(ErroConsultaDashboard):
        _lista(_linhas_de_busca(), q=q)


# --- Tags e anos disponíveis (requisito 6; teste 12.11) ---------------------------------------


def _linhas_combinadas() -> list[dict[str, Any]]:
    """Sete linhas com credores, anos, elementos e processos variados, para os testes de filtro.

    =====  ====  =======  ========  ==========  =======  ========  ======
    Linha  Ano   Credor   Elemento  Empenhado   Liquid.  Pago      Proc.
    =====  ====  =======  ========  ==========  =======  ========  ======
    1      2026  A        33903900  100.00      50.00    20.00     real
    2      2026  A        33903000  200.00      0.00     0.00      real
    3      2026  B        33903900  400.00      400.00   400.00    real
    4      2026  B        (nulo)    50.00       0.00     0.00      real
    5      2025  A        33903900  1000.00     1000.00  1000.00   real
    6      2026  (nenhum) 33903900  30.00       30.00    30.00     real
    7      2026  C        33903000  70.00       0.00     0.00      000000000000
    =====  ====  =======  ========  ==========  =======  ========  ======
    """
    nome_a, nome_b = "Instituto Ação", "Comércio Ágil ME"
    reais = COD_PROCESSO
    return [
        _linha(
            n,
            ano=ano,
            cnpj=cnpj,
            nome=nome,
            elemento=el,
            empenhado=em,
            liquidado=li,
            pago=pg,
            processo=pr,
        )
        for n, ano, cnpj, nome, el, em, li, pg, pr in [
            (1, 2026, CNPJ_A, nome_a, "33903900", "100.00", "50.00", "20.00", reais),
            (2, 2026, CNPJ_A, nome_a, "33903000", "200.00", "0.00", "0.00", reais),
            (3, 2026, CNPJ_B, nome_b, "33903900", "400.00", "400.00", "400.00", reais),
            (4, 2026, CNPJ_B, nome_b, None, "50.00", "0.00", "0.00", reais),
            (5, 2025, CNPJ_A, nome_a, "33903900", "1000.00", "1000.00", "1000.00", reais),
            (6, 2026, None, "MARIA SOUZA", "33903900", "30.00", "30.00", "30.00", reais),
            (7, 2026, CNPJ_C, "Instituto Beta", "33903000", "70.00", "0.00", "0.00", SEM_PROCESSO),
        ]
    ]


def _tamanho_do_recorte_ano(linhas: Sequence[dict[str, Any]], ano: int | None) -> int:
    return sum(1 for linha in linhas if ano is None or linha["ano_empenho"] == ano)


FILTROS_DE_ANO: Final = (None, 2025, 2026, 2030)
FILTROS_DE_ELEMENTO: Final[tuple[tuple[str, ...], ...]] = (
    (),
    ("33903900",),
    ("33903900", "33903900", "-1"),
    ("99999999",),
)
FILTROS_DE_PAGOS: Final = (False, True)
FILTROS_DE_BUSCA: Final = (None, "instituto", "12345678000199", "12345678000", "zzz")


def test_soma_das_tags_e_igual_ao_tamanho_do_recorte_ano() -> None:
    # Uma linha com ``cod_elemento`` nulo e outra com ``"-1"``: as duas contam na tag ``"-1"``.
    linhas = [*_linhas_combinadas(), _linha(8, ano=2026, cnpj=CNPJ_B, elemento="-1")]

    for ano in (None, 2025, 2026, 2030):
        resposta = _lista(linhas, ano_empenho=ano)

        assert sum(t.quantidade_empenhos for t in resposta.tags) == _tamanho_do_recorte_ano(
            linhas, ano
        )

    tags_2026 = _lista(linhas, ano_empenho=2026).tags
    assert {t.cod_elemento: t.quantidade_empenhos for t in tags_2026} == {
        "33903900": 3,
        "33903000": 2,
        "-1": 2,
    }
    # Quantidade decrescente e, no empate, ``cod_elemento`` crescente.
    assert [t.cod_elemento for t in tags_2026] == ["33903900", "-1", "33903000"]


def test_tags_e_anos_nao_dependem_de_elemento_pagos_nem_busca() -> None:
    linhas = _linhas_combinadas()
    anos = _lista(linhas).anos_disponiveis
    assert anos == [2026, 2025]
    tags_por_ano = {ano: _lista(linhas, ano_empenho=ano).tags for ano in FILTROS_DE_ANO}

    for ano, elementos, pagos, q in product(
        FILTROS_DE_ANO, FILTROS_DE_ELEMENTO, FILTROS_DE_PAGOS, FILTROS_DE_BUSCA
    ):
        resposta = _lista(linhas, ano_empenho=ano, cod_elemento=elementos, apenas_pagos=pagos, q=q)

        assert resposta.anos_disponiveis == anos
        assert resposta.tags == tags_por_ano[ano]
        assert sum(t.quantidade_empenhos for t in resposta.tags) == _tamanho_do_recorte_ano(
            linhas, ano
        )


# --- Combinação de filtros (requisitos 4.6 e 4.7; teste 12.12) --------------------------------

ELEMENTO_SERVICOS: Final = ("33903900", "33903900")
"""``cod_elemento`` repetido na consulta, como a tela envia ao selecionar a mesma tag duas vezes."""


@pytest.mark.parametrize(
    ("filtros", "itens", "totais"),
    [
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ELEMENTO_SERVICOS},
            [
                (CNPJ_B, "400.00", "400.00", "400.00", 1),
                (CNPJ_A, "100.00", "50.00", "20.00", 1),
                (None, "30.00", "30.00", "30.00", 1),
            ],
            ("530.00", "480.00", "450.00", 3, 3),
            id="ano_e_elemento_repetido",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ELEMENTO_SERVICOS, "apenas_pagos": True},
            [
                (CNPJ_B, "400.00", "400.00", "400.00", 1),
                (CNPJ_A, "100.00", "50.00", "20.00", 1),
                (None, "30.00", "30.00", "30.00", 1),
            ],
            ("530.00", "480.00", "450.00", 3, 3),
            id="mais_apenas_pagos_que_mantem_todos",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ELEMENTO_SERVICOS, "q": "instituto"},
            [(CNPJ_A, "100.00", "50.00", "20.00", 1)],
            ("100.00", "50.00", "20.00", 1, 1),
            id="mais_busca_por_nome",
        ),
        pytest.param(
            {
                "ano_empenho": 2026,
                "cod_elemento": ELEMENTO_SERVICOS,
                "apenas_pagos": True,
                "q": "instituto",
            },
            [(CNPJ_A, "100.00", "50.00", "20.00", 1)],
            ("100.00", "50.00", "20.00", 1, 1),
            id="os_quatro_filtros",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ("33903000",)},
            [
                (CNPJ_A, "200.00", "0.00", "0.00", 1),
                (CNPJ_C, "70.00", "0.00", "0.00", 1),
            ],
            ("270.00", "0.00", "0.00", 2, 2),
            id="elemento_com_linha_sem_processo",
        ),
        pytest.param(
            {"ano_empenho": None, "cod_elemento": ELEMENTO_SERVICOS},
            [
                (CNPJ_A, "1100.00", "1050.00", "1020.00", 2),
                (CNPJ_B, "400.00", "400.00", "400.00", 1),
                (None, "30.00", "30.00", "30.00", 1),
            ],
            ("1530.00", "1480.00", "1450.00", 4, 3),
            id="todos_os_anos_somam_os_anos",
        ),
        pytest.param(
            {
                "ano_empenho": 2025,
                "cod_elemento": ELEMENTO_SERVICOS,
                "apenas_pagos": True,
                "q": "instituto",
            },
            [(CNPJ_A, "1000.00", "1000.00", "1000.00", 1)],
            ("1000.00", "1000.00", "1000.00", 1, 1),
            id="ano_anterior_com_os_quatro_filtros",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ("-1",)},
            [(CNPJ_B, "50.00", "0.00", "0.00", 1)],
            ("50.00", "0.00", "0.00", 1, 1),
            id="elemento_nulo_vale_menos_um",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ("33903000",), "q": "12345678000199"},
            [(CNPJ_A, "200.00", "0.00", "0.00", 1)],
            ("200.00", "0.00", "0.00", 1, 1),
            id="elemento_e_busca_por_cnpj",
        ),
    ],
)
def test_filtros_combinam_por_conjuncao(
    filtros: dict[str, Any], itens: list[Resumo], totais: tuple[str, str, str, int, int]
) -> None:
    linhas = _linhas_combinadas()

    resposta = _lista(linhas, **filtros)

    assert _resumo(resposta) == itens
    assert resposta.total == len(itens)
    assert resposta.totais == TotaisLista(
        empenhado=totais[0],
        liquidado=totais[1],
        pago=totais[2],
        quantidade_empenhos=totais[3],
        quantidade_credores=totais[4],
    )
    assert resposta.totais.quantidade_credores == resposta.total


@pytest.mark.parametrize(
    "filtros",
    [
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ("33903000",), "apenas_pagos": True},
            id="apenas_pagos_sobre_o_recorte_e_nao_sobre_o_credor",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ("-1",), "apenas_pagos": True},
            id="elemento_nulo_sem_pago",
        ),
        pytest.param(
            {"ano_empenho": 2026, "cod_elemento": ELEMENTO_SERVICOS, "q": "beta"},
            id="busca_fora_do_recorte",
        ),
        pytest.param({"ano_empenho": 2025, "q": "98765432000110"}, id="cnpj_sem_linha_no_ano"),
        pytest.param({"ano_empenho": 2030}, id="ano_sem_linha"),
        pytest.param({"cod_elemento": ("99999999",)}, id="elemento_inexistente"),
        pytest.param({"q": "12345678000"}, id="busca_de_11_digitos"),
    ],
)
def test_filtros_sem_linha_restante_devolvem_totais_zerados(filtros: dict[str, Any]) -> None:
    resposta = _lista(_linhas_combinadas(), **filtros)

    assert resposta.itens == []
    assert resposta.total == 0
    assert resposta.totais == ZERADOS
    assert resposta.totais.model_dump() == {
        "empenhado": "0.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "quantidade_empenhos": 0,
        "quantidade_credores": 0,
    }
    # O bloco do catálogo e os anos não dependem dos filtros.
    assert resposta.anos_disponiveis == [2026, 2025]
    assert resposta.catalogo.total_empenhos + resposta.catalogo.empenhos_sem_processo == 7


def test_sem_filtros_a_lista_fecha_com_o_catalogo() -> None:
    linhas = _linhas_combinadas()
    catalogo = catalogo_de(linhas)

    resposta = montar_lista_fornecedores(catalogo, ttl_s=TTL_S, limite=LIMITE_LISTA_MAXIMO)

    assert resposta.totais.quantidade_empenhos == (
        catalogo.total_empenhos + catalogo.empenhos_sem_processo
    )
    assert resposta.totais.empenhado == "1850.00"
    assert resposta.totais.liquidado == "1480.00"
    assert resposta.totais.pago == "1450.00"
    assert resposta.catalogo.ttl_s == TTL_S
    assert resposta.catalogo.carregado_em == catalogo.carregado_em
