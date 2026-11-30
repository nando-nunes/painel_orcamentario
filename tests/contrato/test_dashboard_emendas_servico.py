"""Serviço de emendas (``ServicoDashboardPadrao.obter_empenhos_emendas``), sem banco nem ``sleep``.

Os repositórios são os falsos de ``tests/apoio/dashboard_emendas.py`` e o relógio do cache é falso
(``RelogioFalso``): o TTL passa quando o teste manda. Cobre o que o serviço acrescenta ao núcleo
puro (``montar_resposta_empenhos_emendas``, testado em ``test_dashboard_emendas_nucleo.py``):

- uma única carga de ``vw_empenho_atual`` para as rotas de emendas, de processos e de fornecedores,
  em qualquer ordem de chamada, depois do TTL e sob chamadas concorrentes com o cache frio
  (``threading.Barrier``, no padrão de ``test_dashboard_fornecedores_servico.py``);
- nenhuma consulta além da carga do cache;
- erros do serviço: falha da carga (sem a mensagem da exceção) e falta de repositório;
- o que chega ao núcleo: linhas de ``linhas_sem_processo``, filtros da consulta e o TTL do serviço.

Nas linhas com ``cod_processo`` bruto nulo, ``construir_catalogo`` guarda ``""``. Os testes usam
essas linhas só para o Recorte e a contagem; o ``cod_processo`` do item só é afirmado para a
Sentinela (``000000000000``).
"""

from __future__ import annotations

import itertools
import logging
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from typing import Any, Final

import pytest
from apoio.dashboard_emendas import (
    RepositorioFornecedoresFalso,
    RepositorioProcessosFalso,
    como_repositorio_fornecedores,
    como_repositorio_processos,
    linha_empenho,
)

from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services import dashboard_emendas
from smdhc_etl.services.dashboard import (
    ConsultaEmpenhosEmendas,
    ConsultaFornecedores,
    ConsultaProcessos,
    ErroCatalogoProcessosIndisponivel,
    ServicoDashboardPadrao,
)
from smdhc_etl.services.dashboard_emendas import RespostaEmpenhosEmendas
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoInfo,
    CatalogoProcessos,
)

TTL_S: Final = 1800.0
DEPOIS_DO_TTL_S: Final = TTL_S + 1.0
PROCESSO: Final = "6074202600047317"
SEGREDO: Final = "SELECT cnpj FROM api_smdhc.vw_empenho_atual WHERE senha = 'hunter2'"
"""Mensagem de exceção com SQL e credencial: não pode aparecer em resposta, erro nem log."""

ESPERA_S: Final = 10.0
"""Teto de segurança das esperas (barreira e eventos); só estoura se houver defeito."""
JANELA_S: Final = 0.05
"""Tempo dado às demais threads para chegarem à trava durante a carga."""
THREADS_POR_ROTA: Final = 4

COD_EMPENHOS_DE_EMENDA: Final = [1, 7, 3, 2, 4]
"""Emendas de ``_linhas()`` na ordem da resposta (``data_emissao`` decrescente)."""


# --- Apoio: relógio, serviço, linhas e rotas --------------------------------------------------


class RelogioFalso:
    """Relógio monotônico injetável: só avança quando o teste manda."""

    def __init__(self, inicio: float = 1000.0) -> None:
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


class ErroDeBanco(Exception):
    """Falha simulada do driver do banco."""


class _RepositorioDashboardVazio:
    """``RepositorioDashboard`` que a rota de emendas não usa; falha se for chamado."""

    def __getattr__(self, nome: str) -> Any:
        raise AssertionError(f"emendas não deveria chamar RepositorioDashboard.{nome}")


class _CacheEspiao:
    """Substitui o cache do catálogo para provar que ele não foi acessado."""

    def __init__(self) -> None:
        self.chamadas = 0

    def obter(self) -> CatalogoProcessos:
        self.chamadas += 1
        raise RuntimeError("o cache do catálogo não deveria ser acessado")


@contextmanager
def servico_com(
    processos: RepositorioProcessosFalso | None,
    fornecedores: RepositorioFornecedoresFalso | None,
    *,
    relogio: RelogioFalso | None = None,
    ttl_s: float = TTL_S,
) -> Iterator[ServicoDashboardPadrao]:
    """Serviço sobre os falsos (``None`` deixa o repositório sem configuração).

    Ao sair, encerra o executor de threads do detalhe de processos.
    """
    servico = ServicoDashboardPadrao(
        _RepositorioDashboardVazio(),
        None if processos is None else como_repositorio_processos(processos),
        None if fornecedores is None else como_repositorio_fornecedores(fornecedores),
        ttl_cache_s=ttl_s,
        relogio=relogio or RelogioFalso(),
        relogio_data=lambda: date(2026, 11, 25),
    )
    try:
        yield servico
    finally:
        servico._executor.shutdown(wait=True)


