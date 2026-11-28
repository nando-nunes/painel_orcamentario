"""Serviço de fornecedores (``ServicoDashboardPadrao``), sem banco e sem ``sleep`` para o TTL.

Os repositórios são os falsos de ``tests/apoio/dashboard_fornecedores.py`` e a data de referência
dos contratos é fixa (``relogio_data``). Cobre o que o serviço acrescenta às funções puras:

- uma única carga de ``vw_empenho_atual`` para as três rotas (``/processos``, ``/fornecedores`` e
  ``/fornecedores/{cnpj}``), em qualquer ordem de chamada e sob chamadas concorrentes
  (``threading.Barrier``, no padrão de ``test_cache_ttl.py``);
- erros do serviço: falha da carga, CNPJ ausente, ``q`` curta e falta de repositório;
- degradação da seção de contratos, com texto fixo e o resto da resposta intacto.
"""

from __future__ import annotations

import itertools
import logging
import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Final

import pytest
from apoio.dashboard_fornecedores import (
    CNPJ_PADRAO,
    COD_PROCESSO,
    ESPERA_S,
    RepositorioFornecedoresFalso,
    RepositorioProcessosFalso,
    como_repositorio_fornecedores,
    como_repositorio_processos,
    linha_empenho,
)

from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.dashboard import (
    ConsultaDetalheFornecedor,
    ConsultaFornecedores,
    ConsultaProcessos,
    ErroCatalogoProcessosIndisponivel,
    ErroConsultaDashboard,
    ErroFornecedorNaoEncontrado,
    ServicoDashboardPadrao,
)
from smdhc_etl.services.dashboard_fornecedores import (
    LIMITE_CONTRATOS_FORNECEDOR,
    MOTIVO_SECAO_INDISPONIVEL,
    RespostaDetalheFornecedor,
    RespostaListaFornecedores,
)
from smdhc_etl.services.dashboard_processos import CatalogoInfo

DATA_REFERENCIA: Final = date(2026, 11, 25)
TTL_S: Final = 1800.0
DEPOIS_DO_TTL_S: Final = TTL_S + 1.0
CNPJ_AUSENTE: Final = "00000000000191"
SEGREDO: Final = "SELECT cnpj FROM api_smdhc.vw_contrato_atual WHERE senha = 'hunter2'"
"""Mensagem de exceção com SQL e credencial: não pode aparecer em resposta, erro nem log."""

LOGGER_DO_SERVICO: Final = "smdhc_etl.services.dashboard"
JANELA_S: Final = 0.05
"""Tempo dado às demais threads para chegarem à trava durante a carga."""
THREADS_POR_ROTA: Final = 4


# --- Apoio: relógio, serviço e rotas ----------------------------------------------------------


class RelogioFalso:
    """Relógio monotônico injetável: só avança quando o teste manda."""

    def __init__(self, inicio: float = 1000.0) -> None:
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


class ErroDeBanco(Exception):
    """Falha simulada do driver do banco; o log deve registrar só o nome desta classe."""


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que as rotas de fornecedores não usam; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"fornecedores não deveria chamar RepositorioDashboard.{nome}")


@contextmanager
def servico_com(
    processos: RepositorioProcessosFalso | None,
    fornecedores: RepositorioFornecedoresFalso | None,
    *,
    relogio: RelogioFalso | None = None,
) -> Iterator[ServicoDashboardPadrao]:
    """Serviço sobre os falsos (``None`` deixa o repositório sem configuração).

    A data de referência dos contratos é ``DATA_REFERENCIA``. Ao sair, encerra o executor de
    threads do detalhe de processos.
    """
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        None if processos is None else como_repositorio_processos(processos),
        None if fornecedores is None else como_repositorio_fornecedores(fornecedores),
        ttl_cache_s=TTL_S,
        relogio=relogio or RelogioFalso(),
        relogio_data=lambda: DATA_REFERENCIA,
    )
    try:
        yield servico
    finally:
        servico._executor.shutdown(wait=True)


