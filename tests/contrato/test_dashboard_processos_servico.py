"""``ServicoDashboardPadrao.obter_processo``: ano do empenho (Property 12) e helpers do serviço.

Os helpers (``linha_empenho``, ``RepositorioProcessosFalso``, ``RelogioFalso``, ``servico_com``)
são reaproveitados pelos testes de degradação por seção e pelos testes unitários do serviço.
O fake é um ``RepositorioProcessos`` em memória, com contador de chamadas por método.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from smdhc_etl.db.repositorios.dashboard import COLUNAS_CATALOGO_EMPENHO, RepositorioProcessos
from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.dashboard import (
    ConsultaDetalheProcesso,
    ConsultaProcessos,
    ErroCatalogoProcessosIndisponivel,
    ErroConsultaDashboard,
    ErroProcessoNaoEncontrado,
    ServicoDashboardPadrao,
)
from smdhc_etl.services.dashboard_processos import (
    MOTIVO_SECAO_INDISPONIVEL,
    RespostaProcessoSei,
    variantes_processo,
)

COD_PROCESSO = "6074202600047317"
TTL_S = 1800.0

# --- Helpers reutilizáveis ------------------------------------------------------------------


def linha_empenho(**sobrescritas: Any) -> dict[str, Any]:
    """Linha de ``vw_empenho_atual`` com as 25 colunas do catálogo."""
    base: dict[str, Any] = {
        "ano_empenho": 2026,
        "cod_empenho": 1,
        "data_emissao": date(2026, 3, 1),
        "num_reserva": None,
        "cod_processo": COD_PROCESSO,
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


def linhas_por_ano(anos: Sequence[int], *, por_ano: int = 1) -> list[dict[str, Any]]:
    """``por_ano`` empenhos do processo em cada ano, com ``cod_empenho`` únicos."""
    linhas: list[dict[str, Any]] = []
    for ano in anos:
        for i in range(por_ano):
            linhas.append(
                linha_empenho(
                    ano_empenho=ano,
                    cod_empenho=ano * 100 + i + 1,
                    data_emissao=date(ano, 1, 1 + i),
                )
            )
    return linhas


@dataclass
class RepositorioProcessosFalso:
    """``RepositorioProcessos`` em memória, com contador de chamadas por método.

    ``falhas`` mapeia o nome do método a uma exceção levantada quando ele é chamado (a chamada
    ainda é contada). As seções saem vazias por padrão.
    """

    empenhos: list[dict[str, Any]] = field(default_factory=list)
    reservas: list[dict[str, Any]] = field(default_factory=list)
    contratos: list[dict[str, Any]] = field(default_factory=list)
    liquidacoes: list[dict[str, Any]] = field(default_factory=list)
    compromissos: list[dict[str, Any]] = field(default_factory=list)
    falhas: dict[str, Exception] = field(default_factory=dict)
    chamadas: dict[str, int] = field(default_factory=dict)
    anos_pedidos: dict[str, list[int]] = field(default_factory=dict)
    codigos_pedidos: list[tuple[str, ...]] = field(default_factory=list)

    def _registrar(self, metodo: str, codigos: Sequence[str] | None = None) -> None:
        self.chamadas[metodo] = self.chamadas.get(metodo, 0) + 1
        if codigos is not None:
            self.codigos_pedidos.append(tuple(codigos))
        if metodo in self.falhas:
            raise self.falhas[metodo]

    @property
    def chamadas_externas(self) -> int:
        """Total de consultas às quatro seções sob demanda (tudo menos o catálogo)."""
        return sum(n for m, n in self.chamadas.items() if m != "empenhos_para_catalogo")

    def empenhos_para_catalogo(self) -> list[dict[str, Any]]:
        self._registrar("empenhos_para_catalogo")
        return list(self.empenhos)

    def reservas_do_processo(self, codigos: Sequence[str]) -> list[dict[str, Any]]:
        self._registrar("reservas_do_processo", codigos)
        return list(self.reservas)

    def contratos_do_processo(self, codigos: Sequence[str], *, limite: int) -> list[dict[str, Any]]:
        self._registrar("contratos_do_processo", codigos)
        return list(self.contratos)

    def liquidacoes_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        self._registrar("liquidacoes_do_processo", codigos)
        self.anos_pedidos.setdefault("liquidacoes_do_processo", []).append(ano_empenho)
        return list(self.liquidacoes)

    def compromissos_do_processo(
        self, codigos: Sequence[str], *, ano_empenho: int, limite: int
    ) -> list[dict[str, Any]]:
        self._registrar("compromissos_do_processo", codigos)
        self.anos_pedidos.setdefault("compromissos_do_processo", []).append(ano_empenho)
        return list(self.compromissos)


class RelogioFalso:
    """Relógio monotônico injetável: só avança quando o teste manda."""

    def __init__(self, inicio: float = 1000.0) -> None:
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


def _como_repositorio(repositorio: RepositorioProcessosFalso) -> RepositorioProcessos:
    return repositorio


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que o detalhe de processo não usa; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"obter_processo não deveria chamar RepositorioDashboard.{nome}")


@contextmanager
def servico_com(
    repositorio: RepositorioProcessosFalso, *, relogio: RelogioFalso | None = None
) -> Iterator[ServicoDashboardPadrao]:
    """Serviço sobre o fake; ao sair, encerra o executor de threads do detalhe."""
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        _como_repositorio(repositorio),
        ttl_cache_s=TTL_S,
        relogio=relogio or RelogioFalso(),
    )
    try:
        yield servico
    finally:
        servico._executor.shutdown(wait=True)


def detalhe(
    servico: ServicoDashboardPadrao,
    *,
    ano_empenho: int | None = None,
    cod_processo: str = COD_PROCESSO,
    **extras: Any,
) -> RespostaProcessoSei:
    return servico.obter_processo(
        ConsultaDetalheProcesso(cod_processo=cod_processo, ano_empenho=ano_empenho, **extras)
    )


# --- Property 12: ano válido ----------------------------------------------------------------


def test_sem_ano_usa_o_maior_ano_do_processo() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2024, 2026, 2025]))
    with servico_com(repo) as servico:
        resp = detalhe(servico)

    assert resp.ano_selecionado == 2026
    assert [a.ano_empenho for a in resp.processo.anos_empenho] == [2026, 2025, 2024]
    assert repo.anos_pedidos["liquidacoes_do_processo"] == [2026]
    assert repo.anos_pedidos["compromissos_do_processo"] == [2026]


def test_ano_valido_filtra_empenhos_e_secoes_mas_nao_o_resumo() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2024, 2025, 2026], por_ano=2))
    with servico_com(repo) as servico:
        padrao = detalhe(servico)
        antigo = detalhe(servico, ano_empenho=2024)

    assert antigo.ano_selecionado == 2024
    assert antigo.empenhos.ano_empenho == 2024
    assert antigo.empenhos.total == 2
    assert {e.ano_empenho for e in antigo.empenhos.itens} == {2024}
    assert repo.anos_pedidos["liquidacoes_do_processo"] == [2026, 2024]
    assert repo.anos_pedidos["compromissos_do_processo"] == [2026, 2024]
    # O resumo cobre o processo inteiro, qualquer que seja o ano.
    assert antigo.resumo == padrao.resumo
    assert antigo.processo == padrao.processo
    # Os dois detalhes saem do mesmo snapshot: uma única carga do catálogo.
    assert repo.chamadas["empenhos_para_catalogo"] == 1


def test_ano_fora_dos_anos_do_processo_responde_422_com_os_anos_validos() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2024, 2026]))
    with servico_com(repo) as servico, pytest.raises(ErroConsultaDashboard) as excecao:
        detalhe(servico, ano_empenho=2025)

    (erro,) = excecao.value.erros
    assert erro["loc"] == ["query", "ano_empenho"]
    assert "2025" in erro["msg"]
    assert "2026, 2024" in erro["msg"]
    assert COD_PROCESSO in excecao.value.detalhe
    # Ano inválido não paga as consultas sob demanda.
    assert repo.chamadas_externas == 0


def test_ano_de_outro_processo_nao_vale_para_este() -> None:
    repo = RepositorioProcessosFalso(
        empenhos=[
            *linhas_por_ano([2026]),
            linha_empenho(cod_processo="1111222233334444", ano_empenho=2021, cod_empenho=9),
        ]
    )
    with servico_com(repo) as servico:
        with pytest.raises(ErroConsultaDashboard):
            detalhe(servico, ano_empenho=2021)
        assert (
            detalhe(servico, cod_processo="1111222233334444", ano_empenho=2021).ano_selecionado
            == 2021
        )


def test_processo_ausente_tem_precedencia_sobre_o_ano() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026]))
    with servico_com(repo) as servico, pytest.raises(ErroProcessoNaoEncontrado):
        detalhe(servico, cod_processo="9999999999999999", ano_empenho=2000)
    assert repo.chamadas_externas == 0


def test_consultas_sob_demanda_recebem_as_duas_formas_do_numero() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026]))
    with servico_com(repo) as servico:
        detalhe(servico)

    assert set(repo.codigos_pedidos) == {variantes_processo(COD_PROCESSO)}
    assert len(repo.codigos_pedidos) == 4


_ANOS = st.sets(st.integers(min_value=2015, max_value=2030), min_size=1, max_size=6)


@settings(
    max_examples=60,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    anos=_ANOS,
    por_ano=st.integers(min_value=1, max_value=3),
    pedido=st.one_of(st.none(), st.integers(min_value=2000, max_value=2100)),
)
def test_property_12_ano_valido(anos: set[int], por_ano: int, pedido: int | None) -> None:
    """**Validates: Design, Correctness Properties, Property 12**

    ``ano_empenho`` fora de ``anos_empenho`` responde 422 (com os anos válidos); sem o parâmetro,
    ``ano_selecionado = max(anos_empenho)``; com ano válido, a resposta é do ano pedido.
    """
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano(sorted(anos), por_ano=por_ano))
    with servico_com(repo) as servico:
        if pedido is not None and pedido not in anos:
            with pytest.raises(ErroConsultaDashboard) as excecao:
                detalhe(servico, ano_empenho=pedido)
            (erro,) = excecao.value.erros
            assert erro["loc"] == ["query", "ano_empenho"]
            for ano in anos:
                assert str(ano) in erro["msg"]
            assert repo.chamadas_externas == 0
            return

        resp = detalhe(servico, ano_empenho=pedido)

    esperado = max(anos) if pedido is None else pedido
    assert resp.ano_selecionado == esperado
    assert [a.ano_empenho for a in resp.processo.anos_empenho] == sorted(anos, reverse=True)
    assert resp.ano_selecionado in {a.ano_empenho for a in resp.processo.anos_empenho}
    assert resp.empenhos.ano_empenho == esperado
    assert resp.empenhos.total == por_ano
    assert {e.ano_empenho for e in resp.empenhos.itens} == {esperado}
    assert repo.anos_pedidos["liquidacoes_do_processo"] == [esperado]
    assert repo.anos_pedidos["compromissos_do_processo"] == [esperado]
    # O resumo é do processo inteiro: soma de todos os anos, não só do selecionado.
    assert resp.resumo.total_empenhado == f"{Decimal('100.00') * por_ano * len(anos):.2f}"


# --- Property 14: degradação por seção ------------------------------------------------------

SEGREDO = "SEGREDO_DA_EXCECAO select * from api_smdhc.vw_liquidacao where senha='hunter2'"

METODOS_SECAO = (
    "reservas_do_processo",
    "contratos_do_processo",
    "liquidacoes_do_processo",
    "compromissos_do_processo",
)
SECAO_DO_METODO = {
    "reservas_do_processo": "reservas",
    "contratos_do_processo": "contratos",
    "liquidacoes_do_processo": "liquidacoes",
    "compromissos_do_processo": "compromissos_a_pagar",
}
# Campos do resumo que dependem do contrato; os demais saem do snapshot e nunca mudam.
CAMPOS_DO_CONTRATO = ("valor_contrato", "pressao", "percentual_empenhado_contrato")


def _reserva() -> dict[str, Any]:
    return {
        "ano_reserva": 2026,
        "cod_reserva_sof": 77,
        "data_efetivacao": date(2026, 2, 1),
        "desc_projeto_atividade": "Atividade",
        "vl_reservado": Decimal("100.00"),
        "vl_cancelado_reserva": Decimal("0.00"),
        "vl_empenhado": Decimal("90.00"),
        "vl_saldo_reserva": Decimal("10.00"),
        "historico_reserva": "Reserva de teste",
    }


def _contrato() -> dict[str, Any]:
    return {
        "nk_contrato": "C-1",
        "numero_original_contrato": "001/2026",
        "ano_contrato": 2026,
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
        "soma_valor": Decimal("500.00"),
        "qtd_suspeitos": 0,
    }


def _liquidacao() -> dict[str, Any]:
    return {
        "ano_empenho": 2026,
        "cod_empenho": 2601,
        "cod_liquidacao": 5,
        "data_movimento": date(2026, 3, 5),
        "data_pagamento": None,
        "val_transacao": Decimal("30.00"),
        "val_estorno_movimento": None,
        "vl_liquido": None,
        "credor_exibicao": "Instituto Ação",
        "cnpj_credor": "12345678000199",
        "cod_origem_dado": "SOF_API",
        "total": 1,
    }


def _compromisso() -> dict[str, Any]:
    return {
        "ano_empenho": 2026,
        "cod_empenho": 2601,
        "numero_documento": "NF-9",
        "numero_sei": "123456",
        "tipo_documento": "NF",
        "data_emissao": date(2026, 3, 6),
        "data_vencimento": date(2026, 4, 6),
        "val_documento": Decimal("40.00"),
        "val_cancelado": Decimal("0.00"),
        "val_pago": Decimal("0.00"),
        "val_em_aberto": Decimal("40.00"),
        "credor_exibicao": "Instituto Ação",
        "cnpj_credor": "12345678000199",
        "total": 1,
        "soma_val_em_aberto": Decimal("40.00"),
    }


def repositorio_com_secoes(**falhas: Exception) -> RepositorioProcessosFalso:
    """Processo com 2 anos e uma linha em cada seção; ``falhas`` mapeia método -> exceção."""
    return RepositorioProcessosFalso(
        empenhos=linhas_por_ano([2025, 2026]),
        reservas=[_reserva()],
        contratos=[_contrato()],
        liquidacoes=[_liquidacao()],
        compromissos=[_compromisso()],
        falhas=dict(falhas),
    )


def _secoes(resp: RespostaProcessoSei) -> dict[str, dict[str, Any]]:
    dados = resp.model_dump(mode="json")
    return {nome: dados[nome] for nome in SECAO_DO_METODO.values()}


def _verificar_degradacao(
    resp: RespostaProcessoSei, base: RespostaProcessoSei, falhando: set[str]
) -> None:
    """Seções que falharam saem indisponíveis (texto fixo); as demais e o resumo, como na base."""
    secoes, secoes_base = _secoes(resp), _secoes(base)
    for metodo, nome in SECAO_DO_METODO.items():
        if metodo in falhando:
            secao = secoes[nome]
            assert secao["disponivel"] is False
            assert secao["motivo_indisponivel"] == MOTIVO_SECAO_INDISPONIVEL
            assert secao["itens"] == []
            assert secao["total"] == 0
            assert secao["truncado"] is False
        else:
            assert secoes[nome] == secoes_base[nome]
            assert secoes[nome]["disponivel"] is True
            assert secoes[nome]["motivo_indisponivel"] is None
            assert len(secoes[nome]["itens"]) == 1

    resumo = resp.resumo.model_dump(mode="json")
    resumo_base = base.resumo.model_dump(mode="json")
    sem_contrato = "contratos_do_processo" in falhando
    for campo, valor in resumo_base.items():
        if campo in CAMPOS_DO_CONTRATO and sem_contrato:
            assert resumo[campo] is None, campo
        else:
            assert resumo[campo] == valor, campo

    # O que vem do snapshot não depende das consultas sob demanda.
    assert resp.processo == base.processo
    assert resp.empenhos == base.empenhos
    assert resp.ano_selecionado == base.ano_selecionado
    # Nenhuma mensagem de exceção chega ao cliente, em campo nenhum.
    corpo = resp.model_dump_json()
    assert "SEGREDO_DA_EXCECAO" not in corpo
    assert "hunter2" not in corpo
    assert "vw_liquidacao" not in corpo


def _resposta_saudavel() -> RespostaProcessoSei:
    with servico_com(repositorio_com_secoes()) as servico:
        return detalhe(servico)


def test_base_saudavel_tem_as_quatro_secoes_e_o_valor_do_contrato() -> None:
    resp = _resposta_saudavel()

    assert all(s["disponivel"] for s in _secoes(resp).values())
    assert resp.resumo.valor_contrato == "500.00"
    assert resp.resumo.pressao is not None


@pytest.mark.parametrize("metodo", METODOS_SECAO)
def test_falha_em_uma_secao_deixa_as_outras_e_o_resumo_corretos(metodo: str) -> None:
    base = _resposta_saudavel()
    repo = repositorio_com_secoes(**{metodo: RuntimeError(SEGREDO)})
    with servico_com(repo) as servico:
        resp = detalhe(servico)

    _verificar_degradacao(resp, base, {metodo})
    # As quatro consultas rodam: a falha de uma não cancela as outras.
    assert repo.chamadas_externas == 4


@pytest.mark.parametrize("metodo", METODOS_SECAO)
def test_resposta_incompleta_nao_entra_no_lru(metodo: str) -> None:
    repo = repositorio_com_secoes(**{metodo: RuntimeError(SEGREDO)})
    with servico_com(repo) as servico:
        primeira = detalhe(servico)
        segunda = detalhe(servico)

        # Sem cache: a segunda chamada repete as quatro consultas, inclusive a que falhou.
        assert repo.chamadas_externas == 8
        assert repo.chamadas[metodo] == 2
        assert primeira.model_dump(mode="json") == segunda.model_dump(mode="json")

        # A fonte se recupera: a chamada seguinte traz a seção de volta, e só então é guardada.
        del repo.falhas[metodo]
        recuperada = detalhe(servico)
        assert all(s["disponivel"] for s in _secoes(recuperada).values())
        assert repo.chamadas_externas == 12

        detalhe(servico)
        assert repo.chamadas_externas == 12


def test_resposta_completa_entra_no_lru_e_a_incompleta_de_outro_ano_nao_a_contamina() -> None:
    repo = repositorio_com_secoes()
    with servico_com(repo) as servico:
        detalhe(servico, ano_empenho=2026)
        detalhe(servico, ano_empenho=2026)
        assert repo.chamadas_externas == 4

        # Ano diferente = chave diferente: falha só ali, e a de 2026 segue servida do cache.
        repo.falhas["liquidacoes_do_processo"] = RuntimeError(SEGREDO)
        parcial = detalhe(servico, ano_empenho=2025)
        assert parcial.liquidacoes.disponivel is False
        assert detalhe(servico, ano_empenho=2026).liquidacoes.disponivel is True
        assert repo.chamadas_externas == 8


def test_falha_em_todas_as_secoes_ainda_devolve_o_resumo_do_snapshot() -> None:
    base = _resposta_saudavel()
    repo = repositorio_com_secoes(**{m: RuntimeError(SEGREDO) for m in METODOS_SECAO})
    with servico_com(repo) as servico:
        resp = detalhe(servico)

    _verificar_degradacao(resp, base, set(METODOS_SECAO))
    assert repo.chamadas_externas == 4


def test_motivo_da_secao_e_texto_fixo_sem_a_mensagem_da_excecao() -> None:
    assert SEGREDO not in MOTIVO_SECAO_INDISPONIVEL
    repo = repositorio_com_secoes(liquidacoes_do_processo=ValueError(SEGREDO))
    with servico_com(repo) as servico:
        resp = detalhe(servico)

    assert resp.liquidacoes.motivo_indisponivel == MOTIVO_SECAO_INDISPONIVEL
    assert resp.liquidacoes.motivo_indisponivel is not None
    assert "SEGREDO" not in resp.liquidacoes.motivo_indisponivel


@settings(max_examples=40, deadline=None)
@given(
    falhando=st.sets(st.sampled_from(METODOS_SECAO), min_size=1),
    tipo=st.sampled_from([RuntimeError, ValueError, TimeoutError, OSError]),
    chamadas_extras=st.integers(min_value=1, max_value=3),
)
def test_property_14_degradacao_por_secao(
    falhando: set[str], tipo: type[Exception], chamadas_extras: int
) -> None:
    """**Validates: Design, Correctness Properties, Property 14**

    Se a consulta de qualquer subconjunto de seções falha, as demais seções e o resumo seguem
    corretos, as falhas saem com ``disponivel = false`` e texto fixo, e a resposta incompleta não
    vai para o cache LRU (cada chamada repete as quatro consultas).
    """
    base = _resposta_saudavel()
    repo = repositorio_com_secoes(**{m: tipo(SEGREDO) for m in falhando})
    with servico_com(repo) as servico:
        for n in range(1, chamadas_extras + 1):
            resp = detalhe(servico)
            _verificar_degradacao(resp, base, falhando)
            assert repo.chamadas_externas == 4 * n
        for metodo in falhando:
            assert repo.chamadas[metodo] == chamadas_extras


# --- Testes unitários do serviço: catálogo, paginação, 404, LRU e configuração ---------------

DEPOIS_DO_TTL_S = TTL_S + 1


def busca(q: str | None, *, limite: int = 8) -> ConsultaProcessos:
    return ConsultaProcessos(q=q, limite=limite)


@contextmanager
def servico_sem_repositorio_de_processos() -> Iterator[ServicoDashboardPadrao]:
    servico = ServicoDashboardPadrao(_RepositorioDashboardVazio(), ttl_cache_s=TTL_S)
    try:
        yield servico
    finally:
        servico._executor.shutdown(wait=True)


def test_carga_inicial_falha_gera_503_sem_vazar_a_excecao_e_a_chamada_seguinte_tenta_de_novo() -> (
    None
):
    repo = RepositorioProcessosFalso(
        empenhos=linhas_por_ano([2026]), falhas={"empenhos_para_catalogo": RuntimeError(SEGREDO)}
    )
    with servico_com(repo) as servico:
        with pytest.raises(ErroCatalogoProcessosIndisponivel) as excecao:
            servico.buscar_processos(busca("instituto"))
        assert SEGREDO not in str(excecao.value)
        assert "hunter2" not in str(excecao.value)
        assert repo.chamadas["empenhos_para_catalogo"] == 1

        # O detalhe também depende do catálogo e tenta de novo (a falha não foi guardada).
        with pytest.raises(ErroCatalogoProcessosIndisponivel):
            detalhe(servico)
        assert repo.chamadas["empenhos_para_catalogo"] == 2
        assert repo.chamadas_externas == 0

        del repo.falhas["empenhos_para_catalogo"]
        resp = servico.buscar_processos(busca("instituto"))
        assert resp.total == 1
        assert repo.chamadas["empenhos_para_catalogo"] == 3

        servico.buscar_processos(busca("instituto"))
        assert repo.chamadas["empenhos_para_catalogo"] == 3


def test_recarga_que_falha_depois_do_ttl_mantem_o_snapshot_anterior() -> None:
    relogio = RelogioFalso()
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026]))
    with servico_com(repo, relogio=relogio) as servico:
        antes = servico.buscar_processos(busca("instituto"))
        assert antes.catalogo.total_processos == 1

        relogio.avancar(DEPOIS_DO_TTL_S)
        repo.falhas["empenhos_para_catalogo"] = RuntimeError(SEGREDO)
        durante = servico.buscar_processos(busca("instituto"))
        assert repo.chamadas["empenhos_para_catalogo"] == 2
        assert durante.catalogo.carregado_em == antes.catalogo.carregado_em
        assert durante.itens == antes.itens

        # O detalhe também segue servido pelo snapshot antigo (e a recarga é tentada de novo).
        assert detalhe(servico).ano_selecionado == 2026
        assert repo.chamadas["empenhos_para_catalogo"] == 3

        # A fonte volta: a chamada seguinte recarrega e troca o snapshot.
        del repo.falhas["empenhos_para_catalogo"]
        repo.empenhos = [
            *linhas_por_ano([2026]),
            linha_empenho(cod_processo="1111222233334444", cod_empenho=9),
        ]
        depois = servico.buscar_processos(busca("instituto"))
        assert depois.catalogo.total_processos == 2
        assert repo.chamadas["empenhos_para_catalogo"] == 4


def test_paginacao_dos_empenhos_respeita_limite_e_deslocamento() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026, 2025], por_ano=5))
    with servico_com(repo) as servico:
        primeira = detalhe(servico, limite_empenhos=2)
        segunda = detalhe(servico, limite_empenhos=2, deslocamento_empenhos=2)
        ultima = detalhe(servico, limite_empenhos=2, deslocamento_empenhos=4)
        alem = detalhe(servico, limite_empenhos=2, deslocamento_empenhos=10)

    # Mais recente primeiro: emissão e depois código, decrescentes.
    assert [e.cod_empenho for e in primeira.empenhos.itens] == [202605, 202604]
    assert [e.cod_empenho for e in segunda.empenhos.itens] == [202603, 202602]
    assert [e.cod_empenho for e in ultima.empenhos.itens] == [202601]
    assert alem.empenhos.itens == []
    for pagina, deslocamento in ((primeira, 0), (segunda, 2), (ultima, 4), (alem, 10)):
        assert pagina.empenhos.total == 5
        assert pagina.empenhos.limite == 2
        assert pagina.empenhos.deslocamento == deslocamento
        assert pagina.empenhos.ano_empenho == 2026
    # Paginar não muda o resumo, que cobre o processo inteiro (10 empenhos).
    assert primeira.resumo == segunda.resumo == ultima.resumo
    assert primeira.resumo.total_empenhado == "1000.00"


@pytest.mark.parametrize("cod_processo", ["9999999999999999", "000000000000"])
def test_processo_fora_do_catalogo_responde_404_sem_consultar_secoes(cod_processo: str) -> None:
    repo = RepositorioProcessosFalso(
        empenhos=[
            *linhas_por_ano([2026]),
            linha_empenho(cod_processo="000000000000", cod_empenho=7),
        ]
    )
    with servico_com(repo) as servico, pytest.raises(ErroProcessoNaoEncontrado) as excecao:
        servico.obter_processo(
            ConsultaDetalheProcesso.model_construct(
                cod_processo=cod_processo,
                ano_empenho=None,
                limite_empenhos=200,
                deslocamento_empenhos=0,
            )
        )

    assert cod_processo in str(excecao.value)
    assert excecao.value.cod_processo == cod_processo
    assert repo.chamadas_externas == 0


def test_segunda_abertura_do_mesmo_processo_e_ano_vem_do_lru() -> None:
    repo = repositorio_com_secoes()
    with servico_com(repo) as servico:
        primeira = detalhe(servico, ano_empenho=2026)
        assert repo.chamadas_externas == 4
        segunda = detalhe(servico, ano_empenho=2026)
        assert repo.chamadas_externas == 4
        # Outra página do mesmo processo e ano também aproveita o LRU.
        detalhe(servico, ano_empenho=2026, limite_empenhos=1, deslocamento_empenhos=0)
        assert repo.chamadas_externas == 4
        # Outro ano é outra chave.
        detalhe(servico, ano_empenho=2025)
        assert repo.chamadas_externas == 8

    assert segunda.model_dump(mode="json") == primeira.model_dump(mode="json")
    assert repo.chamadas["empenhos_para_catalogo"] == 1


def test_entrada_do_lru_vence_depois_do_ttl() -> None:
    relogio = RelogioFalso()
    repo = repositorio_com_secoes()
    with servico_com(repo, relogio=relogio) as servico:
        detalhe(servico)
        relogio.avancar(DEPOIS_DO_TTL_S)
        detalhe(servico)

    assert repo.chamadas_externas == 8
    assert repo.chamadas["empenhos_para_catalogo"] == 2


def test_sem_repositorio_de_processos_a_busca_levanta_erro_de_configuracao() -> None:
    with (
        servico_sem_repositorio_de_processos() as servico,
        pytest.raises(ErroConfiguracao) as excecao,
    ):
        servico.buscar_processos(busca("instituto"))

    assert "SMDHC_DB_LEITURA" in str(excecao.value)


def test_sem_repositorio_de_processos_o_detalhe_levanta_erro_de_configuracao() -> None:
    with (
        servico_sem_repositorio_de_processos() as servico,
        pytest.raises(ErroConfiguracao) as excecao,
    ):
        detalhe(servico)

    assert "SMDHC_DB_LEITURA" in str(excecao.value)


def test_sem_repositorio_de_processos_consulta_curta_tambem_e_erro_de_configuracao() -> None:
    # A configuração é conferida antes da validação de ``q``: o 503 vale mais que o 422.
    with servico_sem_repositorio_de_processos() as servico, pytest.raises(ErroConfiguracao):
        servico.buscar_processos(busca("ab"))


@pytest.mark.parametrize("q", ["ab", "  a  ", "12", "1.2", "- /"])
def test_consulta_curta_responde_422_sem_disparar_a_carga(q: str) -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026]))
    with servico_com(repo) as servico, pytest.raises(ErroConsultaDashboard) as excecao:
        servico.buscar_processos(busca(q))

    assert excecao.value.erros
    assert excecao.value.erros[0]["loc"] == ["query", "q"]
    assert repo.chamadas == {}


def test_catalogo_e_carregado_uma_so_vez_em_buscas_repetidas() -> None:
    repo = RepositorioProcessosFalso(empenhos=linhas_por_ano([2026, 2025]))
    with servico_com(repo) as servico:
        respostas = [
            servico.buscar_processos(busca(q))
            for q in ("instituto", COD_PROCESSO, "6074", None, "instituto")
        ]

    assert repo.chamadas == {"empenhos_para_catalogo": 1}
    assert len({r.catalogo.carregado_em for r in respostas}) == 1
    assert all(r.total == 1 for r in respostas)