def _linhas() -> list[dict[str, Any]]:
    """Sete empenhos, cinco deles de emenda (``cod_empenho`` 1, 2, 3, 4 e 7).

    Com processo (16 dígitos): 1 (emenda, PA 9234, 2026), 2 (emenda, PA 9234, 2025), 4 (emenda,
    PA 2001, 2025) e 5 (sem emenda). Em ``linhas_sem_processo``: 3 (emenda, PA 9234, 2025,
    Sentinela), 6 (sem emenda, Sentinela) e 7 (emenda, PA 2001, 2026, ``cod_processo`` nulo).
    Ordem esperada das emendas por data: 1, 7, 3, 2, 4.
    """
    return [
        linha_empenho(
            cod_empenho=1,
            ano_empenho=2026,
            data_emissao=date(2026, 3, 1),
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=True,
        ),
        linha_empenho(
            cod_empenho=2,
            ano_empenho=2025,
            data_emissao=date(2025, 5, 2),
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=True,
        ),
        linha_empenho(
            cod_empenho=3,
            ano_empenho=2025,
            data_emissao=date(2025, 6, 1),
            cod_processo=SEM_PROCESSO,
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=True,
        ),
        linha_empenho(
            cod_empenho=4,
            ano_empenho=2025,
            data_emissao=date(2025, 4, 1),
            cod_projeto_atividade="2001",
            is_emenda_parlamentar=True,
        ),
        linha_empenho(
            cod_empenho=5,
            ano_empenho=2025,
            data_emissao=date(2025, 7, 1),
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=False,
        ),
        linha_empenho(
            cod_empenho=6,
            ano_empenho=2025,
            data_emissao=date(2025, 8, 1),
            cod_processo=SEM_PROCESSO,
            cod_projeto_atividade="9234",
            is_emenda_parlamentar=False,
        ),
        linha_empenho(
            cod_empenho=7,
            ano_empenho=2026,
            data_emissao=date(2026, 2, 1),
            cod_processo=None,
            cod_projeto_atividade="2001",
            is_emenda_parlamentar=True,
        ),
    ]


def _emendas(servico: ServicoDashboardPadrao, **filtros: Any) -> RespostaEmpenhosEmendas:
    return servico.obter_empenhos_emendas(ConsultaEmpenhosEmendas(**filtros))


def _cods(resposta: RespostaEmpenhosEmendas) -> list[int]:
    return [item.cod_empenho for item in resposta.itens]