def _linhas() -> list[dict[str, Any]]:
    """Dois empenhos do mesmo credor e do mesmo processo, em 2026 e em 2025."""
    return [
        linha_empenho(cod_empenho=1),
        linha_empenho(cod_empenho=2, ano_empenho=2025, data_emissao=date(2025, 5, 2)),
    ]


def _lista(servico: ServicoDashboardPadrao, **filtros: Any) -> RespostaListaFornecedores:
    return servico.listar_fornecedores(ConsultaFornecedores(**filtros))


def _detalhe(
    servico: ServicoDashboardPadrao, cnpj: str = CNPJ_PADRAO, **filtros: Any
) -> RespostaDetalheFornecedor:
    return servico.obter_fornecedor(ConsultaDetalheFornecedor(cnpj=cnpj, **filtros))


def _catalogo_de_processos(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return servico.buscar_processos(ConsultaProcessos(q="instituto")).catalogo


def _catalogo_da_lista(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return _lista(servico).catalogo


def _catalogo_do_detalhe(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return _detalhe(servico).catalogo


ROTAS: Final[dict[str, Callable[[ServicoDashboardPadrao], CatalogoInfo]]] = {
    "processos": _catalogo_de_processos,
    "lista": _catalogo_da_lista,
    "detalhe": _catalogo_do_detalhe,
}
"""As três rotas que leem o catálogo; cada uma devolve o ``catalogo`` da própria resposta."""

TODAS_AS_CHAMADAS: Final = tuple(nome for nome in ROTAS for _ in range(THREADS_POR_ROTA))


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


# --- Carga única do cache (requisitos 2.2, 2.3 e 12.14) ---------------------------------------


@pytest.mark.parametrize("ordem", list(itertools.permutations(ROTAS)), ids="-".join)
def test_as_tres_rotas_compartilham_uma_carga_em_qualquer_ordem_de_chamada(
    ordem: tuple[str, ...],
) -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso()) as servico:
        catalogos = [ROTAS[nome](servico) for nome in ordem]

    assert processos.chamadas == {"empenhos_para_catalogo": 1}
    assert len(catalogos) == len(ROTAS)
    # Mesmo snapshot nas três: contagens, ``carregado_em`` e ``ttl_s``.
    assert all(catalogo == catalogos[0] for catalogo in catalogos)
    assert catalogos[0].total_empenhos == 2


def test_depois_do_ttl_as_tres_rotas_dividem_a_mesma_recarga() -> None:
    relogio = RelogioFalso()
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso(), relogio=relogio) as servico:
        _catalogo_da_lista(servico)
        assert processos.chamadas_catalogo == 1

        relogio.avancar(DEPOIS_DO_TTL_S)
        catalogos = [ROTAS[nome](servico) for nome in ("detalhe", "processos", "lista")]

    assert processos.chamadas_catalogo == 2
    assert all(catalogo == catalogos[0] for catalogo in catalogos)


def _disparar_com_cache_frio(
    primeira: str, restantes: Sequence[str]
) -> tuple[RepositorioProcessosFalso, list[CatalogoInfo]]:
    """Cache frio: ``primeira`` começa a carga e, com ela em andamento, ``restantes`` chegam juntas.

    A carga fica parada na barreira de duas partes do falso (``barreira``) até o teste chegar a
    ela. Se não houvesse trava, cada thread das ``restantes`` chamaria ``empenhos_para_catalogo``
    durante a janela de espera.
    """
    liberar_carga = threading.Barrier(2)
    processos = RepositorioProcessosFalso(empenhos=_linhas(), barreira=liberar_carga)
    largada = threading.Barrier(len(restantes))

    with (
        servico_com(processos, RepositorioFornecedoresFalso()) as servico,
        ThreadPoolExecutor(max_workers=1 + len(restantes)) as pool,
    ):

        def chamar_na_largada(nome: str) -> CatalogoInfo:
            largada.wait(ESPERA_S)
            return ROTAS[nome](servico)

        futuros = [pool.submit(ROTAS[primeira], servico)]
        liberada = False
        try:
            assert processos.entrou.wait(ESPERA_S), "a carga do catálogo não começou"
            futuros += [pool.submit(chamar_na_largada, nome) for nome in restantes]
            threading.Event().wait(JANELA_S)
            liberar_carga.wait(ESPERA_S)
            liberada = True
        finally:
            if not liberada:  # o teste falhou antes: solta a carga para o pool não ficar preso
                liberar_carga.abort()
        catalogos = [futuro.result(timeout=ESPERA_S) for futuro in futuros]
    return processos, catalogos


@pytest.mark.parametrize(
    ("primeira", "restantes"),
    [
        pytest.param("processos", TODAS_AS_CHAMADAS, id="processos_carrega_e_as_tres_esperam"),
        pytest.param("lista", TODAS_AS_CHAMADAS, id="lista_carrega_e_as_tres_esperam"),
        pytest.param("detalhe", TODAS_AS_CHAMADAS, id="detalhe_carrega_e_as_tres_esperam"),
        pytest.param(
            "lista", ("detalhe",) * THREADS_POR_ROTA, id="so_fornecedores_lista_e_depois_detalhe"
        ),
        pytest.param(
            "detalhe", ("lista",) * THREADS_POR_ROTA, id="so_fornecedores_detalhe_e_depois_lista"
        ),
    ],
)
def test_chamadas_concorrentes_com_cache_frio_fazem_uma_unica_carga(
    primeira: str, restantes: tuple[str, ...]
) -> None:
    processos, catalogos = _disparar_com_cache_frio(primeira, restantes)

    assert processos.chamadas_catalogo == 1
    assert len(catalogos) == 1 + len(restantes)
    assert all(catalogo == catalogos[0] for catalogo in catalogos)


# --- Falha da carga (requisitos 2.7 e 12.6) ---------------------------------------------------


@pytest.mark.parametrize("rota", ["lista", "detalhe"])
def test_falha_da_carga_responde_catalogo_indisponivel_sem_a_mensagem_da_excecao(
    rota: str, caplog: pytest.LogCaptureFixture
) -> None:
    processos = RepositorioProcessosFalso(
        empenhos=_linhas(), falhas={"empenhos_para_catalogo": RuntimeError(SEGREDO)}
    )
    fornecedores = RepositorioFornecedoresFalso()
    with (
        caplog.at_level(logging.DEBUG),
        servico_com(processos, fornecedores) as servico,
    ):
        with pytest.raises(ErroCatalogoProcessosIndisponivel) as primeira:
            ROTAS[rota](servico)
        assert processos.chamadas_catalogo == 1

        # Outra causa, a mesma mensagem fixa; a falha não é guardada, então cada chamada tenta.
        processos.falhas["empenhos_para_catalogo"] = ValueError("outra causa: password=abc")
        with pytest.raises(ErroCatalogoProcessosIndisponivel) as segunda:
            ROTAS[rota](servico)
        assert processos.chamadas_catalogo == 2

        # A fonte volta: a chamada seguinte carrega e as três rotas passam a dividir o snapshot.
        del processos.falhas["empenhos_para_catalogo"]
        da_volta = (rota, "processos", "lista", "detalhe")
        catalogos = [ROTAS[nome](servico) for nome in da_volta]

    assert str(primeira.value) == str(segunda.value)
    for texto in (str(primeira.value), caplog.text):
        assert SEGREDO not in texto
        assert "hunter2" not in texto
        assert "password=abc" not in texto
    assert processos.chamadas_catalogo == 3
    assert all(catalogo == catalogos[0] for catalogo in catalogos)
    # Sem catálogo não há CNPJ a procurar: contratos só são consultados depois da carga feita.
    assert fornecedores.chamadas == da_volta.count("detalhe")


# --- CNPJ ausente e ano sem empenho (requisito 8.6) -------------------------------------------


def test_cnpj_ausente_levanta_fornecedor_nao_encontrado_sem_consultar_contratos() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    fornecedores = RepositorioFornecedoresFalso(contratos=[_contrato("C-1")])
    with (
        servico_com(processos, fornecedores) as servico,
        pytest.raises(ErroFornecedorNaoEncontrado) as excecao,
    ):
        _detalhe(servico, CNPJ_AUSENTE)

    assert excecao.value.cnpj == CNPJ_AUSENTE
    assert CNPJ_AUSENTE in str(excecao.value)
    assert processos.chamadas_catalogo == 1
    assert fornecedores.chamadas == 0


def test_cnpj_presente_sem_empenho_no_ano_nao_e_erro_e_traz_contratos_do_mesmo_jeito() -> None:
    fornecedores = RepositorioFornecedoresFalso(contratos=[_contrato("C-1")])
    with servico_com(RepositorioProcessosFalso(empenhos=_linhas()), fornecedores) as servico:
        sem_empenho = _detalhe(servico, ano_empenho=2020)
        com_empenho = _detalhe(servico, ano_empenho=2026)

    assert sem_empenho.resumo.empenhado == "0.00"
    assert sem_empenho.resumo.quantidade_empenhos == 0
    assert sem_empenho.por_orgao == []
    assert sem_empenho.empenhos.itens == []
    assert sem_empenho.empenhos.total == 0
    assert com_empenho.resumo.quantidade_empenhos == 1
    # Contratos não dependem de ``ano_empenho`` (requisito 10.2).
    assert sem_empenho.contratos == com_empenho.contratos
    assert sem_empenho.contratos.total == 1


# --- ``q`` curta (requisito 5.4) --------------------------------------------------------------


@pytest.mark.parametrize("q", ["ab", "  a  ", "12", "1.2", "- /"])
def test_q_curta_responde_422_sem_chamar_empenhos_para_catalogo(q: str) -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with (
        servico_com(processos, RepositorioFornecedoresFalso()) as servico,
        pytest.raises(ErroConsultaDashboard) as excecao,
    ):
        _lista(servico, q=q)

    assert excecao.value.erros
    assert excecao.value.erros[0]["loc"] == ["query", "q"]
    assert processos.chamadas_catalogo == 0
    assert processos.chamadas == {}


def test_q_valida_chama_a_carga_uma_vez_e_q_curta_depois_dela_continua_422() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso()) as servico:
        assert _lista(servico, q="instituto").total == 1
        with pytest.raises(ErroConsultaDashboard):
            _lista(servico, q="ab")

    assert processos.chamadas_catalogo == 1


