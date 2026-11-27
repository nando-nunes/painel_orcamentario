"""Propriedades do catálogo em memória de processos (``construir_catalogo``).

A tarefa 3.9 abre o arquivo com a Property 8 (sem CPF). As tarefas 3.10 a 3.12 acrescentam as
propriedades 11, 18 e 17 abaixo, reaproveitando as estratégias da seção "Estratégias".
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from test_dashboard_processos_catalogo import _linha

from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoProcessos,
    ConsultaClassificada,
    LinhaEmpenho,
    buscar,
    classificar_consulta,
    construir_catalogo,
    mapear_contratos,
    mapear_reservas,
    normalizar_processo,
)
from smdhc_etl.utils.lgpd import cpf_valido

CARREGADO_EM = datetime(2026, 11, 25, tzinfo=UTC)

_CPF_FORMATADO = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_ONZE_DIGITOS = re.compile(r"(?<!\d)\d{11}(?!\d)")

# --- Estratégias ------------------------------------------------------------------------------


def _digitos_verificadores(base: list[int]) -> str:
    """Os 11 dígitos de um CPF a partir dos 9 primeiros, pela conta da Receita."""
    digitos = list(base)
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        digitos.append(soma * 10 % 11 % 10)
    return "".join(map(str, digitos))


def _formatar_cpf(cpf: str) -> str:
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


cpfs_st: st.SearchStrategy[str] = (
    st.lists(st.integers(0, 9), min_size=9, max_size=9)
    .map(_digitos_verificadores)
    .filter(cpf_valido)  # recusa as sequências de um dígito só (111.111.111-11 e afins)
)
"""CPF com os dois dígitos verificadores corretos, só com dígitos."""

_letras_st = st.text(
    alphabet=st.characters(categories=("Lu", "Ll"), max_codepoint=0x24F), min_size=0, max_size=12
)
_separadores_st = st.sampled_from([" ", ", ", " - ", " / "])


@st.composite
def textos_com_cpf_st(draw: st.DrawFn, cpf: str) -> str:
    """Texto livre (nome de credor, objeto, descrição) com ``cpf`` no começo, no meio ou no fim.

    O CPF aparece com ou sem pontuação. Os textos ao redor só têm letras, então o CPF nunca fica
    colado em outro dígito.
    """
    escrito = draw(st.sampled_from([cpf, _formatar_cpf(cpf)]))
    antes = draw(_letras_st)
    depois = draw(_letras_st)
    sep_antes = draw(_separadores_st) if antes else ""
    sep_depois = draw(_separadores_st) if depois else ""
    return f"{antes}{sep_antes}{escrito}{sep_depois}{depois}"


CAMPOS_COM_CPF = (
    "credor_exibicao",
    "objeto",
    "desc_orgao",
    "desc_unidade",
    "desc_projeto_atividade",
    "desc_elemento",
    "desc_politica",
)

CODIGOS_PROCESSO = ("6074202600047317", "6074.2026/0004731-7", "1234202500000011")


class _CasoCpf:
    """Um conjunto de linhas brutas com CPFs plantados e a lista dos CPFs usados."""

    def __init__(self, linhas: list[dict[str, Any]], cpfs: list[str]) -> None:
        self.linhas = linhas
        self.cpfs = cpfs


@st.composite
def casos_cpf_st(draw: st.DrawFn) -> _CasoCpf:
    """De 1 a 5 empenhos. Cada um planta um CPF em cada campo de texto livre sorteado.

    O primeiro empenho sempre tem processo e o último pode ser sem processo (sentinela ou nulo),
    para a propriedade cobrir ``linhas_sem_processo``.
    """
    quantidade = draw(st.integers(1, 5))
    linhas: list[dict[str, Any]] = []
    cpfs: list[str] = []
    for cod_empenho in range(1, quantidade + 1):
        cod_processo = (
            draw(st.sampled_from(CODIGOS_PROCESSO))
            if cod_empenho == 1
            else draw(st.sampled_from([*CODIGOS_PROCESSO, SEM_PROCESSO, None]))
        )
        campos = draw(
            st.lists(st.sampled_from(CAMPOS_COM_CPF), min_size=1, max_size=len(CAMPOS_COM_CPF))
        )
        sobrescritas: dict[str, Any] = {}
        for campo in campos:
            cpf = draw(cpfs_st)
            cpfs.append(cpf)
            sobrescritas[campo] = draw(textos_com_cpf_st(cpf))
        if "credor_exibicao" in sobrescritas:
            # CPF no nome só chega pelo MEI, que tem CNPJ; sem CNPJ a view já troca o nome.
            sobrescritas["cnpj_credor"] = draw(st.sampled_from([None, "12345678000199"]))
        linhas.append(_linha(cod_empenho=cod_empenho, cod_processo=cod_processo, **sobrescritas))
    return _CasoCpf(linhas, cpfs)


# --- Helpers de varredura ---------------------------------------------------------------------


def cpfs_validos_em(texto: str) -> list[str]:
    """CPFs válidos de ``texto``: formatados (sempre) e 11 dígitos seguidos que fecham a conta."""
    achados = _CPF_FORMATADO.findall(texto)
    achados += [d for d in _ONZE_DIGITOS.findall(texto) if cpf_valido(d)]
    return achados


def _strings(valor: object) -> Iterator[str]:
    """Toda ``str`` de um valor aninhado (campos de ``NamedTuple``, listas, mapas)."""
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, Mapping):
        for chave, item in valor.items():
            yield from _strings(chave)
            yield from _strings(item)
    elif isinstance(valor, (tuple, list)):
        for item in valor:
            yield from _strings(item)


def _sem_cpf(valor: object, cpfs: list[str]) -> bool:
    """``valor`` não tem CPF válido, nem os ``cpfs`` plantados (com ou sem pontuação)."""
    for texto in _strings(valor):
        if cpfs_validos_em(texto):
            return False
        if any(cpf in texto or _formatar_cpf(cpf) in texto for cpf in cpfs):
            return False
    return True


def _todas_as_linhas(catalogo: CatalogoProcessos) -> list[tuple[Any, ...]]:
    por_processo = [ls for linhas in catalogo.linhas_por_processo.values() for ls in linhas]
    return [tuple(linha) for linha in (*por_processo, *catalogo.linhas_sem_processo)]


# --- Property 8: Sem CPF ----------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(caso=casos_cpf_st())
def test_property_8_catalogo_e_busca_nao_expoem_cpf(caso: _CasoCpf) -> None:
    """**Property 8: Sem CPF**

    Nenhuma string do catálogo (linhas de processos, ``linhas_sem_processo`` e textos de busca) nem
    da resposta da busca tem CPF válido, e buscar pelos dígitos do CPF não devolve item por credor
    nem por objeto.

    **Validates: Design, Correctness Properties, Property 8**
    """
    catalogo = construir_catalogo(caso.linhas, carregado_em=CARREGADO_EM)

    # 1. Linhas guardadas, inclusive as sem processo.
    for linha in _todas_as_linhas(catalogo):
        assert _sem_cpf(linha, caso.cpfs), linha

    # 2. Textos do índice de busca (já normalizados).
    for processo in catalogo.indice:
        assert _sem_cpf([processo.texto_credor, processo.texto_objeto], caso.cpfs)

    # 3. Resposta da busca: o item sai do índice, sem CPF em nenhum campo.
    itens, _ = buscar(catalogo, ConsultaClassificada("vazia"), 50)
    assert _sem_cpf([item.model_dump(mode="json") for item in itens], caso.cpfs)

    # 4. Buscar pelo CPF (só dígitos, formatado ou como texto puro) não casa credor nem objeto.
    for cpf in caso.cpfs:
        for consulta in (
            classificar_consulta(cpf),
            classificar_consulta(_formatar_cpf(cpf)),
            ConsultaClassificada("texto", texto_normalizado=cpf),
            ConsultaClassificada("texto", texto_normalizado=_formatar_cpf(cpf)),
        ):
            itens, total = buscar(catalogo, consulta, 50)
            assert all(item.correspondencia.startswith("numero_") for item in itens)
            if consulta.tipo == "texto":
                assert (itens, total) == ([], 0)


@settings(max_examples=100, deadline=None)
@given(
    cpf=cpfs_st,
    texto=st.data(),
    historico_nulo=st.booleans(),
)
def test_property_8_reservas_nao_expoem_cpf(
    cpf: str, texto: st.DataObject, historico_nulo: bool
) -> None:
    """**Property 8: Sem CPF** (``historico_reserva`` e a descrição do PA da reserva)

    **Validates: Design, Correctness Properties, Property 8**
    """
    historico = None if historico_nulo else texto.draw(textos_com_cpf_st(cpf))
    descricao = texto.draw(textos_com_cpf_st(cpf))
    secao = mapear_reservas(
        [
            {
                "ano_reserva": 2026,
                "cod_reserva_sof": 10,
                "data_efetivacao": date(2026, 3, 1),
                "desc_projeto_atividade": descricao,
                "vl_reservado": None,
                "vl_cancelado_reserva": None,
                "vl_empenhado": None,
                "vl_saldo_reserva": None,
                "historico_reserva": historico,
            }
        ]
    )
    (reserva,) = secao.itens
    assert reserva.desc_projeto_atividade is not None
    assert _sem_cpf(secao.model_dump(mode="json"), [cpf])
    assert historico_nulo == (reserva.historico_reserva is None)


# --- Property 11: Sentinela fora do catálogo --------------------------------------------------

_SEM_16_DIGITOS = (
    SEM_PROCESSO,
    "",
    None,
    "123456789012",  # 12 dígitos que não são a sentinela
    "12345678901234567",  # 17 dígitos
    "sem numero",
    "6074.2026/000473",  # formato SEI incompleto
)


def _formatar_sei(cod: str) -> str:
    return f"{cod[:4]}.{cod[4:8]}/{cod[8:15]}-{cod[15]}"


codigos_16_digitos_st: st.SearchStrategy[str] = st.text(
    alphabet="0123456789", min_size=16, max_size=16
).filter(lambda cod: SEM_PROCESSO not in cod)
"""16 dígitos que não contêm a sentinela (a busca parcial por ela não pode casar processo real)."""


@st.composite
def linhas_mistas_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    """De 0 a 12 empenhos, com ``cod_processo`` de 16 dígitos (puro ou formatado) ou sem 16 dígitos.

    Cada empenho tem ``cod_empenho`` próprio, que identifica a linha no teste.
    """
    quantidade = draw(st.integers(0, 12))
    linhas: list[dict[str, Any]] = []
    for cod_empenho in range(1, quantidade + 1):
        if draw(st.booleans()):
            cod16 = draw(codigos_16_digitos_st)
            bruto: str | None = draw(st.sampled_from([cod16, _formatar_sei(cod16)]))
        else:
            bruto = draw(st.sampled_from(_SEM_16_DIGITOS))
        linhas.append(_linha(cod_empenho=cod_empenho, cod_processo=bruto))
    return linhas


@settings(max_examples=100, deadline=None)
@given(linhas=linhas_mistas_st())
def test_property_11_sentinela_fora_do_catalogo(linhas: list[dict[str, Any]]) -> None:
    """**Property 11: Sentinela fora do catálogo**

    ``000000000000`` não aparece na busca, ``total_processos`` conta só processos de 16 dígitos,
    ``total_empenhos + len(linhas_sem_processo)`` é o número de linhas lidas e
    ``linhas_sem_processo`` tem exatamente as linhas cujo ``cod_processo`` não tem 16 dígitos.

    **Validates: Design, Correctness Properties, Property 11**
    """
    catalogo = construir_catalogo(linhas, carregado_em=CARREGADO_EM)

    # Referência escrita à parte: dígitos de cada linha com 16 dígitos, ou None.
    def _cod16(bruto: str | None) -> str | None:
        limpo = re.sub(r"[.\-/ ]", "", bruto or "")
        return limpo if re.fullmatch(r"[0-9]{16}", limpo) else None

    esperado_com: dict[int, str] = {}
    for linha in linhas:
        cod = _cod16(linha["cod_processo"])
        if cod is not None:
            esperado_com[linha["cod_empenho"]] = cod
    esperado_sem = {
        linha["cod_empenho"] for linha in linhas if _cod16(linha["cod_processo"]) is None
    }

    # Conservação: nenhuma linha é descartada.
    assert catalogo.total_empenhos + len(catalogo.linhas_sem_processo) == len(linhas)

    # linhas_sem_processo tem exatamente as linhas sem 16 dígitos.
    assert {linha.cod_empenho for linha in catalogo.linhas_sem_processo} == esperado_sem
    assert len(catalogo.linhas_sem_processo) == len(esperado_sem)
    assert all(
        normalizar_processo(linha.cod_processo) is None for linha in catalogo.linhas_sem_processo
    )

    # Os processos têm 16 dígitos e só as linhas com 16 dígitos entram neles.
    assert all(len(cod) == 16 and cod.isdigit() for cod in catalogo.linhas_por_processo)
    guardados = {
        linha.cod_empenho: cod for cod, ls in catalogo.linhas_por_processo.items() for linha in ls
    }
    assert guardados == esperado_com
    assert catalogo.total_empenhos == len(esperado_com)

    # total_processos conta só processos de 16 dígitos.
    assert catalogo.total_processos == len(set(esperado_com.values()))
    assert [p.cod_processo for p in catalogo.indice] == sorted(set(esperado_com.values()))

    # A sentinela não está no catálogo nem na busca.
    assert SEM_PROCESSO not in catalogo.linhas_por_processo
    assert all(p.cod_processo != SEM_PROCESSO for p in catalogo.indice)
    for consulta in (
        classificar_consulta(SEM_PROCESSO),
        ConsultaClassificada("vazia"),
    ):
        itens, total = buscar(catalogo, consulta, 50)
        assert all(item.cod_processo != SEM_PROCESSO for item in itens)
        assert all(len(item.cod_processo) == 16 for item in itens)
        if consulta.tipo == "numero":
            assert (itens, total) == ([], 0)
        else:
            assert total == catalogo.total_processos


# --- Property 18: Emenda preservada no catálogo -----------------------------------------------


@st.composite
def linhas_com_emenda_st(draw: st.DrawFn) -> list[dict[str, Any]]:
    """De 0 a 12 empenhos com ``is_emenda_parlamentar`` sorteado, com e sem processo válido."""
    quantidade = draw(st.integers(0, 12))
    linhas: list[dict[str, Any]] = []
    for cod_empenho in range(1, quantidade + 1):
        if draw(st.booleans()):
            cod16 = draw(codigos_16_digitos_st)
            bruto: str | None = draw(st.sampled_from([cod16, _formatar_sei(cod16)]))
        else:
            bruto = draw(st.sampled_from(_SEM_16_DIGITOS))
        linhas.append(
            _linha(
                cod_empenho=cod_empenho,
                cod_processo=bruto,
                is_emenda_parlamentar=draw(st.booleans()),
            )
        )
    return linhas


@settings(max_examples=100, deadline=None)
@given(linhas=linhas_com_emenda_st())
def test_property_18_emenda_preservada_no_catalogo(linhas: list[dict[str, Any]]) -> None:
    """**Property 18: Emenda preservada no catálogo**

    Para toda linha lida, ``LinhaEmpenho.is_emenda_parlamentar`` é igual ao valor da linha de
    origem, nas linhas de processos e também em ``linhas_sem_processo``.

    **Validates: Design, Correctness Properties, Property 18**
    """
    catalogo = construir_catalogo(linhas, carregado_em=CARREGADO_EM)

    # ``cod_empenho`` é único por linha e identifica a origem.
    esperado = {linha["cod_empenho"]: linha["is_emenda_parlamentar"] for linha in linhas}
    guardadas = [
        *(ln for ls in catalogo.linhas_por_processo.values() for ln in ls),
        *catalogo.linhas_sem_processo,
    ]

    assert len(guardadas) == len(linhas)
    assert {ln.cod_empenho: ln.is_emenda_parlamentar for ln in guardadas} == esperado
    assert all(isinstance(ln.is_emenda_parlamentar, bool) for ln in guardadas)
    assert {ln.cod_empenho: ln.is_emenda_parlamentar for ln in catalogo.linhas_sem_processo} == {
        linha["cod_empenho"]: linha["is_emenda_parlamentar"]
        for linha in linhas
        if normalizar_processo(linha["cod_processo"] or "") is None
    }


# --- Property 17: Objeto de contrato sem alteração --------------------------------------------

RENAVAM_COM_CPF_VALIDO = "00593729072"
"""Renavam do contrato real que passa na conta do CPF (falso positivo que a exceção preserva)."""

_PROTEGIDO = "[CPF protegido]"
_INDICE_CREDOR = LinhaEmpenho._fields.index("credor_exibicao")


@st.composite
def objetos_contrato_st(draw: st.DrawFn) -> str:
    """Objeto de contrato: texto livre, com Renavam, CPF formatado ou 11 dígitos de CPF válido."""
    cpf = draw(cpfs_st)
    escrito = draw(
        st.sampled_from([RENAVAM_COM_CPF_VALIDO, cpf, _formatar_cpf(cpf), "00593729072/2026"])
    )
    antes = draw(_letras_st)
    depois = draw(_letras_st)
    sep_antes = draw(_separadores_st) if antes else ""
    sep_depois = draw(_separadores_st) if depois else ""
    texto = f"{antes}{sep_antes}Renavam {escrito}{sep_depois}{depois}"
    return draw(st.sampled_from([texto, draw(st.text(max_size=40)), "Renavam 00593729072"]))


def _linha_contrato(nk_contrato: int, objeto: str | None) -> dict[str, Any]:
    """Linha de ``vw_contrato_atual`` (todas as colunas que ``mapear_contratos`` lê)."""
    return {
        "nk_contrato": nk_contrato,
        "numero_original_contrato": f"{nk_contrato}/2026",
        "ano_contrato": 2026,
        "desc_orgao": "Secretaria A",
        "objeto": objeto,
        "data_assinatura": date(2026, 1, 10),
        "data_inicio_vigencia": date(2026, 1, 11),
        "data_fim_vigencia": date(2027, 1, 10),
        "valor_principal": None,
        "valor_aditamentos": None,
        "valor_reajustes": None,
        "valor_anulacao": None,
    }


@settings(max_examples=100, deadline=None)
@given(
    objetos=st.lists(st.one_of(st.none(), objetos_contrato_st()), min_size=1, max_size=5),
    cpf=cpfs_st,
    dados=st.data(),
)
def test_property_17_objeto_de_contrato_sem_alteracao(
    objetos: list[str | None], cpf: str, dados: st.DataObject
) -> None:
    """**Property 17: Objeto de contrato sem alteração**

    ``ContratoProcesso.objeto`` é igual, byte a byte, ao texto da view (inclusive "Renavam
    00593729072"), enquanto ``credor_exibicao``, ``desc_projeto_atividade`` e
    ``historico_reserva`` da mesma resposta continuam sem CPF.

    **Validates: Design, Correctness Properties, Property 17**
    """
    secao = mapear_contratos([_linha_contrato(i, objeto) for i, objeto in enumerate(objetos, 1)])
    assert [c.objeto for c in secao.itens] == objetos
    assert all(
        (c.objeto or "").encode() == (original or "").encode()
        for c, original in zip(secao.itens, objetos, strict=True)
    )

    # Mesma resposta: o catálogo (credor, PA) e as reservas (histórico, PA) seguem mascarados.
    credor = dados.draw(textos_com_cpf_st(cpf))
    descricao_pa = dados.draw(textos_com_cpf_st(cpf))
    historico = dados.draw(textos_com_cpf_st(cpf))
    catalogo = construir_catalogo(
        [
            _linha(
                cod_empenho=1,
                credor_exibicao=credor,
                cnpj_credor="12345678000199",
                desc_projeto_atividade=descricao_pa,
            )
        ],
        carregado_em=CARREGADO_EM,
    )
    reservas = mapear_reservas(
        [
            {
                "ano_reserva": 2026,
                "cod_reserva_sof": 10,
                "data_efetivacao": date(2026, 3, 1),
                "desc_projeto_atividade": descricao_pa,
                "vl_reservado": None,
                "vl_cancelado_reserva": None,
                "vl_empenhado": None,
                "vl_saldo_reserva": None,
                "historico_reserva": historico,
            }
        ]
    )
    (linha,) = _todas_as_linhas(catalogo)
    (reserva,) = reservas.itens
    mascarados = [linha, reserva.model_dump(mode="json")]
    assert _sem_cpf(mascarados, [cpf])
    assert linha[_INDICE_CREDOR] is not None
    # CPF no fim do nome sai sem marcador ("Pessoa Fisica" se só sobra ele); no meio, vira marcador.
    assert linha[_INDICE_CREDOR] != credor
    assert reserva.historico_reserva is not None
    assert _PROTEGIDO in reserva.historico_reserva
    assert reserva.desc_projeto_atividade is not None
    assert _PROTEGIDO in reserva.desc_projeto_atividade


def test_property_17_renavam_fica_e_cpf_do_historico_some() -> None:
    """Exemplo fixo: o Renavam do contrato passa, o mesmo número no histórico é mascarado."""
    texto = f"Renavam {RENAVAM_COM_CPF_VALIDO}"
    (contrato,) = mapear_contratos([_linha_contrato(1, texto)]).itens
    assert contrato.objeto == texto

    (reserva,) = mapear_reservas(
        [
            {
                "ano_reserva": 2026,
                "cod_reserva_sof": 1,
                "data_efetivacao": None,
                "desc_projeto_atividade": texto,
                "vl_reservado": None,
                "vl_cancelado_reserva": None,
                "vl_empenhado": None,
                "vl_saldo_reserva": None,
                "historico_reserva": texto,
            }
        ]
    ).itens
    assert reserva.historico_reserva == f"Renavam {_PROTEGIDO}"
    assert reserva.desc_projeto_atividade == f"Renavam {_PROTEGIDO}"