def _catalogo_de_emendas(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return _emendas(servico).catalogo


def _catalogo_de_processos(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return servico.buscar_processos(ConsultaProcessos(q="instituto")).catalogo


def _catalogo_de_fornecedores(servico: ServicoDashboardPadrao) -> CatalogoInfo:
    return servico.listar_fornecedores(ConsultaFornecedores()).catalogo


ROTAS: Final[dict[str, Callable[[ServicoDashboardPadrao], CatalogoInfo]]] = {
    "emendas": _catalogo_de_emendas,
    "processos": _catalogo_de_processos,
    "fornecedores": _catalogo_de_fornecedores,
}
"""As três rotas que leem o catálogo; cada uma devolve o ``catalogo`` da própria resposta."""

TODAS_AS_CHAMADAS: Final = tuple(nome for nome in ROTAS for _ in range(THREADS_POR_ROTA))


# --- Carga única do cache (requisitos 2.4, 2.5 e 6.10) ----------------------------------------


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
    assert catalogos[0].total_empenhos == 4
    assert catalogos[0].empenhos_sem_processo == 3


def test_dentro_do_ttl_nao_ha_nova_carga_e_depois_dele_as_tres_rotas_dividem_a_recarga() -> None:
    relogio = RelogioFalso()
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso(), relogio=relogio) as servico:
        assert _emendas(servico).total == 5
        assert processos.chamadas_catalogo == 1

        # Uma emenda nova na fonte fica invisível enquanto o snapshot vale.
        processos.empenhos.append(
            linha_empenho(cod_empenho=8, cod_projeto_atividade="2001", is_emenda_parlamentar=True)
        )
        relogio.avancar(TTL_S - 1.0)
        dentro = [ROTAS[nome](servico) for nome in ("processos", "fornecedores", "emendas")]
        assert processos.chamadas_catalogo == 1
        assert _emendas(servico).total == 5
        assert all(catalogo == dentro[0] for catalogo in dentro)

        relogio.avancar(2.0)  # passou do TTL
        depois = [ROTAS[nome](servico) for nome in ("fornecedores", "processos", "emendas")]
        com_a_nova = _emendas(servico)

    assert processos.chamadas_catalogo == 2
    assert all(catalogo == depois[0] for catalogo in depois)
    assert depois[0].carregado_em >= dentro[0].carregado_em
    assert com_a_nova.total == 6
    assert 8 in _cods(com_a_nova)


def _disparar_com_cache_frio[T](
    primeira: str,
    restantes: Sequence[str],
    rotas: Mapping[str, Callable[[ServicoDashboardPadrao], T]],
) -> tuple[RepositorioProcessosFalso, list[T]]:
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

        def chamar_na_largada(nome: str) -> T:
            largada.wait(ESPERA_S)
            return rotas[nome](servico)

        futuros = [pool.submit(rotas[primeira], servico)]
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
        resultados = [futuro.result(timeout=ESPERA_S) for futuro in futuros]
    return processos, resultados


@pytest.mark.parametrize(
    ("primeira", "restantes"),
    [
        pytest.param("emendas", TODAS_AS_CHAMADAS, id="emendas_carrega_e_as_tres_esperam"),
        pytest.param("processos", TODAS_AS_CHAMADAS, id="processos_carrega_e_as_tres_esperam"),
        pytest.param(
            "fornecedores", TODAS_AS_CHAMADAS, id="fornecedores_carrega_e_as_tres_esperam"
        ),
        pytest.param(
            "processos", ("emendas",) * THREADS_POR_ROTA, id="processos_carrega_e_emendas_esperam"
        ),
        pytest.param(
            "fornecedores",
            ("emendas",) * THREADS_POR_ROTA,
            id="fornecedores_carrega_e_emendas_esperam",
        ),
        pytest.param(
            "emendas", ("emendas",) * THREADS_POR_ROTA, id="emendas_carrega_e_emendas_esperam"
        ),
    ],
)
def test_chamadas_concorrentes_com_cache_frio_fazem_uma_unica_carga(
    primeira: str, restantes: tuple[str, ...]
) -> None:
    processos, catalogos = _disparar_com_cache_frio(primeira, restantes, ROTAS)

    assert processos.chamadas == {"empenhos_para_catalogo": 1}
    assert len(catalogos) == 1 + len(restantes)
    assert all(catalogo == catalogos[0] for catalogo in catalogos)


def test_emendas_concorrentes_com_cache_frio_recebem_a_mesma_resposta_de_uma_so_carga() -> None:
    rotas = {"emendas": _emendas}
    processos, respostas = _disparar_com_cache_frio(
        "emendas", ("emendas",) * (2 * THREADS_POR_ROTA), rotas
    )

    assert processos.chamadas_catalogo == 1
    assert all(resposta == respostas[0] for resposta in respostas)
    assert _cods(respostas[0]) == COD_EMPENHOS_DE_EMENDA


# --- Só a carga do cache (requisitos 2.6 e 6.10) ----------------------------------------------


def test_obter_empenhos_emendas_nao_aciona_consulta_alem_da_carga_do_cache() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    fornecedores = RepositorioFornecedoresFalso()
    with servico_com(processos, fornecedores) as servico:
        for filtros in (
            {},
            {"ano_empenho": 2025},
            {"cod_projeto_atividade": "9234", "limite": 1, "deslocamento": 1},
            {"ano_empenho": 2000, "cod_projeto_atividade": "inexistente"},
        ):
            _emendas(servico, **filtros)

    # Um só método chamado, uma só vez: nem reservas, contratos, liquidações ou compromissos.
    assert processos.chamadas == {"empenhos_para_catalogo": 1}
    assert processos.chamadas_catalogo == 1
    assert processos.chamadas_externas == 0
    # ``RepositorioDashboard`` falha se tocado; ``contratos_do_cnpj`` fica em zero.
    assert fornecedores.chamadas == 0
    assert fornecedores.cnpjs_pedidos == []


# --- Falha da carga (requisito 2.8) -----------------------------------------------------------


@pytest.mark.parametrize(
    "falha",
    [RuntimeError(SEGREDO), TimeoutError(SEGREDO), ErroDeBanco(SEGREDO)],
    ids=lambda falha: type(falha).__name__,
)
def test_falha_da_carga_responde_catalogo_indisponivel_sem_a_mensagem_da_excecao(
    falha: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    processos = RepositorioProcessosFalso(
        empenhos=_linhas(), falhas={"empenhos_para_catalogo": falha}
    )
    fornecedores = RepositorioFornecedoresFalso()
    with (
        caplog.at_level(logging.DEBUG),
        servico_com(processos, fornecedores) as servico,
    ):
        with pytest.raises(ErroCatalogoProcessosIndisponivel) as primeira:
            _emendas(servico)
        assert processos.chamadas_catalogo == 1

        # Outra causa, a mesma mensagem fixa; a falha não é guardada, então cada chamada tenta.
        processos.falhas["empenhos_para_catalogo"] = ValueError("outra causa: password=abc")
        with pytest.raises(ErroCatalogoProcessosIndisponivel) as segunda:
            _emendas(servico)
        assert processos.chamadas_catalogo == 2

        # A fonte volta: a chamada seguinte carrega e a rota responde normalmente.
        del processos.falhas["empenhos_para_catalogo"]
        recuperada = _emendas(servico)

    assert str(primeira.value) == str(segunda.value)
    for texto in (str(primeira.value), str(segunda.value), caplog.text):
        assert SEGREDO not in texto
        assert "hunter2" not in texto
        assert "password=abc" not in texto
    assert processos.chamadas_catalogo == 3
    assert recuperada.total == 5
    assert fornecedores.chamadas == 0


# --- Falta de repositório (requisito 2.9) -----------------------------------------------------


@pytest.mark.parametrize(
    "com_fornecedores",
    [pytest.param(True, id="so_sem_processos"), pytest.param(False, id="sem_nenhum_repositorio")],
)
def test_sem_repositorio_de_processos_levanta_erro_de_configuracao_sem_acessar_o_cache(
    com_fornecedores: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    fornecedores = RepositorioFornecedoresFalso() if com_fornecedores else None
    espiao = _CacheEspiao()
    with servico_com(None, fornecedores) as servico:
        # Sem repositório não existe ``empenhos_para_catalogo`` a chamar; o que se confere é que a
        # configuração é checada antes de qualquer acesso ao cache, que é quem o chamaria.
        monkeypatch.setattr(servico, "_cache_catalogo", espiao)
        with pytest.raises(ErroConfiguracao) as excecao:
            _emendas(servico, ano_empenho=2026, cod_projeto_atividade="9234")

    assert "SMDHC_DB_LEITURA" in str(excecao.value)
    assert espiao.chamadas == 0
    if fornecedores is not None:
        assert fornecedores.chamadas == 0


# --- O que chega ao núcleo (requisitos 2.1, 2.2, 2.3 e 2.10) -----------------------------------


def test_emendas_de_linhas_sem_processo_chegam_ao_resultado_e_as_demais_ficam_de_fora() -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso()) as servico:
        resposta = _emendas(servico)
        processos_info = _catalogo_de_processos(servico)

    por_cod = {item.cod_empenho: item for item in resposta.itens}
    assert _cods(resposta) == COD_EMPENHOS_DE_EMENDA
    assert (resposta.total, resposta.totais.quantidade_empenhos) == (5, 5)
    # Sentinela (3) e ``cod_processo`` nulo (7) são de ``linhas_sem_processo``; 1, 2 e 4 não.
    assert por_cod[3].cod_processo is None
    assert {por_cod[n].cod_processo for n in (1, 2, 4)} == {PROCESSO}
    # Sem emenda, com ou sem processo, fora; cada linha uma só vez.
    assert 5 not in por_cod
    assert 6 not in por_cod
    assert len(resposta.itens) == len(por_cod)
    assert (
        resposta.catalogo.total_processos,
        resposta.catalogo.total_empenhos,
        resposta.catalogo.empenhos_sem_processo,
    ) == (1, 4, 3)
    assert resposta.catalogo == processos_info


@pytest.mark.parametrize("ttl_s", [TTL_S, 123.5])
def test_catalogo_ttl_s_e_o_ttl_do_servico(ttl_s: float) -> None:
    processos = RepositorioProcessosFalso(empenhos=_linhas())
    with servico_com(processos, RepositorioFornecedoresFalso(), ttl_s=ttl_s) as servico:
        da_rota = _emendas(servico).catalogo
        das_outras = [
            _catalogo_de_processos(servico),
            _catalogo_de_fornecedores(servico),
        ]

    assert da_rota.ttl_s == ttl_s
    assert all(catalogo.ttl_s == ttl_s for catalogo in das_outras)


@pytest.mark.parametrize(
    ("filtros", "esperado"),
    [
        pytest.param({}, [1, 7, 3, 2, 4], id="sem_filtros"),
        pytest.param({"ano_empenho": 2025}, [3, 2, 4], id="so_ano"),
        pytest.param({"cod_projeto_atividade": "9234"}, [1, 3, 2], id="so_pa"),
        pytest.param({"ano_empenho": 2025, "cod_projeto_atividade": "9234"}, [3, 2], id="ano_e_pa"),
        pytest.param(
            {"ano_empenho": 2026, "cod_projeto_atividade": "2001"},
            [7],
            id="sem_processo_no_recorte",
        ),
        pytest.param({"cod_projeto_atividade": "0000"}, [], id="pa_sem_correspondencia"),
    ],
)
def test_filtros_da_consulta_definem_o_recorte_devolvido_pelo_servico(
    filtros: dict[str, Any], esperado: list[int]
) -> None:
    with servico_com(
        RepositorioProcessosFalso(empenhos=_linhas()), RepositorioFornecedoresFalso()
    ) as servico:
        resposta = _emendas(servico, **filtros)

    assert _cods(resposta) == esperado
    assert resposta.total == len(esperado)
    assert resposta.totais.quantidade_empenhos == len(esperado)
    assert resposta.ano_empenho == filtros.get("ano_empenho")
    assert resposta.cod_projeto_atividade == filtros.get("cod_projeto_atividade")


def test_limite_e_deslocamento_da_consulta_paginam_o_recorte_inteiro() -> None:
    filtros = {"ano_empenho": 2025, "cod_projeto_atividade": "9234"}
    with servico_com(
        RepositorioProcessosFalso(empenhos=_linhas()), RepositorioFornecedoresFalso()
    ) as servico:
        pagina = _emendas(servico, **filtros, limite=1, deslocamento=1)
        alem = _emendas(servico, **filtros, limite=1, deslocamento=2)

    assert _cods(pagina) == [2]
    assert (pagina.limite, pagina.deslocamento) == (1, 1)
    assert (pagina.total, pagina.totais.quantidade_empenhos) == (2, 2)
    assert alem.itens == []
    assert (alem.total, alem.totais.quantidade_empenhos) == (2, 2)


@pytest.mark.parametrize(
    ("filtros", "esperado"),
    [
        pytest.param(
            {},
            {"ano_empenho": None, "cod_projeto_atividade": None, "limite": 200, "deslocamento": 0},
            id="padroes",
        ),
        pytest.param(
            {"ano_empenho": 2025, "cod_projeto_atividade": "9234", "limite": 1, "deslocamento": 1},
            {"ano_empenho": 2025, "cod_projeto_atividade": "9234", "limite": 1, "deslocamento": 1},
            id="todos_informados",
        ),
    ],
)
def test_a_consulta_chega_ao_nucleo_com_o_ttl_do_servico(
    filtros: dict[str, Any], esperado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ttl_s = 123.5
    recebidos: list[tuple[CatalogoProcessos, dict[str, Any]]] = []
    real = dashboard_emendas.montar_resposta_empenhos_emendas

    def espiao(catalogo: CatalogoProcessos, **kwargs: Any) -> RespostaEmpenhosEmendas:
        recebidos.append((catalogo, kwargs))
        return real(catalogo, **kwargs)

    # O serviço importa a função dentro do método, então enxerga a substituição do módulo.
    monkeypatch.setattr(dashboard_emendas, "montar_resposta_empenhos_emendas", espiao)
    with servico_com(
        RepositorioProcessosFalso(empenhos=_linhas()), RepositorioFornecedoresFalso(), ttl_s=ttl_s
    ) as servico:
        resposta = _emendas(servico, **filtros)

    assert len(recebidos) == 1
    catalogo, kwargs = recebidos[0]
    assert kwargs == {**esperado, "ttl_s": ttl_s}
    assert catalogo.total_empenhos == 4
    assert catalogo.empenhos_sem_processo == 3
    assert resposta.catalogo.ttl_s == ttl_s