# --- Falta de repositório (requisitos 2.8 e 12.14) --------------------------------------------


@pytest.mark.parametrize("rota", ["lista", "detalhe"])
def test_sem_repositorio_de_processos_as_rotas_de_fornecedores_levantam_erro_de_configuracao(
    rota: str,
) -> None:
    fornecedores = RepositorioFornecedoresFalso(contratos=[_contrato("C-1")])
    with servico_com(None, fornecedores) as servico, pytest.raises(ErroConfiguracao) as excecao:
        ROTAS[rota](servico)

    assert "SMDHC_DB_LEITURA" in str(excecao.value)
    assert fornecedores.chamadas == 0


def test_sem_repositorio_de_processos_q_curta_tambem_e_erro_de_configuracao() -> None:
    # A configuração é conferida antes da validação de ``q``: o 503 vale mais que o 422.
    with (
        servico_com(None, RepositorioFornecedoresFalso()) as servico,
        pytest.raises(ErroConfiguracao),
    ):
        _lista(servico, q="ab")


def test_sem_repositorio_de_fornecedores_o_detalhe_e_erro_de_configuracao_antes_da_carga() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    # O CNPJ ausente prova a ordem: sem o repositório de contratos o resultado é 503, e não 404.
    with servico_com(processos, None) as servico, pytest.raises(ErroConfiguracao) as excecao:
        _detalhe(servico, CNPJ_AUSENTE)

    assert "SMDHC_DB_LEITURA" in str(excecao.value)
    assert processos.chamadas == {}


