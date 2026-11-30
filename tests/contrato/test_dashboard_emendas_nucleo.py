"""Núcleo puro da rota de empenhos de emenda (``montar_resposta_empenhos_emendas``), sem banco.

Cobre o Recorte_Emendas (linhas de ``linhas_por_processo`` e de ``linhas_sem_processo``), os
filtros por ano e por PA, a ordenação, a paginação, os totais, as Regras_Dinheiro, a ``situacao``
e o bloco ``catalogo``. As linhas são brutas, como saem de ``vw_empenho_atual``, e passam por
``construir_catalogo`` (via ``catalogo_de``). Nenhum teste usa banco ou a marca ``integracao``.

Os valores esperados estão escritos à mão, a partir das linhas de cada teste, e não saem de outra
chamada ao código testado. A única referência calculada é ``soma_regras_dinheiro``, do apoio, que
soma as Regras_Dinheiro fora do serviço.

Nas linhas de ``linhas_sem_processo`` com ``cod_processo`` bruto nulo, ``construir_catalogo``
guarda o código como ``""``. Os testes usam essas linhas só para o Recorte e a contagem, e não
afirmam o ``cod_processo`` do item delas: a regra atual é nulo apenas para a Sentinela
(``000000000000``).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Final, NamedTuple

import pytest
from apoio.dashboard_emendas import (
    catalogo_de,
    linha_empenho,
    soma_regras_dinheiro,
)

from smdhc_etl.services.dashboard_emendas import (
    RespostaEmpenhosEmendas,
    TotaisEmpenhosEmendas,
    montar_resposta_empenhos_emendas,
)
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoInfo,
    CatalogoProcessos,
    LinhaEmpenho,
)

TTL_S: Final = 300.0
LIMITE_MAXIMO: Final = 500

PROCESSO_A: Final = "6074202600047317"
PROCESSO_B: Final = "1234202500000011"

_DUAS_CASAS: Final = re.compile(r"^-?\d+\.\d{2}$")
_CAMPOS_DINHEIRO: Final = ("empenhado", "liquidado", "pago")

ZERADOS: Final = TotaisEmpenhosEmendas(
    empenhado="0.00", liquidado="0.00", pago="0.00", quantidade_empenhos=0
)


# --- Apoio local -----------------------------------------------------------------------------


class _Valores(NamedTuple):
    """Valores monetários de uma linha bruta, como texto; o padrão é um empenho de R$ 100,00."""

    total: str = "100.00"
    anulado: str = "0.00"
    liquido: str | None = None
    liquidado: str = "0.00"
    liquidado_restos: str | None = None
    pago: str = "0.00"
    pago_restos: str | None = None


_VALORES_PADRAO: Final = _Valores()


def _decimal(texto: str | None) -> Decimal | None:
    return None if texto is None else Decimal(texto)


def _linha(
    cod_empenho: int,
    *,
    emenda: bool = True,
    processo: str | None = PROCESSO_A,
    ano: int = 2026,
    data: date | None = date(2026, 3, 1),
    pa: str | None = "2001",
    valores: _Valores = _VALORES_PADRAO,
    **extras: Any,
) -> dict[str, Any]:
    """Linha bruta de ``vw_empenho_atual`` com emenda, processo, ano, data, PA e valores dados."""
    return linha_empenho(
        ano_empenho=ano,
        cod_empenho=cod_empenho,
        data_emissao=data,
        cod_processo=processo,
        cod_projeto_atividade=pa,
        is_emenda_parlamentar=emenda,
        val_total_empenhado=Decimal(valores.total),
        val_anulado_empenho=Decimal(valores.anulado),
        val_empenhado_liquido=_decimal(valores.liquido),
        val_liquidado=Decimal(valores.liquidado),
        val_liquidado_restos=_decimal(valores.liquidado_restos),
        val_pago_exercicio=Decimal(valores.pago),
        val_pago_restos=_decimal(valores.pago_restos),
        **extras,
    )


def _responder(
    catalogo: CatalogoProcessos,
    *,
    ano_empenho: int | None = None,
    cod_projeto_atividade: str | None = None,
    limite: int = LIMITE_MAXIMO,
    deslocamento: int = 0,
    ttl_s: float = TTL_S,
) -> RespostaEmpenhosEmendas:
    return montar_resposta_empenhos_emendas(
        catalogo,
        ano_empenho=ano_empenho,
        cod_projeto_atividade=cod_projeto_atividade,
        limite=limite,
        deslocamento=deslocamento,
        ttl_s=ttl_s,
    )


def _cods(resposta: RespostaEmpenhosEmendas) -> list[int]:
    """``cod_empenho`` dos itens, na ordem da resposta."""
    return [item.cod_empenho for item in resposta.itens]


def _linhas_de_emenda(catalogo: CatalogoProcessos) -> list[LinhaEmpenho]:
    """Linhas de emenda dos dois conjuntos do catálogo (referência independente do serviço)."""
    todas = [linha for linhas in catalogo.linhas_por_processo.values() for linha in linhas]
    todas.extend(catalogo.linhas_sem_processo)
    return [linha for linha in todas if linha.is_emenda_parlamentar]


def _valores_monetarios(resposta: RespostaEmpenhosEmendas) -> list[Any]:
    """Todo valor monetário da resposta serializada (itens e totais), como o cliente o recebe."""
    corpo = resposta.model_dump(mode="json")
    valores = [item[campo] for item in corpo["itens"] for campo in _CAMPOS_DINHEIRO]
    valores.extend(corpo["totais"][campo] for campo in _CAMPOS_DINHEIRO)
    return valores


# --- Recorte: linhas de emenda dos dois conjuntos ---------------------------------------------


def test_recorte_inclui_as_emendas_de_linhas_por_processo_e_de_linhas_sem_processo() -> None:
    catalogo = catalogo_de(
        [
            _linha(1),
            _linha(2),
            _linha(3, processo=SEM_PROCESSO),
            _linha(4, processo=None),
            _linha(5, emenda=False),
            _linha(6, emenda=False, processo=SEM_PROCESSO),
            _linha(7, emenda=False, processo=None),
        ]
    )
    # O cenário usa os dois conjuntos: sem isso o teste não provaria nada sobre o Recorte.
    assert sorted(linha.cod_empenho for linha in catalogo.linhas_sem_processo) == [3, 4, 6, 7]
    por_processo = [linha for linhas in catalogo.linhas_por_processo.values() for linha in linhas]
    assert sorted(linha.cod_empenho for linha in por_processo) == [1, 2, 5]

    resposta = _responder(catalogo)

    assert sorted(_cods(resposta)) == [1, 2, 3, 4]
    assert resposta.total == 4


def test_recorte_exclui_as_linhas_com_is_emenda_parlamentar_falso() -> None:
    catalogo = catalogo_de(
        [
            _linha(1),
            _linha(2, emenda=False),
            _linha(3, emenda=False, processo=SEM_PROCESSO),
            _linha(4, emenda=False, processo=None),
        ]
    )

    resposta = _responder(catalogo)

    assert _cods(resposta) == [1]
    assert resposta.total == 1


def test_catalogo_sem_nenhuma_emenda_devolve_recorte_vazio() -> None:
    catalogo = catalogo_de(
        [_linha(1, emenda=False), _linha(2, emenda=False, processo=SEM_PROCESSO)]
    )

    resposta = _responder(catalogo)

    assert resposta.itens == []
    assert resposta.total == 0
    assert resposta.totais == ZERADOS


def test_sem_filtros_total_e_o_numero_de_linhas_de_emenda_dos_dois_conjuntos() -> None:
    catalogo = catalogo_de(
        [
            _linha(1, processo=PROCESSO_A),
            _linha(2, processo=PROCESSO_B),
            _linha(3, processo=PROCESSO_A),
            _linha(4, processo=SEM_PROCESSO),
            _linha(5, processo=SEM_PROCESSO),
            _linha(6, processo=None),
            _linha(7, emenda=False),
            _linha(8, emenda=False, processo=SEM_PROCESSO),
        ]
    )

    resposta = _responder(catalogo)

    # 3 em linhas_por_processo e 3 em linhas_sem_processo, cada uma contada uma vez.
    assert resposta.total == 6
    assert len(resposta.itens) == 6
    assert len(set(_cods(resposta))) == 6
    assert resposta.totais.quantidade_empenhos == 6


def test_cada_empenho_vira_um_item_sem_agrupar_por_processo() -> None:
    # Mesmo processo, mesmo credor e mesmo PA: dois empenhos, dois itens.
    catalogo = catalogo_de(
        [
            _linha(10, ano=2025, data=date(2025, 12, 31), pa="9234", objeto="Reforma da escola"),
            _linha(11, ano=2025, data=date(2025, 12, 30), pa="9234"),
        ]
    )

    resposta = _responder(catalogo)

    assert _cods(resposta) == [10, 11]
    assert resposta.itens[0].model_dump(mode="json") == {
        "ano_empenho": 2025,
        "cod_empenho": 10,
        "data_emissao": "2025-12-31",
        "cod_processo": PROCESSO_A,
        "cod_orgao": "10",
        "desc_orgao": "Secretaria A",
        "cod_projeto_atividade": "9234",
        "desc_projeto_atividade": "Atividade",
        "cod_elemento": "33903900",
        "desc_elemento": "Serviços",
        "credor_exibicao": "Instituto Ação",
        "cnpj_credor": "12345678000199",
        "objeto": "Reforma da escola",
        "origem": "PAINEL",
        "empenhado": "100.00",
        "liquidado": "0.00",
        "pago": "0.00",
        "situacao": "empenhado",
    }


def test_cod_processo_e_nulo_para_a_sentinela_e_mantido_com_16_digitos() -> None:
    catalogo = catalogo_de(
        [
            _linha(1, processo=PROCESSO_A),
            _linha(2, processo="6074.2026/0004731-7"),
            _linha(3, processo=SEM_PROCESSO),
        ]
    )

    itens = {item.cod_empenho: item for item in _responder(catalogo).itens}

    assert itens[1].cod_processo == PROCESSO_A
    assert itens[2].cod_processo == PROCESSO_A
    assert itens[3].cod_processo is None


# --- Filtros ---------------------------------------------------------------------------------


def _linhas_filtros() -> list[dict[str, Any]]:
    """Sete linhas, em ambos os conjuntos. As de código 6 e 7 não são emenda."""
    return [
        _linha(1, ano=2025, pa="2001"),
        _linha(2, ano=2026, pa="2001", processo=SEM_PROCESSO),
        _linha(3, ano=2026, pa="9234"),
        _linha(4, ano=2026, pa="9234", processo=SEM_PROCESSO),
        _linha(5, ano=2025, pa="3003"),
        _linha(6, ano=2026, pa="7777", emenda=False),
        _linha(7, ano=2025, pa="9234", emenda=False, processo=SEM_PROCESSO),
    ]


@pytest.mark.parametrize(
    ("ano", "pa", "esperados"),
    [
        pytest.param(None, None, [1, 2, 3, 4, 5], id="sem-filtros"),
        pytest.param(2026, None, [2, 3, 4], id="so-ano"),
        pytest.param(2025, None, [1, 5], id="so-ano-outro"),
        pytest.param(None, "2001", [1, 2], id="so-pa-em-dois-anos"),
        pytest.param(None, "9234", [3, 4], id="so-pa-ignora-linha-que-nao-e-emenda"),
        pytest.param(None, "3003", [5], id="so-pa-de-uma-linha"),
        pytest.param(2026, "2001", [2], id="ano-e-pa"),
        pytest.param(2026, "9234", [3, 4], id="ano-e-pa-nos-dois-conjuntos"),
        pytest.param(2025, "2001", [1], id="ano-e-pa-outro-ano"),
    ],
)
def test_filtros_ano_e_pa_sozinhos_e_combinados(
    ano: int | None, pa: str | None, esperados: list[int]
) -> None:
    resposta = _responder(catalogo_de(_linhas_filtros()), ano_empenho=ano, cod_projeto_atividade=pa)

    assert sorted(_cods(resposta)) == esperados
    assert resposta.total == len(esperados)
    assert resposta.totais.quantidade_empenhos == len(esperados)
    assert resposta.ano_empenho == ano
    assert resposta.cod_projeto_atividade == pa


@pytest.mark.parametrize(
    ("ano", "pa"),
    [
        pytest.param(2024, None, id="ano-sem-linha"),
        pytest.param(None, "NAOEXISTE", id="pa-inexistente"),
        pytest.param(None, "7777", id="pa-so-de-linha-que-nao-e-emenda"),
        pytest.param(2025, "9234", id="cada-filtro-casa-mas-juntos-nao"),
        pytest.param(2026, "3003", id="cada-filtro-casa-mas-juntos-nao-outro-ano"),
    ],
)
def test_filtros_sem_correspondencia_devolvem_recorte_vazio(
    ano: int | None, pa: str | None
) -> None:
    resposta = _responder(catalogo_de(_linhas_filtros()), ano_empenho=ano, cod_projeto_atividade=pa)

    assert resposta.itens == []
    assert resposta.total == 0
    assert resposta.totais == ZERADOS
    assert resposta.totais.empenhado == "0.00"
    assert resposta.totais.quantidade_empenhos == 0


# --- Paginação, deslocamento e totais ---------------------------------------------------------

TOTAIS_PAGINACAO: Final = TotaisEmpenhosEmendas(
    empenhado="280.35", liquidado="29.75", pago="31.50", quantidade_empenhos=7
)
"""Soma, à mão, das 7 emendas de ``_linhas_paginacao``: empenhado ``10c + 0,05``, liquidado
``c + 0,25`` e pago ``c + 0,50`` para ``c`` de 1 a 7."""


def _linhas_paginacao() -> list[dict[str, Any]]:
    """Sete emendas (códigos 1 a 7, datas crescentes com o código, nos dois conjuntos) e duas
    linhas que não são emenda, mais novas e de valor alto: se entrassem, apareceriam primeiro."""
    emendas = [
        _linha(
            cod,
            processo=PROCESSO_A if cod % 2 else SEM_PROCESSO,
            data=date(2026, 1, cod),
            valores=_Valores(total=f"{cod * 10}.05", liquidado=f"{cod}.25", pago=f"{cod}.50"),
        )
        for cod in range(1, 8)
    ]
    fora = [
        _linha(
            cod,
            emenda=False,
            processo=PROCESSO_A if cod == 8 else SEM_PROCESSO,
            data=date(2026, 2, cod),
            valores=_Valores(total="9999.00", liquidado="9999.00", pago="9999.00"),
        )
        for cod in (8, 9)
    ]
    return [*emendas, *fora]


@pytest.mark.parametrize(
    ("limite", "deslocamento", "esperados"),
    [
        pytest.param(3, 0, [7, 6, 5], id="primeira-pagina"),
        pytest.param(3, 3, [4, 3, 2], id="pagina-do-meio"),
        pytest.param(3, 6, [1], id="ultima-pagina-incompleta"),
        pytest.param(1, 0, [7], id="limite-1-primeiro"),
        pytest.param(1, 6, [1], id="limite-1-ultimo"),
        pytest.param(2, 5, [2, 1], id="limite-passa-do-fim"),
        pytest.param(7, 0, [7, 6, 5, 4, 3, 2, 1], id="limite-igual-ao-total"),
        pytest.param(LIMITE_MAXIMO, 0, [7, 6, 5, 4, 3, 2, 1], id="limite-maximo-maior-que-total"),
    ],
)
def test_paginacao_com_limite_e_deslocamento_mantem_total_e_totais(
    limite: int, deslocamento: int, esperados: list[int]
) -> None:
    resposta = _responder(
        catalogo_de(_linhas_paginacao()), limite=limite, deslocamento=deslocamento
    )

    assert _cods(resposta) == esperados
    assert resposta.limite == limite
    assert resposta.deslocamento == deslocamento
    assert resposta.total == 7
    assert resposta.totais == TOTAIS_PAGINACAO


@pytest.mark.parametrize("deslocamento", [7, 8, 1000])
def test_deslocamento_igual_ou_maior_que_total_devolve_itens_vazio_com_total_correto(
    deslocamento: int,
) -> None:
    resposta = _responder(catalogo_de(_linhas_paginacao()), limite=3, deslocamento=deslocamento)

    assert resposta.itens == []
    assert resposta.deslocamento == deslocamento
    assert resposta.total == 7
    assert resposta.totais == TOTAIS_PAGINACAO


def test_soma_dos_valores_das_paginas_e_igual_aos_totais() -> None:
    catalogo = catalogo_de(_linhas_paginacao())

    paginas = [_responder(catalogo, limite=3, deslocamento=inicio) for inicio in (0, 3, 6)]

    assert [len(pagina.itens) for pagina in paginas] == [3, 3, 1]
    assert all(pagina.total == 7 for pagina in paginas)
    assert all(pagina.totais == paginas[0].totais for pagina in paginas)
    itens = [item for pagina in paginas for item in pagina.itens]
    assert [item.cod_empenho for item in itens] == [7, 6, 5, 4, 3, 2, 1]
    totais = paginas[0].totais
    somas = tuple(
        sum((Decimal(getattr(item, campo)) for item in itens), Decimal(0))
        for campo in _CAMPOS_DINHEIRO
    )
    assert somas == (Decimal("280.35"), Decimal("29.75"), Decimal("31.50"))
    assert somas == (Decimal(totais.empenhado), Decimal(totais.liquidado), Decimal(totais.pago))
    # Referência independente do serviço: a soma das Regras_Dinheiro das linhas de emenda.
    assert somas == soma_regras_dinheiro(_linhas_de_emenda(catalogo))


# --- Ordenação -------------------------------------------------------------------------------


def _linhas_ordenacao() -> list[dict[str, Any]]:
    """Oito emendas com datas repetidas e nulas, nos dois conjuntos, e uma linha mais nova que não
    é emenda. A ordem esperada é ``[2, 7, 1, 6, 8, 5, 4, 3]``:

    - ``2``: 10/05/2026, a mais recente;
    - ``7``, ``1`` e ``6``: 01/03/2026, empate por ``ano_empenho`` (2026, 2026, 2025) e, no mesmo
      ano, por ``cod_empenho`` (7 antes de 1; o ``1`` vem antes do ``6`` pelo ano, não pelo código);
    - ``8``: 01/01/2024;
    - ``5``, ``4`` e ``3``: sem data, por último, também por ``ano_empenho`` e ``cod_empenho``.
    """
    return [
        _linha(1, ano=2026, data=date(2026, 3, 1), processo=PROCESSO_A),
        _linha(2, ano=2026, data=date(2026, 5, 10), processo=SEM_PROCESSO),
        _linha(3, ano=2025, data=None, processo=PROCESSO_B),
        _linha(4, ano=2026, data=None, processo=SEM_PROCESSO),
        _linha(5, ano=2026, data=None, processo=PROCESSO_A),
        _linha(6, ano=2025, data=date(2026, 3, 1), processo=PROCESSO_A),
        _linha(7, ano=2026, data=date(2026, 3, 1), processo=SEM_PROCESSO),
        _linha(8, ano=2026, data=date(2024, 1, 1), processo=PROCESSO_B),
        _linha(9, ano=2027, data=date(2027, 1, 1), emenda=False),
    ]


@pytest.mark.parametrize("inverter", [False, True], ids=["ordem-original", "ordem-invertida"])
def test_itens_ordenados_por_data_decrescente_nulas_por_ultimo_e_desempate_por_ano_e_codigo(
    inverter: bool,
) -> None:
    linhas = _linhas_ordenacao()
    if inverter:
        linhas.reverse()

    resposta = _responder(catalogo_de(linhas))

    assert _cods(resposta) == [2, 7, 1, 6, 8, 5, 4, 3]
    assert [item.data_emissao for item in resposta.itens][-3:] == [None, None, None]


# --- Regras_Dinheiro e situação --------------------------------------------------------------


@pytest.mark.parametrize(
    ("valores", "esperado"),
    [
        pytest.param(
            _Valores(
                total="1000.00",
                anulado="100.00",
                liquidado="300.00",
                liquidado_restos="50.00",
                pago="200.00",
                pago_restos="25.00",
            ),
            ("900.00", "350.00", "225.00"),
            id="liquido-e-total-menos-anulado-e-restos-somados",
        ),
        pytest.param(
            _Valores(
                total="1000.00",
                anulado="100.00",
                liquido="800.00",
                liquidado="300.00",
                pago="200.00",
            ),
            ("800.00", "300.00", "200.00"),
            id="liquido-da-view-prevalece-e-restos-nulos-valem-zero",
        ),
        pytest.param(
            _Valores(
                total="10.00",
                liquido="7.00",
                liquidado="1.00",
                liquidado_restos="0.00",
                pago="2.00",
                pago_restos="0.50",
            ),
            ("7.00", "1.00", "2.50"),
            id="restos-zero-ou-parciais",
        ),
    ],
)
@pytest.mark.parametrize(
    "processo", [PROCESSO_A, SEM_PROCESSO], ids=["com-processo", "sem-processo"]
)
def test_item_aplica_as_regras_de_dinheiro(
    valores: _Valores, esperado: tuple[str, str, str], processo: str
) -> None:
    resposta = _responder(catalogo_de([_linha(1, processo=processo, valores=valores)]))

    item = resposta.itens[0]
    assert (item.empenhado, item.liquidado, item.pago) == esperado
    totais = resposta.totais
    assert (totais.empenhado, totais.liquidado, totais.pago) == esperado


def test_totais_somam_as_regras_de_dinheiro_de_todas_as_linhas_do_recorte() -> None:
    catalogo = catalogo_de(
        [
            _linha(
                1,
                valores=_Valores(
                    total="1000.00",
                    anulado="100.00",
                    liquidado="300.00",
                    liquidado_restos="50.00",
                    pago="200.00",
                    pago_restos="25.00",
                ),
            ),
            _linha(
                2,
                processo=SEM_PROCESSO,
                valores=_Valores(total="500.00", liquidado="40.00", pago="10.00"),
            ),
            _linha(
                3,
                processo=None,
                valores=_Valores(
                    total="200.50",
                    anulado="0.25",
                    liquidado="100.10",
                    liquidado_restos="0.05",
                    pago="0.00",
                    pago_restos="0.10",
                ),
            ),
            _linha(
                4,
                emenda=False,
                valores=_Valores(total="9999.00", liquidado="9999.00", pago="9999.00"),
            ),
        ]
    )

    totais = _responder(catalogo).totais

    assert totais == TotaisEmpenhosEmendas(
        empenhado="1600.25", liquidado="490.15", pago="235.10", quantidade_empenhos=3
    )
    assert (totais.empenhado, totais.liquidado, totais.pago) == tuple(
        f"{soma:.2f}" for soma in soma_regras_dinheiro(_linhas_de_emenda(catalogo))
    )


@pytest.mark.parametrize(
    ("valores", "esperada"),
    [
        pytest.param(_Valores(total="100.00", anulado="100.00"), "anulado", id="anulado-total"),
        pytest.param(_Valores(total="100.00", liquido="0.00"), "anulado", id="anulado-da-view"),
        pytest.param(_Valores(total="100.00", pago="100.00"), "pago", id="pago-exato"),
        pytest.param(_Valores(total="100.00", pago="150.00"), "pago", id="pago-acima-do-empenhado"),
        pytest.param(
            _Valores(total="100.00", pago="40.00", pago_restos="60.00"),
            "pago",
            id="pago-com-restos",
        ),
        pytest.param(_Valores(total="100.00", pago="30.00"), "pago_parcial", id="pago-parcial"),
        pytest.param(
            _Valores(total="100.00", pago_restos="30.00"), "pago_parcial", id="pago-parcial-restos"
        ),
        pytest.param(_Valores(total="100.00", liquidado="50.00"), "liquidado", id="liquidado"),
        pytest.param(
            _Valores(total="100.00", liquidado_restos="50.00"), "liquidado", id="liquidado-restos"
        ),
        pytest.param(_Valores(total="100.00"), "empenhado", id="empenhado"),
        pytest.param(_Valores(total="0.00"), "empenhado", id="empenhado-zerado"),
    ],
)
def test_situacao_do_item(valores: _Valores, esperada: str) -> None:
    resposta = _responder(catalogo_de([_linha(1, valores=valores)]))

    assert resposta.itens[0].situacao == esperada


# --- Dinheiro como texto de duas casas -------------------------------------------------------


def test_todo_valor_monetario_e_texto_com_duas_casas() -> None:
    catalogo = catalogo_de(
        [
            _linha(1, valores=_Valores(total="100", liquidado="1234.5", pago="0.1")),
            _linha(
                2,
                processo=SEM_PROCESSO,
                valores=_Valores(total="1E+7", liquidado="0", pago="3.14159"),
            ),
            _linha(3, processo=None, valores=_Valores(total="0", liquido="-5", pago="0.005")),
        ]
    )

    resposta = _responder(catalogo)

    itens = {item.cod_empenho: item for item in resposta.itens}
    assert (itens[1].empenhado, itens[1].liquidado, itens[1].pago) == ("100.00", "1234.50", "0.10")
    assert (itens[2].empenhado, itens[2].pago) == ("10000000.00", "3.14")
    assert (itens[3].empenhado, itens[3].pago) == ("-5.00", "0.01")
    valores = _valores_monetarios(resposta)
    assert len(valores) == 3 * 3 + 3
    assert all(isinstance(valor, str) and _DUAS_CASAS.fullmatch(valor) for valor in valores)


def test_zero_sai_como_0_00_sem_sinal_negativo() -> None:
    # Valores que arredondam para zero por baixo, com o sinal negativo, em cada campo.
    valores = _Valores(
        total="0.00",
        liquido="-0.004",
        liquidado="-0.00",
        liquidado_restos="-0.001",
        pago="-0.004",
        pago_restos="-0.00",
    )

    resposta = _responder(catalogo_de([_linha(1, valores=valores)]))

    item = resposta.itens[0]
    assert (item.empenhado, item.liquidado, item.pago) == ("0.00", "0.00", "0.00")
    assert resposta.totais == TotaisEmpenhosEmendas(
        empenhado="0.00", liquidado="0.00", pago="0.00", quantidade_empenhos=1
    )
    assert "-0.00" not in _valores_monetarios(resposta)


# --- Bloco catalogo --------------------------------------------------------------------------


def test_catalogo_traz_os_contadores_do_snapshot_e_o_ttl_recebido() -> None:
    carregado_em = datetime(2026, 11, 25, 12, 30, tzinfo=UTC)
    catalogo = catalogo_de(
        [
            _linha(1, processo=PROCESSO_A),
            _linha(2, processo=PROCESSO_A, emenda=False),
            _linha(3, processo=PROCESSO_B, emenda=False),
            _linha(4, processo=SEM_PROCESSO),
            _linha(5, processo=None, emenda=False),
        ],
        carregado_em=carregado_em,
    )
    esperado = CatalogoInfo(
        total_processos=2,
        total_empenhos=3,
        empenhos_sem_processo=2,
        carregado_em=carregado_em,
        ttl_s=123.5,
    )

    # Os contadores são os do snapshot inteiro, não os do Recorte: sem ou com filtro, não mudam.
    assert _responder(catalogo, ttl_s=123.5).catalogo == esperado
    assert _responder(catalogo, ano_empenho=2099, ttl_s=123.5).catalogo == esperado
    assert _responder(catalogo, ttl_s=123.5).total == 2