def test_sem_repositorio_de_fornecedores_a_lista_continua_funcionando() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, None) as servico:
        lista = _lista(servico)

    assert lista.total == 1
    assert lista.itens[0].cnpj == CNPJ_PADRAO
    assert processos.chamadas_catalogo == 1


@pytest.mark.parametrize("rota", ["lista", "detalhe"])
def test_sem_nenhum_repositorio_as_rotas_de_fornecedores_levantam_erro_de_configuracao(
    rota: str,
) -> None:
    with servico_com(None, None) as servico, pytest.raises(ErroConfiguracao):
        ROTAS[rota](servico)


# --- Falha em ``contratos_do_cnpj`` (requisito 10.15) -----------------------------------------


@pytest.mark.parametrize(
    "falha",
    [RuntimeError(SEGREDO), TimeoutError(SEGREDO), ErroDeBanco(SEGREDO)],
    ids=lambda falha: type(falha).__name__,
)
def test_falha_em_contratos_devolve_secao_indisponivel_com_texto_fixo_e_o_resto_intacto(
    falha: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    fornecedores = RepositorioFornecedoresFalso(contratos=[_contrato("C-1")])
    with servico_com(RepositorioProcessosFalso(empenhos=_linhas()), fornecedores) as servico:
        saudavel = _detalhe(servico)
        fornecedores.falha = falha
        with caplog.at_level(logging.DEBUG):
            degradado = _detalhe(servico)

    assert saudavel.contratos.disponivel is True
    assert saudavel.contratos.total == 1
    assert degradado.contratos.model_dump() == {
        "disponivel": False,
        "motivo_indisponivel": MOTIVO_SECAO_INDISPONIVEL,
        "total": 0,
        "truncado": False,
        "data_referencia": DATA_REFERENCIA,
        "quantidade_suspeitos": 0,
        "itens": [],
    }
    # Cabeçalho, resumo, órgãos, empenhos e catálogo (mesmo snapshot) saem como na resposta sã.
    esperado = saudavel.model_dump(mode="json")
    obtido = degradado.model_dump(mode="json")
    del esperado["contratos"], obtido["contratos"]
    assert obtido == esperado
    assert degradado.resumo.quantidade_empenhos == 2
    # Nem a mensagem nem o SQL chegam à resposta; do log, só o tipo da exceção.
    assert SEGREDO not in degradado.model_dump_json()
    assert "hunter2" not in degradado.model_dump_json()
    avisos = [r for r in caplog.records if r.name == LOGGER_DO_SERVICO]
    assert any(type(falha).__name__ in aviso.getMessage() for aviso in avisos)
    assert all(aviso.exc_info is None for aviso in avisos)  # traceback traria a mensagem
    assert SEGREDO not in caplog.text
    assert "hunter2" not in caplog.text


def test_contratos_nao_ficam_em_cache_a_falha_passa_e_a_chamada_seguinte_consulta_de_novo() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    fornecedores = RepositorioFornecedoresFalso(
        contratos=[_contrato("C-1")], falha=RuntimeError(SEGREDO)
    )
    with servico_com(processos, fornecedores) as servico:
        assert _detalhe(servico).contratos.disponivel is False
        assert fornecedores.chamadas == 1

        fornecedores.falha = None
        recuperado = _detalhe(servico)
        repetido = _detalhe(servico)

    assert recuperado.contratos.disponivel is True
    assert [c.nk_contrato for c in recuperado.contratos.itens] == ["C-1"]
    assert repetido.contratos == recuperado.contratos
    assert fornecedores.chamadas == 3  # sem cache LRU: cada abertura consulta a view
    assert processos.chamadas_catalogo == 1


def test_linha_de_contrato_malformada_tambem_vira_secao_indisponivel() -> None:
    linha = _contrato("C-1")
    del linha["data_fim_vigencia"]
    fornecedores = RepositorioFornecedoresFalso(contratos=[linha])
    with servico_com(RepositorioProcessosFalso(empenhos=_linhas()), fornecedores) as servico:
        detalhe = _detalhe(servico)

    assert detalhe.contratos.disponivel is False
    assert detalhe.contratos.motivo_indisponivel == MOTIVO_SECAO_INDISPONIVEL
    assert detalhe.contratos.itens == []
    assert detalhe.resumo.quantidade_empenhos == 2


# --- Contratos pelo serviço, com data de referência fixa (requisito 12.13) --------------------


def test_contratos_pelo_servico_usam_a_data_de_referencia_fixa_e_o_limite_do_servico() -> None:
    fim = DATA_REFERENCIA
    fornecedores = RepositorioFornecedoresFalso(
        contratos=[
            _contrato(
                "C-1",
                data_fim_vigencia=fim,
                valor_principal=Decimal("500.00"),
                valor_aditamentos=Decimal("100.00"),
                valor_reajustes=Decimal("50.00"),
                valor_anulacao=Decimal("25.00"),
            ),
            _contrato("C-2", data_fim_vigencia=fim - timedelta(days=1)),
            _contrato("C-3", data_fim_vigencia=None),
            _contrato(
                "C-4",
                data_fim_vigencia=fim + timedelta(days=30),
                valor_principal=Decimal("10000000001.00"),
            ),
        ]
    )
    for linha in fornecedores.contratos:
        linha.update(total=4, qtd_suspeitos=1)
    with servico_com(RepositorioProcessosFalso(empenhos=_linhas()), fornecedores) as servico:
        detalhes = [_detalhe(servico, ano_empenho=ano) for ano in (None, 2025, 2026, 2020)]

    # Uma consulta por detalhe, com o CNPJ do caminho e o teto do serviço; ``ano_empenho`` não
    # muda a seção.
    assert fornecedores.cnpjs_pedidos == [CNPJ_PADRAO] * 4
    assert fornecedores.limites_pedidos == [LIMITE_CONTRATOS_FORNECEDOR] * 4
    assert all(d.contratos == detalhes[0].contratos for d in detalhes)

    secao = detalhes[0].contratos
    assert secao.disponivel is True
    assert secao.motivo_indisponivel is None
    assert secao.data_referencia == DATA_REFERENCIA
    assert (secao.total, secao.truncado, secao.quantidade_suspeitos) == (4, False, 1)
    por_contrato = {c.nk_contrato: c for c in secao.itens}
    # Ordem: fim de vigência decrescente, com a data nula por último.
    assert [c.nk_contrato for c in secao.itens] == ["C-4", "C-1", "C-2", "C-3"]
    assert [
        (c.situacao_vigencia, c.dias_restantes, c.valor_atual, c.valor_suspeito)
        for c in (por_contrato[n] for n in ("C-1", "C-2", "C-3", "C-4"))
    ] == [
        ("vigente", 0, "625.00", False),
        ("encerrado", -1, "500.00", False),
        ("sem_data", None, "500.00", False),
        ("vigente", 30, "10000000001.00", True),
    ]


def test_contratos_acima_do_teto_vem_truncados_e_com_o_total_da_consulta() -> None:
    total = LIMITE_CONTRATOS_FORNECEDOR + 5
    fornecedores = RepositorioFornecedoresFalso(
        contratos=[
            _contrato(f"C-{n:03d}", total=total, qtd_suspeitos=2) for n in range(1, total + 1)
        ]
    )
    with servico_com(RepositorioProcessosFalso(empenhos=_linhas()), fornecedores) as servico:
        secao = _detalhe(servico).contratos

    assert fornecedores.limites_pedidos == [LIMITE_CONTRATOS_FORNECEDOR]
    assert secao.total == total
    assert secao.truncado is True
    assert secao.quantidade_suspeitos == 2  # conta o conjunto todo, não só os devolvidos
    assert [c.nk_contrato for c in secao.itens] == [
        f"C-{n:03d}" for n in range(1, LIMITE_CONTRATOS_FORNECEDOR + 1)
    ]
